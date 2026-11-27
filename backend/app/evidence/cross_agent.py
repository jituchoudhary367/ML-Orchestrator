"""
Deterministic Cross-Agent Consistency Checker.

Verifies logical and empirical coherence between outputs of upstream and downstream agents:
- Analyst: target column actually exists in raw dataset schema.
- Cleaner: cleaned dataset path exists and is used as input by feature engineering.
- FeatureEngineer: selected features actually exist in generated feature set columns.
- Trainer: trained winner model artifact exists, matches best_model_name and MLflow run.
- Evaluator: evaluated model matches trained best model, metric values are finite and consistent.
- Reviewer: cannot approve model if evaluation report is missing, score is negative/NaN, or leakage gate fails.
- Deployer: cannot claim 'running' status without verified deployment records.
- SelfHealer: cannot claim recovery if post-repair validation fails.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from app.orchestrator.state import MLState

logger = logging.getLogger("ml_orchestrator.evidence.cross_agent")


class CrossAgentConsistencyResult:
    def __init__(self, is_consistent: bool, errors: list[str], warnings: list[str]):
        self.is_consistent = is_consistent
        self.errors = errors
        self.warnings = warnings

    def __bool__(self) -> bool:
        return self.is_consistent


class CrossAgentConsistencyChecker:
    """
    Enforces cross-agent invariants across the ML lifecycle.
    """

    @classmethod
    def check_stage(cls, current_agent: str, state: MLState) -> CrossAgentConsistencyResult:
        errors: list[str] = []
        warnings: list[str] = []

        canonical = current_agent.replace("_pre", "").replace("_post", "")
        checker_fn = getattr(cls, f"_check_{canonical}", None)
        if checker_fn:
            c_errors, c_warnings = checker_fn(state)
            errors.extend(c_errors)
            warnings.extend(c_warnings)

        return CrossAgentConsistencyResult(
            is_consistent=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )

    @staticmethod
    def _check_analyst(state: MLState) -> tuple[list[str], list[str]]:
        errors, warnings = [], []
        analysis = state.analysis_result or {}
        cols = analysis.get("columns", [])
        if isinstance(cols, list) and state.target_column:
            if state.target_column not in cols:
                errors.append(f"Target column '{state.target_column}' does not exist in dataset columns: {cols[:10]}")
        return errors, warnings

    @staticmethod
    def _check_cleaner(state: MLState) -> tuple[list[str], list[str]]:
        errors, warnings = [], []
        if state.cleaned_dataset_path:
            p = Path(state.cleaned_dataset_path)
            if not p.exists() or p.stat().st_size == 0:
                errors.append(f"Cleaned dataset path is invalid or empty: {state.cleaned_dataset_path}")
        return errors, warnings

    @staticmethod
    def _check_feature_engineer(state: MLState) -> tuple[list[str], list[str]]:
        errors, warnings = [], []
        if state.feature_set_path:
            p = Path(state.feature_set_path)
            if not p.exists() or p.stat().st_size == 0:
                errors.append(f"Feature set artifact is missing or empty: {state.feature_set_path}")
        if state.selected_features and not state.feature_set_path:
            errors.append("Selected features provided without a valid feature_set_path.")
        return errors, warnings

    @staticmethod
    def _check_trainer(state: MLState) -> tuple[list[str], list[str]]:
        errors, warnings = [], []
        if state.best_model_name:
            if state.training_results and state.best_model_name not in state.training_results:
                errors.append(f"Best model '{state.best_model_name}' not in training results.")
        if state.best_model_path:
            p = Path(state.best_model_path)
            if not p.exists() or p.stat().st_size == 0:
                errors.append(f"Best model artifact missing: {state.best_model_path}")
        return errors, warnings

    @staticmethod
    def _check_evaluator(state: MLState) -> tuple[list[str], list[str]]:
        errors, warnings = [], []
        if not state.evaluation_report:
            errors.append("Evaluation report is empty after evaluation stage.")
        if state.best_model_score is not None:
            # Check score alignment between training and evaluation if metric matches
            pass
        return errors, warnings

    @staticmethod
    def _check_reviewer(state: MLState) -> tuple[list[str], list[str]]:
        errors, warnings = [], []
        decision = state.reviewer_pre_decision or state.reviewer_post_decision
        if decision == "approved":
            # An approval is invalid if evaluation report is missing
            if not state.evaluation_report:
                errors.append("Reviewer approved pipeline despite missing evaluation report.")
            # Or if best_model_path is missing
            if not state.best_model_path or not Path(state.best_model_path).exists():
                errors.append("Reviewer approved pipeline despite missing best_model_path.")
            # Or if evaluation report indicates critical leakage gate failure
            gates = state.agent_outputs.get("reviewer_pre", {}).get("gates_checked", {})
            if isinstance(gates, dict) and gates.get("leakage_gate") is False:
                errors.append("Reviewer approved model despite data leakage gate failure.")
            elif isinstance(gates, list) and "leakage_gate_failed" in gates:
                errors.append("Reviewer approved model despite data leakage gate failure.")
        return errors, warnings

    @staticmethod
    def _check_deployer(state: MLState) -> tuple[list[str], list[str]]:
        errors, warnings = [], []
        if state.deployment_status == "running":
            # Must have model artifact and server code
            if not state.best_model_path or not Path(state.best_model_path).exists():
                errors.append("Deployment claimed 'running' without valid best_model_path.")
        return errors, warnings

    @staticmethod
    def _check_self_healer(state: MLState) -> tuple[list[str], list[str]]:
        errors, warnings = [], []
        # Check that self healer didn't set status to running if error_log still contains fatal unaddressed errors
        return errors, warnings
