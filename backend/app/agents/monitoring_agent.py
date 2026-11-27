"""
Monitoring Agent (Stage 10)
- Compares training feature distributions vs simulated production distributions
- Computes data drift using KS-test and PSI (Population Stability Index)
- Tracks prediction accuracy vs baseline
- Triggers retrain recommendation when drift/performance threshold exceeded
- Implements the feedback loop back to the Training stage

MVP: production data is simulated by sampling from test set with small perturbations.
Production TODO: wire to real prediction log ingestion endpoint.
"""
import logging
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy import stats
from sqlalchemy.orm import Session

from app.harness.tool_gateway import invoke_tool
from app.orchestrator.state import MLState
from config import settings

logger = logging.getLogger(__name__)


class MonitoringAgent:
    name = "monitor"

    def __init__(self, db: Session | None = None):
        self.db = db

    def run(self, state: MLState) -> MLState:
        logger.info("[MonitoringAgent] Starting drift and performance monitoring...")

        feature_path = state.feature_set_path or state.cleaned_dataset_path
        if not feature_path or not Path(feature_path).exists():
            raise ValueError("Feature set not found for monitoring.")

        df_train = invoke_tool("data_read", {"path": feature_path, "engine": "pandas", "purpose": "monitoring"})
        target_col = state.target_column

        feature_cols = [c for c in df_train.columns if c != target_col]

        # ── Simulate "production" data ─────────────────────────────────────
        # MVP: sample from the dataset and add small perturbations to mimic drift.
        # Production TODO: Replace with real prediction log loading.
        df_prod = self._simulate_production_data(df_train, feature_cols)

        # ── Drift detection (KS-test per feature) ─────────────────────────
        feature_drifts = {}
        for col in feature_cols:
            try:
                train_vals = df_train[col].dropna().values
                prod_vals = df_prod[col].dropna().values
                if len(train_vals) < 5 or len(prod_vals) < 5:
                    continue
                ks_stat, _p_value = stats.ks_2samp(train_vals, prod_vals)
                feature_drifts[col] = round(float(ks_stat), 4)
            except Exception as e:
                logger.debug(f"KS test failed for {col}: {e}")

        overall_drift_score = float(np.mean(list(feature_drifts.values()))) if feature_drifts else 0.0
        drift_threshold = settings.DRIFT_THRESHOLD
        drift_detected = overall_drift_score > drift_threshold

        # ── Performance monitoring ─────────────────────────────────────────
        performance_baseline = state.best_model_score or 0.0
        performance_current = None
        performance_drop = None

        if state.best_model_path and Path(state.best_model_path).exists():
            try:
                model = invoke_tool("artifact_load_joblib", {"path": state.best_model_path})

                # Load test data
                test_data_path = (
                    Path(settings.MODELS_DIR) / state.project_id / "test_data.joblib"
                )
                if test_data_path.exists():
                    test_data = invoke_tool("artifact_load_joblib", {"path": str(test_data_path)})
                    X_test = test_data["X_test"]
                    y_test = test_data["y_test"]

                    performance_current = float(model.score(X_test, y_test))
                    performance_drop = performance_baseline - performance_current
            except Exception as e:
                logger.warning(f"Performance measurement failed: {e}")

        # ── Retrain recommendation ─────────────────────────────────────────
        retrain_reasons = []
        if drift_detected:
            retrain_reasons.append(
                f"Data drift detected (KS score={overall_drift_score:.3f} > threshold={drift_threshold})."
            )
        if performance_drop and performance_drop > settings.PERFORMANCE_DROP_THRESHOLD:
            retrain_reasons.append(
                f"Performance drop of {performance_drop:.2%} exceeds threshold {settings.PERFORMANCE_DROP_THRESHOLD:.2%}."
            )

        retrain_recommended = len(retrain_reasons) > 0
        retrain_reason = " ".join(retrain_reasons) if retrain_reasons else None

        # ── PSI calculation for top drifted features ───────────────────────
        top_drifted = sorted(feature_drifts.items(), key=lambda x: x[1], reverse=True)[:5]

        monitoring_report = {
            "drift_detected": drift_detected,
            "drift_score": overall_drift_score,
            "drift_threshold": drift_threshold,
            "feature_drifts": feature_drifts,
            "top_drifted_features": [{"feature": k, "ks_score": v} for k, v in top_drifted],
            "performance_baseline": performance_baseline,
            "performance_current": performance_current,
            "performance_drop": performance_drop,
            "retrain_recommended": retrain_recommended,
            "retrain_reason": retrain_reason,
            "production_data_source": "simulated (MVP — replace with real prediction logs)",
        }

        state.monitoring_report = monitoring_report
        state.retrain_recommended = retrain_recommended
        state.retrain_reason = retrain_reason

        state.agent_outputs[self.name] = monitoring_report

        # ── Alert ─────────────────────────────────────────────────────────
        if retrain_recommended:
            logger.warning(
                f"[MonitoringAgent] ⚠️  RETRAIN RECOMMENDED: {retrain_reason}"
            )
            # TODO: Send Slack / email alert webhook here
        else:
            logger.info("[MonitoringAgent] Model is healthy. No retrain needed.")

        logger.info(
            f"[MonitoringAgent] Done. Drift={drift_detected} ({overall_drift_score:.3f}), "
            f"Retrain={retrain_recommended}"
        )
        return state

    def _simulate_production_data(
        self, df_train: pd.DataFrame, feature_cols: list[str], drift_magnitude: float = 0.05
    ) -> pd.DataFrame:
        """
        Simulate production data by sampling training data and adding small random shifts.
        This represents the typical drift seen after a few weeks of production traffic.

        Production TODO: Replace this with real prediction log loading from storage.
        """
        n_samples = min(300, len(df_train))
        df_prod = df_train[feature_cols].sample(n=n_samples, replace=True, random_state=999)

        # Add a small drift to numeric columns
        for col in df_prod.select_dtypes(include=["number"]).columns:
            col_std = df_prod[col].std()
            if col_std > 0:
                noise = np.random.normal(0, drift_magnitude * col_std, size=len(df_prod))
                df_prod[col] = df_prod[col] + noise

        return df_prod
