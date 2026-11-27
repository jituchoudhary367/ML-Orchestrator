"""
Unified Failure Classification & SelfHealer Recovery Integration.

Wraps the existing SelfHealer without replacing it, enforcing:
- Deterministic classification across all failure categories
- Bounded retries integrated with BudgetController & MAX_SELF_HEAL_RETRIES
- State validation on SelfHealer repairs via StateController
- No unsafe retries on policy violations, state validation errors, or unrecoverable errors
"""
from __future__ import annotations

import logging
import subprocess
from typing import Any

from pydantic import BaseModel

from app.harness.budgets import BudgetController
from app.harness.context import StateController
from app.harness.contracts import AgentContract, ContractRegistry, default_contract_registry
from app.harness.types import (
    BudgetExceededError,
    ExecutionCancelledError,
    FailureCategory,
    HarnessError,
    InputValidationError,
    OutputValidationError,
    PolicyViolationError,
    StateValidationError,
    ToolExecutionError,
    ToolTimeoutError,
    ToolValidationError,
)
from app.orchestrator.self_healer import MAX_SELF_HEAL_RETRIES, SelfHealer
from app.orchestrator.state import MLState

logger = logging.getLogger("ml_orchestrator.harness.recovery")


class RecoveryDecision(BaseModel):
    """Structured recovery outcome after a failed agent execution."""

    action: str  # retry_with_healer | retry_direct | escalate | fail
    category: FailureCategory
    diagnosis: dict[str, Any] | None = None
    reason: str
    auto_fix_applied: bool = False
    state_validated: bool = True


def classify_failure(exc_or_err: Exception | str) -> FailureCategory:
    """Classify an exception or error string into the unified FailureCategory taxonomy."""
    if isinstance(exc_or_err, PolicyViolationError):
        return FailureCategory.POLICY_VIOLATION
    if isinstance(exc_or_err, StateValidationError):
        return FailureCategory.STATE_VALIDATION_FAILURE
    if isinstance(exc_or_err, InputValidationError):
        return FailureCategory.INPUT_VALIDATION_FAILURE
    if isinstance(exc_or_err, OutputValidationError):
        return FailureCategory.OUTPUT_VALIDATION_FAILURE
    if isinstance(exc_or_err, BudgetExceededError):
        return exc_or_err.category
    if isinstance(exc_or_err, ExecutionCancelledError):
        return FailureCategory.NON_RECOVERABLE_FAILURE
    if isinstance(exc_or_err, (ToolTimeoutError, TimeoutError, subprocess.TimeoutExpired)):
        return FailureCategory.TIMEOUT
    if isinstance(exc_or_err, (ToolValidationError, ToolExecutionError)):
        return FailureCategory.TOOL_FAILURE
    if isinstance(exc_or_err, MemoryError):
        return FailureCategory.RESOURCE_EXHAUSTION
    if isinstance(exc_or_err, HarnessError):
        return exc_or_err.category

    msg = str(exc_or_err).lower()
    if any(k in msg for k in ("policy violation", "unauthorized", "permission denied by gateway", "forbidden")):
        return FailureCategory.POLICY_VIOLATION
    if any(k in msg for k in ("timeout", "timed out")):
        return FailureCategory.TIMEOUT
    if any(k in msg for k in ("out of memory", "memory error", "memoryerror", "resource exhausted", "budget")):
        return FailureCategory.RESOURCE_EXHAUSTION
    if any(k in msg for k in ("target leak", "data leakage", "corrupt dataset", "invalid target", "label error")):
        return FailureCategory.NON_RECOVERABLE_FAILURE
    if any(k in msg for k in ("openai", "groq", "openrouter", "llm", "json parse")):
        return FailureCategory.LLM_FAILURE
    if any(k in msg for k in ("redis", "psycopg", "sqlalchemy", "connection refused", "database")):
        return FailureCategory.INFRASTRUCTURE_FAILURE
    return FailureCategory.TOOL_FAILURE


class RecoveryController:
    """Coordinates failure classification, SelfHealer diagnosis, and bounded repair."""

    def __init__(
        self,
        healer: SelfHealer | None = None,
        contracts: ContractRegistry | None = None,
    ):
        self.healer = healer or SelfHealer()
        self.contracts = contracts or default_contract_registry

    def decide_and_recover(
        self,
        *,
        error: Exception | str,
        agent_id: str,
        state: MLState,
        budget: BudgetController,
        contract: AgentContract,
        heal_count: int,
        task: Any = None,
        db: Any = None,
    ) -> RecoveryDecision:
        """
        Classify failure, check retry/escalation policy and budgets, invoke SelfHealer
        when allowed, and validate any repair mutations before committing to state.
        """
        category = classify_failure(error)
        err_str = str(error)

        # 1. Policy violations, state validation failures, and non-recoverable failures never auto-retry
        if category in contract.retry_policy.escalate_on or category in (
            FailureCategory.POLICY_VIOLATION,
            FailureCategory.STATE_VALIDATION_FAILURE,
            FailureCategory.NON_RECOVERABLE_FAILURE,
        ):
            return RecoveryDecision(
                action="escalate" if contract.escalation_behavior == "pause_for_review" else "fail",
                category=category,
                reason=f"Failure category '{category.value}' is non-retryable and requires escalation/termination.",
            )

        # 2. Enforce retry ceiling (minimum of contract limit, global SelfHealer limit, and budget)
        max_allowed_retries = min(contract.retry_policy.max_retries, MAX_SELF_HEAL_RETRIES)
        if heal_count >= max_allowed_retries:
            return RecoveryDecision(
                action="fail",
                category=category,
                reason=f"Retry limit reached ({heal_count}/{max_allowed_retries}) for '{agent_id}'.",
            )

        try:
            budget.consume_retry()
        except BudgetExceededError as be:
            return RecoveryDecision(
                action="fail",
                category=be.category,
                reason=str(be),
            )

        # 3. If SelfHealer is disabled for this agent, perform bounded direct retry only if retryable
        if not contract.retry_policy.allow_self_heal:
            if category in contract.retry_policy.retryable_failures:
                return RecoveryDecision(
                    action="retry_direct",
                    category=category,
                    reason=f"Direct bounded retry permitted for '{category.value}'.",
                )
            return RecoveryDecision(
                action="escalate",
                category=category,
                reason=f"SelfHealer disabled for '{agent_id}' and failure '{category.value}' is not directly retryable.",
            )

        # 4. Invoke existing SelfHealer.diagnose()
        diagnosis = self.healer.diagnose(err_str, agent_id, state)

        # Validate SelfHealer output against self_healer contract
        healer_contract = self.contracts.get("self_healer")
        from app.harness.validation import OutputValidator

        healer_validation = OutputValidator.validate(
            agent_id="self_healer",
            contract=healer_contract,
            state_after=state,
            tool_records=[],
            llm_records=[],
            raw_output=diagnosis,
        )
        if not healer_validation.is_acceptable:
            return RecoveryDecision(
                action="escalate",
                category=FailureCategory.OUTPUT_VALIDATION_FAILURE,
                diagnosis=diagnosis,
                reason="SelfHealer diagnosis failed contract validation: " + "; ".join(healer_validation.errors),
                state_validated=False,
            )

        if not self.healer.can_auto_fix(diagnosis):
            if task and db:
                self.healer.log_attempt(diagnosis, "paused_for_review", agent_id, task, db)
            return RecoveryDecision(
                action="escalate",
                category=category,
                diagnosis=diagnosis,
                reason=diagnosis.get("description", "Requires manual review."),
            )

        # 5. Apply fix on a bounded copy and validate state mutations through StateController
        bounded_before = StateController.build_bounded_state(state, healer_contract)
        bounded_after = StateController.build_bounded_state(state, healer_contract)
        bounded_after = self.healer.apply_fix(diagnosis, bounded_after)

        state_validation = StateController.validate_state_transition(
            "self_healer", bounded_before, bounded_after, healer_contract
        )
        if not state_validation.valid:
            logger.error(f"[RecoveryController] Rejected unsafe SelfHealer state mutation: {state_validation.errors}")
            return RecoveryDecision(
                action="escalate",
                category=FailureCategory.STATE_VALIDATION_FAILURE,
                diagnosis=diagnosis,
                reason="SelfHealer attempted unauthorized state mutation: " + "; ".join(state_validation.errors),
                state_validated=False,
            )

        StateController.commit_validated_diff(state, bounded_after, state_validation)
        if task and db:
            self.healer.log_attempt(diagnosis, "retrying", agent_id, task, db)

        return RecoveryDecision(
            action="retry_with_healer",
            category=category,
            diagnosis=diagnosis,
            reason=f"Applied safe fix '{diagnosis.get('fix_id')}' and validated state diff.",
            auto_fix_applied=True,
            state_validated=True,
        )
