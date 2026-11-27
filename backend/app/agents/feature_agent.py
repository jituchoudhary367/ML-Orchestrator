"""
Feature Engineering Agent (Stage 5)
- Extracts datetime features
- Creates interaction and aggregation features
- Applies feature selection (variance threshold + correlation filter)
- Saves feature set to disk
"""
import logging
from pathlib import Path

import pandas as pd

from app.harness.tool_gateway import invoke_tool
from app.ml.analysis.schema_detector import SchemaDetector
from app.ml.features.datetime_features import DatetimeFeatureExtractor
from app.ml.features.selector import FeatureSelector
from app.ml.features.statistical_features import StatisticalFeatureEngineer
from app.orchestrator.state import MLState
from config import settings

logger = logging.getLogger(__name__)


def _load_for_features(state: MLState) -> pd.DataFrame:
    """Load the cleaned dataset for feature engineering via ToolGateway."""
    ctx = state.data_execution_context or {}
    engine_name = ctx.get("engine", "pandas")
    path = state.cleaned_dataset_path or state.feature_set_path
    est_mb = float(ctx.get("estimated_memory_mb", 0) or 0)

    invoke_tool("storage_download", {"local_path": path})
    return invoke_tool(
        "data_read",
        {
            "path": path,
            "engine": "polars" if engine_name == "polars" else "pandas",
            "mode": ctx.get("mode", "eager"),
            "estimated_memory_mb": est_mb,
            "purpose": "feature_engineering",
        },
    )


class FeatureAgent:
    name = "feature_engineer"

    def run(self, state: MLState) -> MLState:
        logger.info("[FeatureAgent] Starting feature engineering...")

        if not state.cleaned_dataset_path:
            raise ValueError("No cleaned dataset path. Run CleaningAgent first.")

        ctx = state.data_execution_context or {}
        df = _load_for_features(state)
        logger.info(f"Loaded cleaned dataset for features: {df.shape} (engine={ctx.get('engine', 'pandas')})")
        target_col = state.target_column

        all_new_features = []

        # Re-detect schema on cleaned data
        schema = SchemaDetector.detect(df)
        numerical_cols = [c for c in schema.numerical_columns if c != target_col]

        # ── 1. Datetime features ──────────────────────────────────────────
        # Note: Most datetime cols were dropped during cleaning after extraction.
        # This handles any remaining string columns that look like dates.
        datetime_candidates = [
            c for c in df.select_dtypes(include=["object"]).columns
            if c != target_col
        ]
        if datetime_candidates:
            df, dt_new = DatetimeFeatureExtractor.extract(df, datetime_candidates)
            all_new_features.extend(dt_new)
            logger.info(f"Datetime features created: {dt_new}")

        # ── 2. Interaction features ────────────────────────────────────────
        df, interaction_new = StatisticalFeatureEngineer.create_interaction_features(
            df, numerical_cols, target_col
        )
        all_new_features.extend(interaction_new)
        logger.info(f"Interaction features created: {len(interaction_new)}")

        # ── 3. Aggregation features ────────────────────────────────────────
        df, agg_new = StatisticalFeatureEngineer.create_aggregation_features(
            df, numerical_cols, target_col
        )
        all_new_features.extend(agg_new)
        logger.info(f"Aggregation features created: {len(agg_new)}")

        # ── 4. Feature selection ───────────────────────────────────────────
        selector = FeatureSelector()
        df, selected_features = selector.select(df, target_col)
        logger.info(
            f"Feature selection: dropped {len(selector.dropped_variance)} low-variance, "
            f"{len(selector.dropped_correlation)} correlated. "
            f"Remaining: {len(selected_features)}"
        )

        # ── Save feature set via ToolGateway ───────────────────────────────
        features_dir = Path(settings.FEATURES_DIR) / state.project_id
        feature_path = features_dir / "feature_set.csv"
        invoke_tool("artifact_write_csv", {"path": str(feature_path), "dataframe": df})
        invoke_tool("storage_upload", {"local_path": str(feature_path)})

        state.feature_set_path = str(feature_path)
        state.new_features = all_new_features
        state.selected_features = selected_features

        state.agent_outputs[self.name] = {
            "feature_set_path": str(feature_path),
            "new_features_created": all_new_features,
            "selected_features": selected_features,
            "total_features": len(df.columns),
            "dropped_low_variance": selector.dropped_variance,
            "dropped_high_correlation": selector.dropped_correlation,
        }

        logger.info(
            f"[FeatureAgent] Done. {len(all_new_features)} new features. "
            f"{len(selected_features)} selected. Shape: {df.shape}"
        )
        return state
