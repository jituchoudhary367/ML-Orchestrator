"""
Training Agent (Stage 7)
- Trains all candidate models with RandomizedSearchCV
- Logs every run to MLflow
- Selects best-performing model
- Saves model artifact to disk
- Persists leaderboard to DB
"""
import logging
from pathlib import Path

import joblib
import pandas as pd
from sklearn.model_selection import train_test_split
from sqlalchemy.orm import Session

from app.harness.tool_gateway import invoke_tool
from app.ml.training.mlflow_tracker import MLflowTracker
from app.ml.training.trainer import ModelTrainer
from app.orchestrator.state import MLState
from app.services.experiment_service import ExperimentService
from config import settings

logger = logging.getLogger(__name__)


class TrainingAgent:
    name = "trainer"

    def __init__(self, db: Session | None = None):
        self.db = db

    def run(self, state: MLState) -> MLState:
        logger.info("[TrainingAgent] Starting model training...")

        feature_path = state.feature_set_path or state.cleaned_dataset_path
        if not feature_path:
            raise ValueError("No feature set path found. Run FeatureAgent first.")

        invoke_tool("storage_download", {"local_path": feature_path})
        df = invoke_tool("data_read", {"path": feature_path, "engine": "pandas", "purpose": "training"})
        target_col = state.target_column

        if not target_col or target_col not in df.columns:
            raise ValueError(
                f"Target column '{target_col}' not found in dataset. "
                f"Available columns: {list(df.columns[:10])}"
            )

        # ── Prepare X, y ─────────────────────────────────────────────────
        X = df.drop(columns=[target_col]).values
        y = df[target_col].values
        feature_names = list(df.drop(columns=[target_col]).columns)

        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42
        )

        # ── Get candidate model names ──────────────────────────────────────
        candidate_names = [c["name"] for c in state.candidate_models] if state.candidate_models else None

        # ── Train all candidates ───────────────────────────────────────────
        problem_type = state.problem_type or "classification"
        trainer = ModelTrainer(problem_type=problem_type, n_iter=5, cv_folds=3)
        leaderboard = trainer.train_all(X_train, y_train, candidate_names)

        if not leaderboard or leaderboard[0].get("model") is None:
            raise RuntimeError("All models failed to train.")

        # ── Persist experiments to DB + log to MLflow via ToolGateway ─────
        models_dir = Path(settings.MODELS_DIR) / state.project_id
        experiment_name = f"project_{state.project_id[:8]}"
        training_results = {}

        for entry in leaderboard:
            model_name = entry["model_name"]
            model_obj = entry.get("model")
            params = entry.get("best_params", {})
            cv_score = entry.get("cv_score", 0.0)

            # Compute test set score too
            test_score = 0.0
            if model_obj is not None:
                try:
                    test_score = float(model_obj.score(X_test, y_test))
                except Exception:
                    test_score = cv_score

            metrics = {
                "cv_score": cv_score,
                "test_score": test_score,
                "training_time_s": entry.get("training_time_s", 0),
            }

            run_id = invoke_tool(
                "mlflow_log_run",
                {
                    "tracking_uri": settings.MLFLOW_TRACKING_URI,
                    "experiment_name": experiment_name,
                    "model_name": model_name,
                    "params": params,
                    "metrics": metrics,
                    "model": model_obj,
                },
            )

            training_results[model_name] = {
                "cv_score": cv_score,
                "test_score": test_score,
                "params": params,
                "mlflow_run_id": run_id,
            }

            if self.db:
                invoke_tool(
                    "db_persist_experiment",
                    {
                        "db": self.db,
                        "project_id": state.project_id,
                        "model_name": model_name,
                        "parameters": params,
                        "metrics": metrics,
                        "primary_metric": cv_score,
                        "mlflow_run_id": run_id,
                    },
                )

        # ── Save best model & test data via ToolGateway ───────────────────
        best = leaderboard[0]
        best_model_obj = best["model"]
        best_model_name = best["model_name"]
        best_model_path = models_dir / f"{best_model_name}.joblib"
        invoke_tool("artifact_write_joblib", {"path": str(best_model_path), "payload": best_model_obj})

        test_data_path = models_dir / "test_data.joblib"
        invoke_tool(
            "artifact_write_joblib",
            {"path": str(test_data_path), "payload": {"X_test": X_test, "y_test": y_test, "feature_names": feature_names}},
        )

        invoke_tool("storage_upload", {"local_path": str(best_model_path)})
        invoke_tool("storage_upload", {"local_path": str(test_data_path)})

        # Save best model to DB
        metric_name = "accuracy" if problem_type == "classification" else "r2"
        if self.db:
            from app.database.models.experiment import Experiment
            exp = (
                self.db.query(Experiment)
                .filter(
                    Experiment.project_id == state.project_id,
                    Experiment.model_name == best_model_name,
                )
                .order_by(Experiment.created_at.desc())
                .first()
            )
            ml_model = invoke_tool(
                "db_persist_model",
                {
                    "db": self.db,
                    "project_id": state.project_id,
                    "experiment_id": exp.id if exp else None,
                    "model_name": best_model_name,
                    "file_path": str(best_model_path),
                    "primary_metric_name": metric_name,
                    "primary_metric_value": best["cv_score"],
                    "evaluation_json": {},
                },
            )
            state.best_model_id = ml_model.id

        state.best_model_name = best_model_name
        state.best_model_path = str(best_model_path)
        state.best_model_score = best["cv_score"]
        state.training_results = training_results

        # Store feature names for evaluation
        state.selected_features = feature_names

        state.agent_outputs[self.name] = {
            "leaderboard": [
                {
                    "rank": i + 1,
                    "model": r["model_name"],
                    "cv_score": r.get("cv_score", 0),
                    "test_score": training_results.get(r["model_name"], {}).get("test_score", 0),
                }
                for i, r in enumerate(leaderboard)
            ],
            "winner": best_model_name,
            "winner_score": best["cv_score"],
            "metric": metric_name,
            "model_path": str(best_model_path),
        }

        logger.info(
            f"[TrainingAgent] Done. Winner: {best_model_name} "
            f"({metric_name}={best['cv_score']:.4f})"
        )
        return state
