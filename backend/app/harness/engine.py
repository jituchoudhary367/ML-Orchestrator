"""
Central Agent Harness Engine.

Controls, validates, governs, and observes every agent execution across
the 14-step lifecycle without replacing LangGraph, Celery, Redis Streams,
MLflow, or SelfHealer.
"""
from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.events.outbox import emit_event
from app.events.schemas import DomainEvent
from app.events.types import EventType
from app.evidence.policies import GroundingPolicyEngine, default_grounding_policy_engine
from app.evidence.provenance import ProvenanceTracker, default_provenance_tracker
from app.evidence.registry import EvidenceRegistry, default_evidence_registry
from app.evidence.schemas import ProvenancePointer
from app.evidence.verification import ClaimVerificationEngine
from app.harness.budgets import BudgetController, default_workflow_budget
from app.harness.context import (
    ExecutionContext,
    StateController,
    StateValidationResult,
    collect_artifact_refs,
    estimate_context_bytes,
)
from app.harness.contracts import AgentContract, ContractRegistry, default_contract_registry
from app.harness.recovery import RecoveryController, RecoveryDecision, classify_failure
from app.harness.session import HarnessRunSession, reset_active_session, set_active_session
from app.harness.telemetry import ExecutionTelemetry, TelemetryEmitter
from app.harness.tool_gateway import ToolGateway, default_tool_gateway
from app.harness.types import (
    BudgetExceededError,
    ExecutionCancelledError,
    ExecutionOutcome,
    FailureCategory,
    InputValidationError,
    OutputValidationError,
    PolicyViolationError,
    StateValidationError,
    ValidationStatus,
)
from app.harness.validation import OutputValidator, ValidationResult
from app.orchestrator.self_healer import MAX_SELF_HEAL_RETRIES, SelfHealer
from app.orchestrator.state import MLState

logger = logging.getLogger("ml_orchestrator.harness")


class HarnessExecutionResult(BaseModel):
    """Structured result returned by AgentHarness.execute_agent()."""

    execution_id: str
    trace_id: str
    workflow_id: str
    agent_id: str
    agent_version: str
    outcome: ExecutionOutcome
    state: MLState
    validation_result: ValidationResult | None = None
    state_validation: StateValidationResult | None = None
    failure_category: FailureCategory | None = None
    error: str | None = None
    telemetry: ExecutionTelemetry
    recovery_decision: RecoveryDecision | None = None

    model_config = {"arbitrary_types_allowed": True}

    @property
    def succeeded(self) -> bool:
        return self.outcome in (
            ExecutionOutcome.SUCCEEDED,
            ExecutionOutcome.SUCCEEDED_WITH_WARNINGS,
            ExecutionOutcome.BLOCKED,
        )


class AgentHarness:
    """
    Centralized governance and execution harness for all 11 specialized agents.
    """

    def __init__(
        self,
        *,
        db: Session | None = None,
        contracts: ContractRegistry | None = None,
        tool_gateway: ToolGateway | None = None,
        workflow_budget: BudgetController | None = None,
        healer: SelfHealer | None = None,
        evidence_registry: EvidenceRegistry | None = None,
        provenance_tracker: ProvenanceTracker | None = None,
        policy_engine: GroundingPolicyEngine | None = None,
        verification_engine: ClaimVerificationEngine | None = None,
        workflow_id: str | None = None,
        trace_id: str | None = None,
        correlation_id: str | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ):
        self.db = db
        self.contracts = contracts or default_contract_registry
        self.tool_gateway = tool_gateway or default_tool_gateway
        self.workflow_budget = workflow_budget or default_workflow_budget()
        self.healer = healer or SelfHealer(db)
        self.recovery = RecoveryController(healer=self.healer, contracts=self.contracts)
        self.evidence_registry = evidence_registry or (EvidenceRegistry(db=db) if db else default_evidence_registry)
        self.provenance_tracker = provenance_tracker or (ProvenanceTracker(db=db) if db else default_provenance_tracker)
        self.policy_engine = policy_engine or default_grounding_policy_engine
        self.verification_engine = verification_engine or ClaimVerificationEngine(self.evidence_registry)
        self.workflow_id = workflow_id or f"wf_{uuid.uuid4().hex[:16]}"
        self.trace_id = trace_id or f"trace_{uuid.uuid4().hex[:16]}"
        self.correlation_id = correlation_id or self.trace_id
        self.cancel_check = cancel_check

    def execute_agent(
        self,
        agent_id: str,
        agent_fn: Callable[[MLState], MLState],
        state: MLState,
        *,
        extra_inputs: dict[str, Any] | None = None,
        parent_execution_id: str | None = None,
        attempt: int = 0,
        idempotency_key: str | None = None,
        contract_override: AgentContract | None = None,
        emit_outbox: bool = True,
    ) -> HarnessExecutionResult:
        """
        Run a single agent execution through the 14-step governed harness lifecycle.
        Never mutates `state` unless output and state transition validations pass.
        """
        started_at = datetime.now(timezone.utc)
        t0 = time.monotonic()
        execution_id = f"exec_{uuid.uuid4().hex[:16]}"

        # Step 1: Load agent configuration and contract policies
        contract = contract_override or self.contracts.get(agent_id)
        agent_budget = BudgetController(
            limits=contract.budgets,
            scope="agent",
            parent_workflow_budget=self.workflow_budget,
        )

        # Ensure trace identifiers propagate on state
        if getattr(state, "workflow_id", None) is None:
            state.workflow_id = self.workflow_id
        if getattr(state, "trace_id", None) is None:
            state.trace_id = self.trace_id

        input_dataset_refs, input_artifact_refs = collect_artifact_refs(state)
        input_artifacts_dump = [r.model_dump() for r in (*input_dataset_refs, *input_artifact_refs)]

        ctx: ExecutionContext | None = None
        session: HarnessRunSession | None = None
        validation_result: ValidationResult | None = None
        state_validation: StateValidationResult | None = None
        failure_category: FailureCategory | None = None
        error_msg: str | None = None
        outcome = ExecutionOutcome.FAILED
        recovery_meta: dict[str, Any] | None = None

        # Emit harness.execution_started
        self._emit_start_event(
            execution_id=execution_id,
            project_id=state.project_id,
            user_id=state.user_id,
            agent_id=agent_id,
            agent_version=contract.version,
            attempt=attempt,
            emit_outbox=emit_outbox,
        )

        try:
            # Step 4 (early): Check cancellation before input/execution work
            if self.cancel_check and self.cancel_check():
                raise ExecutionCancelledError(f"Execution cancelled before starting '{agent_id}'.")

            # Step 2: Validate incoming execution context and input schema
            validated_inputs = StateController.validate_inputs(state, contract, extra_inputs=extra_inputs)

            # Step 3: Construct bounded agent state snapshot and execution context
            bounded_before = StateController.build_bounded_state(state, contract)
            bounded_working = StateController.build_bounded_state(state, contract)
            ctx = StateController.build_execution_context(
                full_state=state,
                bounded_state=bounded_before,
                contract=contract,
                validated_inputs=validated_inputs,
                workflow_id=self.workflow_id,
                trace_id=self.trace_id,
                execution_id=execution_id,
                parent_execution_id=parent_execution_id,
                attempt=attempt,
                idempotency_key=idempotency_key,
                cancel_check=self.cancel_check,
            )

            # Step 5: Enforce context size, memory, and time budgets
            ctx_bytes = estimate_context_bytes(
                {"state_snapshot": ctx.state_snapshot, "agent_context": ctx.agent_context}
            )
            agent_budget.check_context_size(ctx_bytes)
            agent_budget.check_memory_budget()
            agent_budget.check_time_budget()

            # Step 6: Execute agent inside active HarnessRunSession
            session = HarnessRunSession(
                context=ctx,
                budget=agent_budget,
                gateway=self.tool_gateway,
            )
            token = set_active_session(session)
            try:
                candidate_after = agent_fn(bounded_working)
            finally:
                reset_active_session(token)

            # Check cancellation and time budget post-execution
            if ctx.is_cancelled():
                raise ExecutionCancelledError(f"Execution cancelled during '{agent_id}'.")
            agent_budget.check_time_budget()
            agent_budget.check_memory_budget()

            # Step 7 & 8 & 10: Capture execution metadata, validate output contract, evidence & provenance
            pointer = ProvenancePointer(
                workflow_id=self.workflow_id,
                project_id=state.project_id,
                agent_id=agent_id,
                execution_id=execution_id,
                trace_id=self.trace_id,
                parent_execution_id=parent_execution_id,
            )
            validation_result = OutputValidator.validate(
                agent_id=agent_id,
                contract=contract,
                state_after=candidate_after,
                tool_records=session.tool_records,
                llm_records=session.llm_records,
                state_before=bounded_before,
                evidence_registry=self.evidence_registry,
                provenance_tracker=self.provenance_tracker,
                policy_engine=self.policy_engine,
                verification_engine=self.verification_engine,
                pointer=pointer,
            )
            if not validation_result.is_acceptable:
                if validation_result.status == ValidationStatus.UNVERIFIED:
                    raise OutputValidationError(
                        f"Output for '{agent_id}' is unverified: {'; '.join(validation_result.warnings or validation_result.errors)}",
                        details={"validation_result": validation_result.model_dump()},
                    )
                raise OutputValidationError(
                    f"Output contract validation failed for '{agent_id}': {'; '.join(validation_result.errors)}",
                    details={"validation_result": validation_result.model_dump()},
                )

            # Step 9: Validate state mutations against contract allowlist
            state_validation = StateController.validate_state_transition(
                agent_id, bounded_before, candidate_after, contract
            )
            if not state_validation.valid:
                raise StateValidationError(
                    f"State mutation validation failed for '{agent_id}': {'; '.join(state_validation.errors)}",
                    details={"errors": state_validation.errors},
                )

            # Step 11 & 12: Determine outcome and commit validated results atomically
            StateController.commit_validated_diff(state, candidate_after, state_validation)

            if agent_id in ("reviewer", "reviewer_pre") and state.status == "blocked":
                outcome = ExecutionOutcome.BLOCKED
            elif validation_result.status == ValidationStatus.VALID_WITH_WARNINGS:
                outcome = ExecutionOutcome.SUCCEEDED_WITH_WARNINGS
            else:
                outcome = ExecutionOutcome.SUCCEEDED

        except ExecutionCancelledError as exc:
            outcome = ExecutionOutcome.CANCELLED
            failure_category = FailureCategory.NON_RECOVERABLE_FAILURE
            error_msg = str(exc)
        except BudgetExceededError as exc:
            outcome = ExecutionOutcome.BUDGET_EXHAUSTED
            failure_category = exc.category
            error_msg = str(exc)
            recovery_meta = {"budget_name": exc.budget_name, "limit": exc.limit, "actual": exc.actual, "scope": exc.scope}
        except PolicyViolationError as exc:
            outcome = ExecutionOutcome.REJECTED
            failure_category = FailureCategory.POLICY_VIOLATION
            error_msg = str(exc)
        except StateValidationError as exc:
            outcome = ExecutionOutcome.REJECTED
            failure_category = FailureCategory.STATE_VALIDATION_FAILURE
            error_msg = str(exc)
        except InputValidationError as exc:
            outcome = ExecutionOutcome.REJECTED
            failure_category = FailureCategory.INPUT_VALIDATION_FAILURE
            error_msg = str(exc)
        except OutputValidationError as exc:
            outcome = ExecutionOutcome.REJECTED
            failure_category = FailureCategory.OUTPUT_VALIDATION_FAILURE
            error_msg = str(exc)
        except Exception as exc:
            outcome = ExecutionOutcome.FAILED
            failure_category = classify_failure(exc)
            error_msg = str(exc)

        completed_at = datetime.now(timezone.utc)
        duration = round(time.monotonic() - t0, 4)

        out_ds_refs, out_art_refs = collect_artifact_refs(state)
        output_artifacts_dump = [r.model_dump() for r in (*out_ds_refs, *out_art_refs)]

        tool_records = session.tool_records if session else []
        llm_records = session.llm_records if session else []
        from dataclasses import asdict
        llm_records_dump = [asdict(r) for r in llm_records]
        budget_snap = agent_budget.snapshot()
        usage = budget_snap.get("usage", {})

        mutation_summary = (
            {
                "changed_fields": state_validation.changed_fields,
                "output_keys_written": state_validation.output_keys_written,
                "diff_summary": state_validation.diff_summary,
            }
            if state_validation
            else {"changed_fields": [], "output_keys_written": [], "rejected": outcome == ExecutionOutcome.REJECTED}
        )

        # Step 14: Emit structured telemetry
        telemetry = ExecutionTelemetry(
            workflow_id=self.workflow_id,
            trace_id=self.trace_id,
            execution_id=execution_id,
            parent_execution_id=parent_execution_id,
            project_id=state.project_id,
            agent_id=agent_id,
            agent_version=contract.version,
            attempt=attempt,
            status=outcome,
            started_at=started_at,
            completed_at=completed_at,
            duration_seconds=duration,
            input_artifacts=input_artifacts_dump,
            output_artifacts=output_artifacts_dump,
            tool_records=tool_records,
            llm_records=llm_records_dump,
            llm_calls_count=usage.get("llm_calls", len(llm_records)),
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            total_tokens=usage.get("total_tokens", 0),
            estimated_cost_usd=usage.get("cost_usd", 0.0),
            retry_count=attempt,
            failure_category=failure_category,
            error_message=error_msg,
            validation_result=validation_result,
            budget_usage=budget_snap,
            state_mutation_summary=mutation_summary,
            recovery_outcome=recovery_meta,
        )

        TelemetryEmitter.emit(
            telemetry,
            db=self.db,
            correlation_id=self.correlation_id,
            user_id=state.user_id,
            emit_outbox=emit_outbox,
        )

        return HarnessExecutionResult(
            execution_id=execution_id,
            trace_id=self.trace_id,
            workflow_id=self.workflow_id,
            agent_id=agent_id,
            agent_version=contract.version,
            outcome=outcome,
            state=state,
            validation_result=validation_result,
            state_validation=state_validation,
            failure_category=failure_category,
            error=error_msg,
            telemetry=telemetry,
        )

    def execute_with_recovery(
        self,
        agent_id: str,
        agent_fn: Callable[[MLState], MLState],
        state: MLState,
        *,
        task: Any = None,
        extra_inputs: dict[str, Any] | None = None,
        emit_outbox: bool = True,
    ) -> HarnessExecutionResult:
        """
        Execute an agent with bounded retry and SelfHealer recovery (Step 13).
        Every retry still passes through full input, output, and state validation.
        """
        contract = self.contracts.get(agent_id)
        max_attempts = min(contract.retry_policy.max_retries, MAX_SELF_HEAL_RETRIES)
        heal_count = 0
        parent_exec_id: str | None = None

        while True:
            result = self.execute_agent(
                agent_id,
                agent_fn,
                state,
                extra_inputs=extra_inputs,
                parent_execution_id=parent_exec_id,
                attempt=heal_count,
                emit_outbox=emit_outbox,
            )
            parent_exec_id = result.execution_id

            if result.succeeded or result.outcome == ExecutionOutcome.CANCELLED:
                return result

            # Classify and consult RecoveryController
            state.log_error(agent_id, result.error or "Unknown execution failure")
            decision = self.recovery.decide_and_recover(
                error=result.error or "Unknown execution failure",
                agent_id=agent_id,
                state=state,
                budget=self.workflow_budget,
                contract=contract,
                heal_count=heal_count,
                task=task,
                db=self.db,
            )
            result.recovery_decision = decision
            TelemetryEmitter.record_recovery_decision(
                self.db,
                result.execution_id,
                {
                    "failure_detected": True,
                    "repair_attempted": decision.action in ("retry_with_healer", "retry_direct"),
                    "repair_accepted": decision.auto_fix_applied and decision.state_validated,
                    "repair_rejected": bool(decision.diagnosis and decision.diagnosis.get("auto_fixable") and not decision.state_validated),
                    "action": decision.action,
                    "category": decision.category.value,
                    "fix_id": (decision.diagnosis or {}).get("fix_id"),
                    "cause": (decision.diagnosis or {}).get("cause"),
                    "source": (decision.diagnosis or {}).get("source"),
                    "reason": decision.reason,
                    "escalated": decision.action == "escalate",
                },
            )

            if decision.action in ("retry_with_healer", "retry_direct") and heal_count < max_attempts:
                heal_count += 1
                self._emit_recovery_event(
                    execution_id=result.execution_id,
                    project_id=state.project_id,
                    user_id=state.user_id,
                    agent_id=agent_id,
                    decision=decision,
                    attempt=heal_count,
                    emit_outbox=emit_outbox,
                )
                continue

            # Exhausted or requires human escalation (preserve REJECTED for policy/validation rejections)
            if decision.action == "escalate" and result.outcome == ExecutionOutcome.FAILED:
                result.outcome = ExecutionOutcome.REQUIRES_ESCALATION
            return result

    def _emit_start_event(
        self,
        *,
        execution_id: str,
        project_id: str,
        user_id: str | None,
        agent_id: str,
        agent_version: str,
        attempt: int,
        emit_outbox: bool,
    ) -> None:
        if not self.db or not emit_outbox:
            return
        try:
            emit_event(
                self.db,
                DomainEvent.create(
                    event_type=EventType.HARNESS_EXECUTION_STARTED,
                    entity_id=execution_id,
                    project_id=project_id,
                    workflow_id=self.workflow_id,
                    user_id=user_id,
                    correlation_id=self.correlation_id,
                    payload={
                        "execution_id": execution_id,
                        "workflow_id": self.workflow_id,
                        "trace_id": self.trace_id,
                        "agent_id": agent_id,
                        "agent_version": agent_version,
                        "attempt": attempt,
                    },
                ),
            )
            self.db.commit()
        except Exception as exc:
            logger.debug(f"Could not emit harness start event: {exc}")
            try:
                self.db.rollback()
            except Exception:
                pass

    def _emit_recovery_event(
        self,
        *,
        execution_id: str,
        project_id: str,
        user_id: str | None,
        agent_id: str,
        decision: RecoveryDecision,
        attempt: int,
        emit_outbox: bool,
    ) -> None:
        if not self.db or not emit_outbox:
            return
        try:
            emit_event(
                self.db,
                DomainEvent.create(
                    event_type=EventType.HARNESS_RECOVERY_ATTEMPTED,
                    entity_id=execution_id,
                    project_id=project_id,
                    workflow_id=self.workflow_id,
                    user_id=user_id,
                    correlation_id=self.correlation_id,
                    payload={
                        "execution_id": execution_id,
                        "workflow_id": self.workflow_id,
                        "agent_id": agent_id,
                        "attempt": attempt,
                        "action": decision.action,
                        "category": decision.category.value,
                        "fix_id": (decision.diagnosis or {}).get("fix_id"),
                        "reason": decision.reason,
                    },
                ),
            )
            self.db.commit()
        except Exception as exc:
            logger.debug(f"Could not emit recovery event: {exc}")
            try:
                self.db.rollback()
            except Exception:
                pass
