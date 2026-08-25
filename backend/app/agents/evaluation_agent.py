"""
Evaluation Agent (Stage 8)
- Computes classification or regression metrics on test set
- Runs SHAP feature importance
- Generates plain-English explanation
- Updates model record with evaluation results
"""
import json
import logging
from pathlib import Path

import joblib
from sqlalchemy.orm import Session

from app.ml.evaluation.explainer import ModelExplainer
from app.ml.evaluation.metrics import MetricsCalculator
from app.orchestrator.state import MLState

logger = logging.getLogger(__name__)


class EvaluationAgent:
    name = "evaluator"

    def __init__(self, db: Session | None = None):
        self.db = db

    def run(self, state: MLState) -> MLState:
        logger.info("[EvaluationAgent] Starting model evaluation...")

        if not state.best_model_path:
            raise ValueError("No best model path found. Run TrainingAgent first.")

        from app.services.storage_service import StorageService
        storage = StorageService()
        storage.download_file(state.best_model_path)
        
        # Load model and test data
        model = joblib.load(state.best_model_path)

        # Test data saved by training agent
        from config import settings
        test_data_path = Path(settings.MODELS_DIR) / state.project_id / "test_data.joblib"
        storage.download_file(str(test_data_path))
        test_data = joblib.load(test_data_path)
        X_test = test_data["X_test"]
        y_test = test_data["y_test"]
        feature_names = test_data.get("feature_names", state.selected_features)

        problem_type = state.problem_type or "classification"

        # ── Compute predictions ────────────────────────────────────────────
        y_pred = model.predict(X_test)

        y_prob = None
        if problem_type == "classification" and hasattr(model, "predict_proba"):
            try:
                y_prob = model.predict_proba(X_test)
            except Exception:
                pass

        # ── Compute metrics ────────────────────────────────────────────────
        if problem_type == "classification":
            metrics = MetricsCalculator.classification_metrics(y_test, y_pred, y_prob)
            primary_metric_name = "accuracy"
            primary_metric_value = metrics.get("accuracy", 0.0)
        else:
            metrics = MetricsCalculator.regression_metrics(y_test, y_pred)
            primary_metric_name = "r2"
            primary_metric_value = metrics.get("r2", 0.0)

        logger.info(f"[EvaluationAgent] Metrics: {metrics}")

        # ── SHAP / Feature importance ──────────────────────────────────────
        feature_importances = ModelExplainer.explain(
            model, X_test, feature_names, problem_type
        )

        # ── Plain-English summary ──────────────────────────────────────────
        plain_english = ModelExplainer.generate_plain_english(
            feature_importances, problem_type, state.objective
        )

        # ── Evaluation report ──────────────────────────────────────────────
        report = {
            "model_name": state.best_model_name,
            "problem_type": problem_type,
            "primary_metric_name": primary_metric_name,
            "primary_metric_value": primary_metric_value,
            "metrics": metrics,
            "top_features": feature_importances[:10],
            "plain_english_summary": plain_english,
            "test_samples": len(X_test),
        }

        state.evaluation_report = report
        state.feature_importances = feature_importances
        state.plain_english_summary = plain_english

        # ── Update model record in DB ──────────────────────────────────────
        if self.db and state.best_model_id:
            try:
                from app.database.models.model import MLModel
                ml_model = (
                    self.db.query(MLModel)
                    .filter(MLModel.id == state.best_model_id)
                    .first()
                )
                if ml_model:
                    ml_model.accuracy = primary_metric_value
                    ml_model.primary_metric_name = primary_metric_name
                    ml_model.primary_metric_value = primary_metric_value
                    ml_model.evaluation_json = json.dumps(report, default=str)
                    self.db.commit()
            except Exception as e:
                logger.warning(f"Could not update model record in DB: {e}")

        state.agent_outputs[self.name] = {
            "model_name": state.best_model_name,
            "primary_metric_name": primary_metric_name,
            "primary_metric_value": primary_metric_value,
            "metrics": metrics,
            "top_features": feature_importances[:5],
            "plain_english_summary": plain_english,
        }

        logger.info(
            f"[EvaluationAgent] Done. {primary_metric_name}={primary_metric_value:.4f}. "
            f"Summary: {plain_english}"
        )
        return state
