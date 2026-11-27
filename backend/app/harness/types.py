"""Core types, taxonomies, and exceptions for the Agent Harness Foundation."""
from __future__ import annotations

from enum import Enum


class ExecutionOutcome(str, Enum):
    SUCCEEDED = "succeeded"
    SUCCEEDED_WITH_WARNINGS = "succeeded_with_warnings"
    FAILED = "failed"
    REJECTED = "rejected"
    BLOCKED = "blocked"
    CANCELLED = "cancelled"
    BUDGET_EXHAUSTED = "budget_exhausted"
    REQUIRES_ESCALATION = "requires_escalation"


class ValidationStatus(str, Enum):
    VALID = "valid"
    VALID_WITH_WARNINGS = "valid_with_warnings"
    INVALID = "invalid"
    UNVERIFIED = "unverified"


class FailureCategory(str, Enum):
    INPUT_VALIDATION_FAILURE = "input_validation_failure"
    OUTPUT_VALIDATION_FAILURE = "output_validation_failure"
    LLM_FAILURE = "llm_failure"
    TOOL_FAILURE = "tool_failure"
    TIMEOUT = "timeout"
    RESOURCE_EXHAUSTION = "resource_exhaustion"
    STATE_VALIDATION_FAILURE = "state_validation_failure"
    POLICY_VIOLATION = "policy_violation"
    INFRASTRUCTURE_FAILURE = "infrastructure_failure"
    NON_RECOVERABLE_FAILURE = "non_recoverable_failure"


# Canonical identifiers for all 11 specialized agents
ALL_AGENT_IDS: tuple[str, ...] = (
    "planner",
    "analyst",
    "cleaner",
    "feature_engineer",
    "model_selector",
    "trainer",
    "evaluator",
    "reviewer",
    "deployer",
    "monitor",
    "self_healer",
)


class HarnessError(Exception):
    """Base exception for harness-enforced failures."""

    category: FailureCategory = FailureCategory.NON_RECOVERABLE_FAILURE

    def __init__(self, message: str, category: FailureCategory | None = None, details: dict | None = None):
        super().__init__(message)
        if category is not None:
            self.category = category
        self.details = details or {}


class InputValidationError(HarnessError):
    category = FailureCategory.INPUT_VALIDATION_FAILURE


class OutputValidationError(HarnessError):
    category = FailureCategory.OUTPUT_VALIDATION_FAILURE


class StateValidationError(HarnessError):
    category = FailureCategory.STATE_VALIDATION_FAILURE


class PolicyViolationError(HarnessError):
    category = FailureCategory.POLICY_VIOLATION


class ToolPermissionError(PolicyViolationError):
    pass


class ToolValidationError(HarnessError):
    category = FailureCategory.TOOL_FAILURE


class ToolTimeoutError(HarnessError):
    category = FailureCategory.TIMEOUT


class ToolExecutionError(HarnessError):
    category = FailureCategory.TOOL_FAILURE


class BudgetExceededError(HarnessError):
    category = FailureCategory.RESOURCE_EXHAUSTION

    def __init__(self, budget_name: str, limit: float | int, actual: float | int, scope: str = "agent"):
        category = (
            FailureCategory.TIMEOUT
            if budget_name == "max_duration_seconds"
            else FailureCategory.RESOURCE_EXHAUSTION
        )
        super().__init__(
            f"{scope.capitalize()} budget '{budget_name}' exceeded: actual={actual} > limit={limit}",
            category=category,
            details={"budget_name": budget_name, "limit": limit, "actual": actual, "scope": scope},
        )
        self.budget_name = budget_name
        self.limit = limit
        self.actual = actual
        self.scope = scope


class ExecutionCancelledError(HarnessError):
    category = FailureCategory.NON_RECOVERABLE_FAILURE
