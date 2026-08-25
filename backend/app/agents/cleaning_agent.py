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

from app.ml.preprocessing.deduplicator import Deduplicator
from app.ml.preprocessing.encoder import CategoricalEncoder
from app.ml.preprocessing.imputer import SmartImputer
from app.ml.preprocessing.scaler import FeatureScaler
from app.orchestrator.state import MLState
from config import settings

logger = logging.getLogger(__name__)


def _load_for_cleaning(state: MLState) -> pd.DataFrame:
    """
    Load the raw dataset for the cleaning stage.
    Uses engine context from state; falls back to pd.read_csv.
    For Dask, materialises to pandas (cleaning requires full mutations).
    """
    ctx = state.data_execution_context or {}
    engine_name = ctx.get("engine", "pandas")
    path = state.dataset_path
    est_mb = ctx.get("estimated_memory_mb", 0)

    from app.services.storage_service import StorageService
    StorageService().download_file(path)

    if engine_name == "polars":
        try:
            from app.data.engine import PolarsEngine
            return PolarsEngine().to_pandas(PolarsEngine().read_lazy(path), estimated_mb=est_mb)
        except Exception as e:
            logger.warning(f"[CleaningAgent] Polars load failed ({e}), falling back to pandas.")

    elif engine_name == "dask":
        try:
            from app.data.engine import DaskEngine
            from app.data.memory import get_available_memory_mb, is_safe_to_load
            dask_df = DaskEngine().read(path)
            avail = get_available_memory_mb()
            if is_safe_to_load(est_mb, avail):
                return dask_df.compute()
            else:
                # Sample down to safe limit
                from config import settings as cfg
                logger.warning(
                    "[CleaningAgent] Dask materialise would exceed safe memory; sampling."
                )
                return dask_df.head(n=cfg.DATA_ENGINE_SAMPLE_ROWS, compute=True)
        except Exception as e:
            logger.warning(f"[CleaningAgent] Dask load failed ({e}), falling back to pandas.")

    return pd.read_csv(path)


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

        # ── Save cleaned dataset ───────────────────────────────────────────
        cleaned_dir = Path(settings.CLEANED_DIR) / state.project_id
        cleaned_dir.mkdir(parents=True, exist_ok=True)
        cleaned_path = cleaned_dir / "cleaned_dataset.csv"
        df.to_csv(cleaned_path, index=False)

        # ── Save preprocessing objects for inference ───────────────────────
        preprocessor_path = cleaned_dir / "preprocessor.joblib"
        joblib.dump({"imputer": imputer, "encoder": encoder, "scaler": scaler}, preprocessor_path)

        from app.services.storage_service import StorageService
        storage = StorageService()
        storage.upload_file(str(cleaned_path))
        storage.upload_file(str(preprocessor_path))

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
