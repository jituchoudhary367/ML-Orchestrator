"""
Data Analyst Agent (Stage 3)
- Loads dataset
- Infers schema, detects missing values, outliers, class imbalance, correlations
- Generates human-readable data report
"""
import logging
from pathlib import Path
import pandas as pd
import numpy as np

from app.ml.analysis.profiler import DatasetProfiler
from app.ml.analysis.schema_detector import SchemaDetector
from app.ml.analysis.target_detector import TargetDetector
from app.ml.analysis.outlier_detector import OutlierDetector
from app.orchestrator.state import MLState

logger = logging.getLogger(__name__)


def _load_for_analysis(state: MLState) -> pd.DataFrame:
    """
    Load dataset for analysis using the execution context from state.
    For Dask, use a head sample to avoid full materialisation during analysis.
    For Polars, collect eagerly (analysis requires full scan for stats).
    Falls back to pd.read_csv when no context is set.
    """
    ctx = state.data_execution_context or {}
    engine_name = ctx.get("engine", "pandas")
    path = state.dataset_path

    if engine_name == "polars":
        try:
            from app.data.engine import PolarsEngine
            return PolarsEngine().read(path).to_pandas()
        except Exception as e:
            logger.warning(f"[AnalystAgent] Polars load failed ({e}), falling back to pandas.")

    elif engine_name == "dask":
        try:
            from app.data.engine import DaskEngine
            from config import settings
            dask_df = DaskEngine().read(path)
            # For analysis, use a representative sample
            sample_rows = settings.DATA_ENGINE_SAMPLE_ROWS
            return dask_df.head(n=sample_rows, compute=True)
        except Exception as e:
            logger.warning(f"[AnalystAgent] Dask sample failed ({e}), falling back to pandas.")

    # Pandas fallback
    return pd.read_csv(path)


class AnalystAgent:
    name = "analyst"

    def run(self, state: MLState) -> MLState:
        logger.info("[AnalystAgent] Starting data analysis...")
        dataset_path = Path(state.dataset_path)

        if not dataset_path.exists():
            raise FileNotFoundError(f"Dataset not found: {dataset_path}")

        ctx = state.data_execution_context or {}
        df = _load_for_analysis(state)
        engine_used = ctx.get("engine", "pandas")
        sampling_applied = ctx.get("sampling_required", False) or engine_used == "dask"

        logger.info(
            f"Loaded dataset for analysis: {df.shape[0]} rows × {df.shape[1]} cols "
            f"(engine={engine_used}, sampled={sampling_applied})"
        )

        # ── Schema detection ───────────────────────────────────────────────
        schema = SchemaDetector.detect(df)

        # ── Basic profiling ────────────────────────────────────────────────
        profile = DatasetProfiler.profile(df)

        # ── Target column detection ────────────────────────────────────────
        target_column = TargetDetector.detect(df, state.objective)
        if target_column:
            state.target_column = target_column

        # ── Outlier detection ─────────────────────────────────────────────
        outliers = OutlierDetector.detect(df, schema.numerical_columns)

        # ── Class imbalance detection (classification only) ────────────────
        class_imbalance = False
        class_distribution = {}
        if target_column and target_column in df.columns:
            vc = df[target_column].value_counts(normalize=True)
            class_distribution = vc.to_dict()
            min_ratio = float(vc.min())
            class_imbalance = min_ratio < 0.15   # minority < 15% → imbalanced

        # ── Correlation analysis ───────────────────────────────────────────
        correlations = {}
        if target_column and target_column in df.columns:
            try:
                num_cols = [c for c in schema.numerical_columns if c != target_column]
                if num_cols:
                    corr = df[num_cols].corrwith(df[target_column]).dropna()
                    correlations = {
                        k: round(float(v), 4) for k, v in corr.items()
                    }
            except Exception as e:
                logger.warning(f"Correlation analysis failed: {e}")

        # ── Recommendations ────────────────────────────────────────────────
        recommendations = self._generate_recommendations(
            profile, schema, outliers, class_imbalance, target_column
        )

        result = {
            **profile,
            "target_column": target_column,
            "numerical_columns": schema.numerical_columns,
            "categorical_columns": schema.categorical_columns,
            "datetime_columns": schema.datetime_columns,
            "boolean_columns": schema.boolean_columns,
            "text_columns": schema.text_columns,
            "outliers": outliers,
            "class_imbalance": class_imbalance,
            "class_distribution": {str(k): v for k, v in class_distribution.items()},
            "correlations_with_target": correlations,
            "recommendations": recommendations,
            # Engine context for transparency
            "engine_used": ctx.get("engine", "pandas"),
            "analysis_sampled": sampling_applied,
        }

        state.analysis_result = result
        state.agent_outputs[self.name] = result

        logger.info(
            f"[AnalystAgent] Done. Target: {target_column}, "
            f"Missing: {result['overall_missing_percentage']:.1f}%, "
            f"Imbalanced: {class_imbalance}"
        )
        return state

    def _generate_recommendations(
        self, profile, schema, outliers, class_imbalance, target_col
    ) -> list[str]:
        recs = []

        if profile["duplicates"] > 0:
            recs.append(f"Remove {profile['duplicates']} duplicate rows.")

        total_missing = sum(profile["missing_values"].values())
        if total_missing > 0:
            for col, cnt in profile["missing_values"].items():
                if cnt > 0:
                    pct = cnt / profile["rows"] * 100
                    if pct > 30:
                        recs.append(f"Drop column '{col}' — {pct:.0f}% missing.")
                    elif col in schema.numerical_columns:
                        recs.append(f"Impute '{col}' with median ({pct:.1f}% missing).")
                    else:
                        recs.append(f"Impute '{col}' with mode ({pct:.1f}% missing).")

        total_outliers = sum(outliers.values())
        if total_outliers > 0:
            recs.append(f"Detected {total_outliers} total outliers across numerical columns.")

        if class_imbalance:
            recs.append(
                "Class imbalance detected. Consider SMOTE oversampling or class_weight='balanced'."
            )

        recs.append("Scale numerical features using StandardScaler before training.")
        recs.append("Encode categorical variables with label or one-hot encoding.")

        if schema.datetime_columns:
            recs.append(
                f"Extract datetime features from: {', '.join(schema.datetime_columns)}."
            )

        return recs