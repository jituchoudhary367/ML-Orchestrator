"""
Self-Healer — diagnoses pipeline failures using the LLM and applies
safe automated fixes or pauses for user approval.
"""
import json
import logging
from datetime import datetime

from app.llm.client import get_llm_client
from app.orchestrator.state import MLState

logger = logging.getLogger(__name__)

MAX_SELF_HEAL_RETRIES = 3

# Catalogue of safe auto-fix patterns
# Each entry: (pattern_str, fix_id, description)
SAFE_FIX_PATTERNS = [
    ("nan", "re_impute", "Re-impute missing values in all columns using median/mode strategy"),
    ("null", "re_impute", "Re-impute missing values in all columns using median/mode strategy"),
    ("missing value", "re_impute", "Re-impute missing values in all columns using median/mode strategy"),
    ("schema mismatch", "drop_unknown_cols", "Drop columns not present in training schema"),
    ("unexpected column", "drop_unknown_cols", "Drop columns not present in training schema"),
    ("out of memory", "switch_to_dask", "Switch data engine to Dask for partitioned out-of-core processing"),
    ("memory error", "switch_to_dask", "Switch data engine to Dask for partitioned out-of-core processing"),
    ("memoryerror", "switch_to_dask", "Switch data engine to Dask for partitioned out-of-core processing"),
    ("resource exhausted", "switch_to_dask", "Switch data engine to Dask for partitioned out-of-core processing"),
    ("dask", "reduce_partition_size", "Reduce Dask partition size to decrease per-partition memory usage"),
    ("partition", "reduce_partition_size", "Reduce Dask partition size to decrease per-partition memory usage"),
    ("polars", "switch_to_pandas", "Fall back to Pandas engine for compatibility"),
    ("lazyframe", "switch_to_pandas", "Fall back to Pandas engine for compatibility"),
    ("unicode", "force_utf8", "Re-read dataset forcing UTF-8 encoding"),
    ("encoding", "force_utf8", "Re-read dataset forcing UTF-8 encoding"),
    ("empty feature", "skip_feature_eng", "Skip feature engineering and use cleaned dataset directly"),
    ("no features", "skip_feature_eng", "Skip feature engineering and use cleaned dataset directly"),
    ("file not found", "reset_dataset_path", "Reset dataset path from database record"),
    ("permission denied", "reset_dataset_path", "Reset dataset path from database record"),
    ("reduce_model_complexity", "reduce_model_complexity", "Reduce max_depth and n_estimators by 50%"),
    ("timeout", "enable_sampling", "Enable dataset sampling to reduce processing time"),
    ("computation failed", "enable_sampling", "Enable dataset sampling to reduce processing time"),
]

UNSAFE_FIX_PATTERNS = [
    "model architecture",
    "hyperparameter",
    "label error",
    "data quality",
    "target leak",
    "data leakage",
    "invalid target",
    "corrupt dataset",
]

# Valid fix IDs the LLM is allowed to return
ALLOWED_FIX_IDS = {
    "re_impute",
    "drop_unknown_cols",
    "reduce_model_complexity",
    "force_utf8",
    "skip_feature_eng",
    "reset_dataset_path",
    "switch_to_dask",
    "switch_to_pandas",
    "reduce_partition_size",
    "enable_sampling",
    "manual_review",
}


class SelfHealer:
    def __init__(self, db=None):
        self.db = db

    def diagnose(
        self,
        error: str,
        stage_name: str,
        state: MLState,
    ) -> dict:
        """
        Classify the error and propose a fix.
        First tries rule-based matching; falls back to LLM.
        """
        error_lower = error.lower()

        # ── Rule-based fast path ───────────────────────────────────────────
        for pattern, fix_id, description in SAFE_FIX_PATTERNS:
            if pattern in error_lower:
                return {
                    "cause": pattern,
                    "fix_id": fix_id,
                    "description": description,
                    "auto_fixable": True,
                    "source": "rule_based",
                }

        for pattern in UNSAFE_FIX_PATTERNS:
            if pattern in error_lower:
                return {
                    "cause": pattern,
                    "fix_id": "manual_review",
                    "description": f"Issue with {pattern} detected. Requires manual review.",
                    "auto_fixable": False,
                    "source": "rule_based",
                }

        # ── LLM-assisted diagnosis ─────────────────────────────────────────
        llm_client = get_llm_client(state.user_id)
        if llm_client.available:
            try:
                system = (
                    "You are an ML pipeline debugger. Given a pipeline stage error, "
                    "classify it and propose a fix. Reply with valid JSON only:\n"
                    '{"cause": str, "fix_id": str, "description": str, "auto_fixable": bool}\n'
                    "fix_id must be one of: re_impute | drop_unknown_cols | reduce_model_complexity | "
                    "force_utf8 | skip_feature_eng | reset_dataset_path | switch_to_dask | "
                    "switch_to_pandas | reduce_partition_size | enable_sampling | manual_review"
                )
                user_msg = (
                    f"Stage: {stage_name}\n"
                    f"Error: {error}\n"
                    f"Problem type: {state.problem_type}\n"
                    f"Dataset path exists: {bool(state.dataset_path)}"
                )
                result = llm_client.complete_json(system, user_msg)
                if result:
                    # Validate fix_id against whitelist — LLM cannot invent new fix IDs
                    fix_id = result.get("fix_id", "manual_review")
                    if fix_id not in ALLOWED_FIX_IDS:
                        logger.warning(
                            f"[SelfHealer] LLM returned unknown fix_id '{fix_id}'. "
                            "Replacing with 'manual_review'."
                        )
                        result["fix_id"] = "manual_review"
                        result["auto_fixable"] = False
                    result["source"] = "llm"
                    return result
            except Exception as e:
                logger.warning(f"LLM diagnosis failed: {e}")

        # ── Fallback ───────────────────────────────────────────────────────
        return {
            "cause": "unknown",
            "fix_id": "manual_review",
            "description": f"Unrecognised error at stage '{stage_name}'. Manual review required.",
            "auto_fixable": False,
            "source": "fallback",
        }

    def can_auto_fix(self, diagnosis: dict) -> bool:
        return diagnosis.get("auto_fixable", False)

    def apply_fix(self, diagnosis: dict, state: MLState) -> MLState:
        """Apply the diagnosed fix to the MLState."""
        fix_id = diagnosis.get("fix_id", "")
        logger.info(f"[SelfHealer] Applying fix: {fix_id}")

        if fix_id == "re_impute":
            # Signal to the analyst/cleaner agent to re-impute
            state.cleaning_summary["force_reimput"] = True
            state.cleaned_dataset_path = None  # Force re-clean

        elif fix_id == "drop_unknown_cols":
            state.cleaning_summary["drop_unknown_cols"] = True
            state.cleaned_dataset_path = None

        elif fix_id == "reduce_model_complexity":
            # Reduce model config
            for candidate in state.candidate_models:
                candidate["n_estimators"] = max(50, candidate.get("n_estimators", 100) // 2)
                candidate["max_depth"] = max(3, candidate.get("max_depth", 6) // 2)

        elif fix_id == "force_utf8":
            state.analysis_result["encoding"] = "utf-8"
            state.cleaned_dataset_path = None

        elif fix_id == "skip_feature_eng":
            state.feature_set_path = state.cleaned_dataset_path
            state.new_features = []

        elif fix_id == "reset_dataset_path":
            # Path will be re-fetched from DB by executor
            pass

        # ── Data engine fixes (Phase 3) ───────────────────────────────────
        elif fix_id == "switch_to_dask":
            ctx = state.data_execution_context or {}
            ctx["engine"] = "dask"
            ctx["mode"] = "partitioned"
            ctx["reason"] = "self_healer: switched to dask after memory failure"
            state.data_execution_context = ctx
            # Force re-cleaning with new engine
            state.cleaned_dataset_path = None
            state.feature_set_path = None
            logger.info("[SelfHealer] Engine switched to Dask.")

        elif fix_id == "switch_to_pandas":
            ctx = state.data_execution_context or {}
            ctx["engine"] = "pandas"
            ctx["mode"] = "eager"
            ctx["reason"] = "self_healer: switched to pandas for compatibility"
            state.data_execution_context = ctx
            state.cleaned_dataset_path = None
            state.feature_set_path = None
            logger.info("[SelfHealer] Engine switched to Pandas.")

        elif fix_id == "reduce_partition_size":
            ctx = state.data_execution_context or {}
            current_partition_mb = ctx.get("partition_size_mb", 128.0)
            ctx["partition_size_mb"] = max(32.0, current_partition_mb / 2)
            ctx["reason"] = "self_healer: reduced partition size"
            state.data_execution_context = ctx
            logger.info(f"[SelfHealer] Dask partition size reduced to {ctx['partition_size_mb']} MB.")

        elif fix_id == "enable_sampling":
            ctx = state.data_execution_context or {}
            ctx["sampling_required"] = True
            ctx["reason"] = "self_healer: enabled sampling due to timeout/compute failure"
            state.data_execution_context = ctx
            state.cleaned_dataset_path = None
            state.feature_set_path = None
            logger.info("[SelfHealer] Sampling enabled.")

        return state

    def log_attempt(
        self,
        diagnosis: dict,
        outcome: str,
        stage_name: str,
        task,
        db,
    ):
        """Append a self-heal attempt to the AgentTask record."""
        if not task or not db:
            return
        try:
            existing = json.loads(task.self_heal_attempts or "[]")
        except Exception:
            existing = []

        existing.append({
            "stage": stage_name,
            "cause": diagnosis.get("cause"),
            "fix_id": diagnosis.get("fix_id"),
            "description": diagnosis.get("description"),
            "auto_fixable": diagnosis.get("auto_fixable"),
            "outcome": outcome,
            "timestamp": datetime.utcnow().isoformat(),
        })
        task.self_heal_attempts = json.dumps(existing)
        db.commit()
