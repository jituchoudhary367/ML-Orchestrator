"""
Standardized Output Validation & Evidence/Provenance Verification Layer.

Deterministically checks:
- Pydantic output schema & data types
- Required output fields
- Referenced artifact existence & non-emptiness
- State consistency
- Agent-specific invariants
- Execution claims grounded in actual ToolGateway / LLMClient execution records
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.harness.contracts import AgentContract
from app.harness.session import LLMCallRecord
from app.harness.tool_gateway import ToolExecutionRecord
from app.harness.types import ValidationStatus
from app.orchestrator.state import MLState


class ValidationResult(BaseModel):
    """Structured outcome of output and provenance validation."""

    status: ValidationStatus
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    checked_rules: list[str] = Field(default_factory=list)
    evidence_verified: bool = True
    provenance: dict[str, Any] = Field(default_factory=dict)
    grounding_report: dict[str, Any] | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    claim_ids: list[str] = Field(default_factory=list)

    @property
    def is_acceptable(self) -> bool:
        return self.status in (ValidationStatus.VALID, ValidationStatus.VALID_WITH_WARNINGS)


def _is_finite_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


def _file_exists_nonempty(path: str | None) -> bool:
    if not path:
        return False
    p = Path(path)
    return p.exists() and p.is_file() and p.stat().st_size > 0


class OutputValidator:
    """Deterministic validator for agent outputs, state consistency, and execution provenance."""

    @classmethod
    @classmethod
    def validate(
        cls,
        *,
        agent_id: str,
        contract: AgentContract,
        state_after: MLState,
        tool_records: list[ToolExecutionRecord],
        llm_records: list[LLMCallRecord],
        raw_output: dict[str, Any] | None = None,
        state_before: MLState | None = None,
        evidence_registry: Any = None,
        provenance_tracker: Any = None,
        policy_engine: Any = None,
        verification_engine: Any = None,
        pointer: Any = None,
    ) -> ValidationResult:
        errors: list[str] = []
        warnings: list[str] = []
        checked_rules: list[str] = []
        evidence_verified = True
        grounding_report_dict: dict[str, Any] | None = None
        evidence_ids: list[str] = []
        claim_ids: list[str] = []
        provenance: dict[str, Any] = {
            "tool_calls_observed": len(tool_records),
            "llm_calls_observed": len(llm_records),
        }

        payload = raw_output if raw_output is not None else cls._extract_output_payload(agent_id, state_after)
        if not isinstance(payload, dict):
            return ValidationResult(
                status=ValidationStatus.INVALID,
                errors=[f"Agent '{agent_id}' produced missing or non-dict output payload."],
                checked_rules=["output_payload_present"],
                evidence_verified=False,
                provenance=provenance,
            )

        # 1. Required fields check
        checked_rules.append("required_output_fields")
        missing_fields = [f for f in contract.required_output_fields if f not in payload]
        if missing_fields:
            errors.append(f"Missing required output fields for '{agent_id}': {missing_fields}")

        # 2. Output schema validation
        checked_rules.append("output_schema")
        try:
            contract.output_schema.model_validate(payload)
        except ValidationError as exc:
            errors.append(f"Output schema validation failed for '{agent_id}': {exc.errors()}")

        # 3. Agent-specific invariants, artifact checks, and execution claim grounding
        canonical = contract.canonical_agent_id
        validator_fn = getattr(cls, f"_validate_{canonical}", None)
        if validator_fn is not None:
            v_errors, v_warnings, v_rules, v_ev_ok, v_prov = validator_fn(
                agent_id=agent_id,
                payload=payload,
                state=state_after,
                tool_records=tool_records,
                llm_records=llm_records,
            )
            errors.extend(v_errors)
            warnings.extend(v_warnings)
            checked_rules.extend(v_rules)
            if not v_ev_ok:
                evidence_verified = False
            provenance.update(v_prov)

        # 4. Phase 2 Grounding, Evidence & Provenance Verification
        if evidence_registry is not None and pointer is not None:
            from app.evidence.extractor import ClaimExtractor
            from app.evidence.cross_agent import CrossAgentConsistencyChecker
            from app.evidence.types import GroundingPolicyLevel

            # A. Process evidence and claim extraction + provenance lineage recording
            extracted_evs, extracted_claims, recorded_edges = ClaimExtractor.process_agent_execution(
                agent_id=agent_id,
                state_before=state_before or state_after,
                state_after=state_after,
                payload=payload,
                tool_records=tool_records,
                registry=evidence_registry,
                tracker=provenance_tracker,
                pointer=pointer,
            )
            evidence_ids = [e.evidence_id for e in extracted_evs]
            claim_ids = [c.claim_id for c in extracted_claims]
            checked_rules.append("grounding_claim_extraction")

            # B. Verify each claim deterministically
            v_results = []
            if verification_engine is not None:
                for claim in extracted_claims:
                    vr = verification_engine.verify_claim(claim)
                    v_results.append(vr)
                    evidence_registry.update_claim_verification(
                        claim.claim_id,
                        vr.outcome,
                        details={"discrepancies": vr.discrepancy_details, "rule": vr.rule_name},
                    )
                checked_rules.append("claim_deterministic_verification")

            # C. Check cross-agent consistency
            cross_res = CrossAgentConsistencyChecker.check_stage(agent_id, state_after)
            if not cross_res.is_consistent:
                errors.extend(cross_res.errors)
                warnings.extend(cross_res.warnings)
                evidence_verified = False
            checked_rules.append("cross_agent_consistency")

            # D. Evaluate Grounding Policy
            if policy_engine is not None:
                g_report = policy_engine.evaluate(
                    workflow_id=pointer.workflow_id,
                    project_id=pointer.project_id,
                    agent_id=agent_id,
                    execution_id=pointer.execution_id,
                    claims=extracted_claims,
                    verification_results=v_results,
                )
                grounding_report_dict = g_report.model_dump()
                checked_rules.append(f"grounding_policy_{g_report.policy_level.value}")

                if not g_report.passed:
                    if g_report.policy_level in (GroundingPolicyLevel.STRICT, GroundingPolicyLevel.CRITICAL):
                        errors.extend(g_report.blocking_reasons)
                        evidence_verified = False
                    else:
                        warnings.extend(g_report.blocking_reasons)

        # Determine final status
        if errors:
            status = ValidationStatus.INVALID
        elif not evidence_verified:
            status = ValidationStatus.UNVERIFIED
        elif warnings:
            status = ValidationStatus.VALID_WITH_WARNINGS
        else:
            status = ValidationStatus.VALID

        return ValidationResult(
            status=status,
            errors=errors,
            warnings=warnings,
            checked_rules=checked_rules,
            evidence_verified=evidence_verified,
            provenance=provenance,
            grounding_report=grounding_report_dict,
            evidence_ids=evidence_ids,
            claim_ids=claim_ids,
        )

    @staticmethod
    def _extract_output_payload(agent_id: str, state: MLState) -> dict[str, Any] | None:
        if agent_id in state.agent_outputs:
            return state.agent_outputs[agent_id]
        if agent_id == "reviewer":
            return state.agent_outputs.get("reviewer_pre") or state.agent_outputs.get("reviewer_post")
        return None

    # ── Per-Agent Deterministic Validators ───────────────────────────────────

    @staticmethod
    def _validate_planner(
        *, agent_id: str, payload: dict, state: MLState, tool_records: list, llm_records: list
    ):
        errors, warnings, rules = [], [], ["problem_type_valid", "execution_plan_non_empty", "llm_claim_grounded"]
        ev_ok = True
        if state.problem_type not in ("classification", "regression", "timeseries"):
            errors.append(f"State problem_type '{state.problem_type}' is invalid.")
        if not state.execution_plan:
            errors.append("State execution_plan must not be empty.")
        # Ground llm_used claim against execution records
        if payload.get("llm_used") is True:
            llm_tool_ok = any(r.tool_name == "llm_complete_json" and r.status == "success" for r in tool_records)
            if len(llm_records) == 0 and not llm_tool_ok:
                ev_ok = False
                warnings.append("Planner claimed llm_used=True without recorded LLM invocation.")
        return errors, warnings, rules, ev_ok, {"problem_type": state.problem_type}

    @staticmethod
    def _validate_analyst(
        *, agent_id: str, payload: dict, state: MLState, tool_records: list, llm_records: list
    ):
        errors, warnings, rules = [], [], ["dataset_exists", "positive_column_count", "missing_pct_bounded"]
        if not Path(state.dataset_path).exists():
            errors.append(f"Referenced dataset_path does not exist: {state.dataset_path}")
        if payload.get("columns", 0) <= 0:
            errors.append("Analyst reported 0 columns.")
        if payload.get("rows", 0) == 0:
            warnings.append("Analyst reported 0 rows in dataset.")
        if not state.analysis_result:
            errors.append("State analysis_result is empty.")
        return errors, warnings, rules, True, {"rows": payload.get("rows"), "columns": payload.get("columns")}

    @staticmethod
    def _validate_cleaner(
        *, agent_id: str, payload: dict, state: MLState, tool_records: list, llm_records: list
    ):
        errors, warnings, rules = [], [], ["cleaned_dataset_artifact_exists", "preprocessor_artifact_exists", "non_empty_final_shape"]
        cleaned_path = payload.get("cleaned_dataset_path") or state.cleaned_dataset_path
        if not _file_exists_nonempty(cleaned_path):
            errors.append(f"Cleaned dataset artifact missing or empty: {cleaned_path}")
        if state.preprocessor_path and not _file_exists_nonempty(state.preprocessor_path):
            errors.append(f"Preprocessor artifact missing or empty: {state.preprocessor_path}")
        final_shape = payload.get("final_shape", {})
        if final_shape.get("rows", 0) <= 0 or final_shape.get("cols", 0) <= 0:
            errors.append(f"Cleaned dataset has invalid final_shape: {final_shape}")
        if state.cleaned_dataset_path != cleaned_path:
            errors.append("State cleaned_dataset_path inconsistent with agent output.")
        return errors, warnings, rules, True, {"cleaned_dataset_path": cleaned_path}

    @staticmethod
    def _validate_feature_engineer(
        *, agent_id: str, payload: dict, state: MLState, tool_records: list, llm_records: list
    ):
        errors, warnings, rules = [], [], ["feature_set_artifact_exists", "total_features_positive"]
        feat_path = payload.get("feature_set_path") or state.feature_set_path
        if not _file_exists_nonempty(feat_path):
            errors.append(f"Feature set artifact missing or empty: {feat_path}")
        if payload.get("total_features", 0) <= 0:
            errors.append("Feature engineer produced 0 total_features.")
        if not payload.get("selected_features"):
            warnings.append("No selected_features listed in feature engineering output.")
        return errors, warnings, rules, True, {"feature_set_path": feat_path}

    @staticmethod
    def _validate_model_selector(
        *, agent_id: str, payload: dict, state: MLState, tool_records: list, llm_records: list
    ):
        errors, warnings, rules = [], [], ["candidates_non_empty"]
        if not state.candidate_models:
            errors.append("State candidate_models is empty after ModelAgent execution.")
        return errors, warnings, rules, True, {"candidate_count": len(state.candidate_models)}

    @staticmethod
    def _validate_trainer(
        *, agent_id: str, payload: dict, state: MLState, tool_records: list, llm_records: list
    ):
        errors, warnings, rules = [], [], ["best_model_artifact_exists", "winner_in_training_results", "finite_winner_score"]
        model_path = payload.get("model_path") or state.best_model_path
        if not _file_exists_nonempty(model_path):
            errors.append(f"Trained model artifact missing or empty: {model_path}")
        winner = payload.get("winner")
        if winner != state.best_model_name:
            errors.append(f"Winner '{winner}' does not match state.best_model_name '{state.best_model_name}'.")
        if winner and state.training_results and winner not in state.training_results:
            errors.append(f"Winner '{winner}' is not present in state.training_results.")
        score = payload.get("winner_score")
        if not _is_finite_number(score):
            errors.append(f"Winner score is not a finite number: {score}")
        return errors, warnings, rules, True, {"winner": winner, "model_path": model_path}

    @staticmethod
    def _validate_evaluator(
        *, agent_id: str, payload: dict, state: MLState, tool_records: list, llm_records: list
    ):
        errors, warnings, rules = [], [], ["model_artifact_exists", "metrics_non_empty", "finite_primary_metric"]
        if not _file_exists_nonempty(state.best_model_path):
            errors.append(f"Evaluated model artifact missing: {state.best_model_path}")
        if not _is_finite_number(payload.get("primary_metric_value")):
            errors.append("Evaluation primary_metric_value is not finite.")
        if not state.evaluation_report:
            errors.append("State evaluation_report is empty.")
        if not payload.get("top_features"):
            warnings.append("No feature importances produced during evaluation.")
        return errors, warnings, rules, True, {"primary_metric_value": payload.get("primary_metric_value")}

    @staticmethod
    def _validate_reviewer(
        *, agent_id: str, payload: dict, state: MLState, tool_records: list, llm_records: list
    ):
        errors, warnings, rules = [], [], ["decision_valid", "status_consistent_with_decision"]
        decision = payload.get("decision")
        if agent_id in ("reviewer_pre", "reviewer") and state.reviewer_pre_decision is not None:
            if decision == "blocked" and state.status != "blocked":
                errors.append("Reviewer decision is 'blocked' but state.status is not 'blocked'.")
        if agent_id == "reviewer_pre" and not payload.get("gates_checked"):
            errors.append("Pre-deploy reviewer must report non-empty gates_checked.")
        return errors, warnings, rules, True, {"decision": decision}

    @staticmethod
    def _validate_deployer(
        *, agent_id: str, payload: dict, state: MLState, tool_records: list, llm_records: list
    ):
        errors, warnings, rules = [], [], ["deployment_files_exist", "deployment_status_grounded"]
        ev_ok = True
        for key in ("server_code_path", "dockerfile_path"):
            p = payload.get(key)
            if not _file_exists_nonempty(p):
                errors.append(f"Deployment artifact '{key}' missing or empty: {p}")

        dep_status = payload.get("deployment_status")
        if dep_status == "running":
            docker_run_ok = any(
                r.tool_name == "docker_run" and r.status == "success" for r in tool_records
            )
            if tool_records and not docker_run_ok:
                errors.append("DeploymentAgent claimed status 'running' without successful docker_run tool record.")
        elif dep_status == "docker_unavailable":
            warnings.append("Docker unavailable in environment; deployment container not started.")
        return errors, warnings, rules, ev_ok, {"deployment_status": dep_status}

    @staticmethod
    def _validate_monitor(
        *, agent_id: str, payload: dict, state: MLState, tool_records: list, llm_records: list
    ):
        errors, warnings, rules = [], [], ["finite_drift_score"]
        drift_score = payload.get("drift_score")
        if not _is_finite_number(drift_score) or float(drift_score) < 0.0:
            errors.append(f"Invalid drift_score: {drift_score}")
        if not payload.get("feature_drifts"):
            warnings.append("No feature_drifts computed during monitoring.")
        return errors, warnings, rules, True, {"drift_score": drift_score}

    @staticmethod
    def _validate_self_healer(
        *, agent_id: str, payload: dict, state: MLState, tool_records: list, llm_records: list
    ):
        from app.orchestrator.self_healer import ALLOWED_FIX_IDS

        errors, warnings, rules = [], [], ["fix_id_in_allowed_catalog", "manual_review_not_autofixable"]
        fix_id = payload.get("fix_id")
        if fix_id not in ALLOWED_FIX_IDS:
            errors.append(f"SelfHealer returned disallowed fix_id '{fix_id}'.")
        if fix_id == "manual_review" and payload.get("auto_fixable") is True:
            errors.append("SelfHealer returned fix_id='manual_review' with auto_fixable=True.")
        return errors, warnings, rules, True, {"fix_id": fix_id, "source": payload.get("source")}
