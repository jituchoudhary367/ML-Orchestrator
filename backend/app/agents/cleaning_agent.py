"""
Data Cleaning Agent (Stage 4)
- Handles missing values (median for numeric, mode for categorical)
- Removes duplicates
- Encodes categorical variables
- Scales numeric columns
- Saves cleaned dataset to disk
"""
import logging
from pathlib import Path

import joblib
import pandas as pd

from app.harness.tool_gateway import invoke_tool
from app.ml.preprocessing.deduplicator import Deduplicator
from app.ml.preprocessing.encoder import CategoricalEncoder
from app.ml.preprocessing.imputer import SmartImputer
from app.ml.preprocessing.scaler import FeatureScaler
from app.orchestrator.state import MLState
from config import settings

logger = logging.getLogger(__name__)


def _load_for_cleaning(state: MLState) -> pd.DataFrame:
    """Load the raw dataset for the cleaning stage via the centralized ToolGateway."""
    ctx = state.data_execution_context or {}
    engine_name = ctx.get("engine", "pandas")
    path = state.dataset_path
    est_mb = float(ctx.get("estimated_memory_mb", 0) or 0)

    invoke_tool("storage_download", {"local_path": path})
    return invoke_tool(
        "data_read",
        {
            "path": path,
            "engine": engine_name,
            "mode": ctx.get("mode", "eager"),
            "estimated_memory_mb": est_mb,
            "purpose": "cleaning",
        },
    )


class CleaningAgent:
    name = "cleaner"

    def run(self, state: MLState) -> MLState:
        logger.info("[CleaningAgent] Starting data cleaning...")
        analysis = state.analysis_result

        if not analysis:
            raise ValueError("Analysis result is empty. Run AnalystAgent first.")

        ctx = state.data_execution_context or {}
        df = _load_for_cleaning(state)
        logger.info(f"Loaded dataset for cleaning: {df.shape} (engine={ctx.get('engine', 'pandas')})")


        # Pull schema info from analysis
        numerical_cols = analysis.get("numerical_columns", [])
        categorical_cols = analysis.get("categorical_columns", []) + analysis.get("text_columns", [])
        target_col = state.target_column or analysis.get("target_column")

        summary = {"steps": []}

        # ── 1. Remove duplicates ──────────────────────────────────────────
        df, dedup_info = Deduplicator.remove_duplicates(df)
        summary["steps"].append({"step": "deduplication", **dedup_info})
        logger.info(f"Dedup: removed {dedup_info['rows_removed']} rows")

        # ── 2. Drop columns with > 50% missing ───────────────────────────
        missing_pct = df.isnull().mean()
        cols_to_drop = missing_pct[missing_pct > 0.5].index.tolist()
        if cols_to_drop:
            df.drop(columns=cols_to_drop, inplace=True)
            numerical_cols = [c for c in numerical_cols if c not in cols_to_drop]
            categorical_cols = [c for c in categorical_cols if c not in cols_to_drop]
            summary["steps"].append({"step": "drop_high_missing", "dropped": cols_to_drop})
            logger.info(f"Dropped {len(cols_to_drop)} cols with >50% missing: {cols_to_drop}")

        # ── 3. Impute missing values ───────────────────────────────────────
        imputer = SmartImputer()
        df, impute_changes = imputer.fit_transform(df, numerical_cols, categorical_cols)
        summary["steps"].append({"step": "imputation", "changes": impute_changes})

        # ── 4. Encode categoricals ─────────────────────────────────────────
        encoder = CategoricalEncoder()
        df, encode_changes = encoder.fit_transform(df, categorical_cols, target_col)
        summary["steps"].append({"step": "encoding", "changes": encode_changes})

        # ── 5. Scale numerics ─────────────────────────────────────────────
        scaler = FeatureScaler()
        df, scale_changes = scaler.fit_transform(df, numerical_cols, target_col)
        summary["steps"].append({"step": "scaling", **scale_changes})

        # ── 6. Final type coercion — drop remaining non-numeric ───────────
        non_numeric = df.select_dtypes(exclude=["number"]).columns.tolist()
        if target_col in non_numeric:
            non_numeric.remove(target_col)
        if non_numeric:
            df.drop(columns=non_numeric, inplace=True)
            summary["steps"].append({"step": "drop_non_numeric", "dropped": non_numeric})

        # ── Save cleaned dataset & preprocessor via ToolGateway ────────────
        cleaned_dir = Path(settings.CLEANED_DIR) / state.project_id
        cleaned_path = cleaned_dir / "cleaned_dataset.csv"
        invoke_tool("artifact_write_csv", {"path": str(cleaned_path), "dataframe": df})

        preprocessor_path = cleaned_dir / "preprocessor.joblib"
        invoke_tool(
            "artifact_write_joblib",
            {"path": str(preprocessor_path), "payload": {"imputer": imputer, "encoder": encoder, "scaler": scaler}},
        )

        invoke_tool("storage_upload", {"local_path": str(cleaned_path)})
        invoke_tool("storage_upload", {"local_path": str(preprocessor_path)})

        summary["final_shape"] = {"rows": len(df), "cols": len(df.columns)}
        summary["final_columns"] = list(df.columns)

        state.cleaned_dataset_path = str(cleaned_path)
        state.preprocessor_path = str(preprocessor_path)
        state.cleaning_summary = summary

        # Keep target column updated if changed during encoding
        if target_col and target_col in df.columns:
            state.target_column = target_col

        state.agent_outputs[self.name] = {
            "cleaned_dataset_path": str(cleaned_path),
            "final_shape": summary["final_shape"],
            "steps_applied": len(summary["steps"]),
            "summary": summary,
        }

        logger.info(
            f"[CleaningAgent] Done. Final shape: {df.shape}. "
            f"Saved to: {cleaned_path}"
        )
        return state
