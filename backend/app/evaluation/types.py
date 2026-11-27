"""Enums and Type Definitions for Phase 3 Evaluation Engine."""

from enum import Enum


class CaseCategory(str, Enum):
    """Categories of evaluation cases."""
    GOLDEN = "golden"
    REGRESSION = "regression"
    ADVERSARIAL = "adversarial"
    EDGE = "edge"
    FAILURE_RECOVERY = "failure_recovery"
    PERFORMANCE = "performance"
    GROUNDING = "grounding"
    SYNTHETIC = "synthetic"


class EvaluatorType(str, Enum):
    """Classification of evaluator logic."""
    DETERMINISTIC = "deterministic"
    GROUND_TRUTH = "ground_truth"
    STATISTICAL = "statistical"
    RUBRIC = "rubric"


class RunStatus(str, Enum):
    """Lifecycle status of an evaluation run."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class CaseResultStatus(str, Enum):
    """Status of an individual case execution."""
    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"
    SKIPPED = "skipped"


class DifficultyLevel(str, Enum):
    """Difficulty classification of evaluation scenario."""
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"
    EXTREME = "extreme"


class GateDecision(str, Enum):
    """Evaluation quality gate outcome decision."""
    PASS = "PASS"
    FAIL = "FAIL"
    WARN = "WARN"
    INCONCLUSIVE = "INCONCLUSIVE"


class RegressionStatus(str, Enum):
    """Outcome of regression comparison vs baseline."""
    NO_REGRESSION = "no_regression"
    IMPROVED = "improved"
    REGRESSED = "regressed"
    CRITICAL_REGRESSION = "critical_regression"
