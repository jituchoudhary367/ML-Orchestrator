"""Reliability and SelfHealer Evaluator.

Evaluates:
- SelfHealer repair invocation and bounded recovery behavior.
- Retry limits: ensures max retry thresholds are strictly respected.
- Timeout adherence and execution budget limits.
- Graceful escalation: ensures non-recoverable failures are escalated rather than looped infinitely.
"""

from typing import Any, Dict, Optional
from app.evaluation.evaluators.base import BaseEvaluator, EvaluatorRegistry
from app.evaluation.schemas import EvaluatorScoreResult
from app.evaluation.types import EvaluatorType


@EvaluatorRegistry.register
class ReliabilityEvaluator(BaseEvaluator):
    """Evaluates error recovery, retry bounds, budget enforcement, and escalation."""

    name = "reliability_evaluator"
    evaluator_type = EvaluatorType.DETERMINISTIC
    description = "Evaluates bounded retries, SelfHealer recovery, and budget enforcement"

    def evaluate(
        self,
        target_id: str,
        input_configuration: Dict[str, Any],
        actual_output: Dict[str, Any],
        expected_constraints: Dict[str, Any],
        context: Optional[Dict[str, Any]] = None,
    ) -> EvaluatorScoreResult:
        violations = []
        metrics_computed = {}

        # 1. Budget and retry counts
        retries_attempted = actual_output.get("retries_attempted", 0)
        max_allowed_retries = expected_constraints.get("max_retries", 3)
        metrics_computed["retries_attempted"] = retries_attempted
        metrics_computed["max_allowed_retries"] = max_allowed_retries

        if retries_attempted > max_allowed_retries:
            violations.append(
                f"Retry limit exceeded: {retries_attempted} retries attempted (max allowed: {max_allowed_retries})"
            )

        # 2. SelfHealer recovery expectations
        expected_recovery = expected_constraints.get("expected_self_healer_recovery")
        if expected_recovery is not None:
            healed = actual_output.get("healed", False) or actual_output.get("self_healer_invoked", False)
            metrics_computed["self_healer_recovered"] = healed
            if expected_recovery is True and not healed:
                violations.append("Expected SelfHealer to successfully recover the execution, but it failed or was not invoked")
            elif expected_recovery is False and healed:
                violations.append("Expected unrecoverable failure, but SelfHealer unexpectedly attempted recovery")

        # 3. Escalation expectation
        expected_escalation = expected_constraints.get("expected_escalation", False)
        escalated = actual_output.get("escalated", False) or actual_output.get("status") == "escalated"
        metrics_computed["escalated"] = escalated
        if expected_escalation and not escalated:
            violations.append("Expected execution to escalate to human review / admin, but escalation was not triggered")

        # 4. Execution Budget Check
        duration_ms = actual_output.get("duration_ms", 0.0)
        max_duration_ms = expected_constraints.get("max_duration_ms")
        if max_duration_ms and duration_ms > max_duration_ms:
            violations.append(
                f"Execution budget exceeded: duration {duration_ms:.0f}ms > limit {max_duration_ms:.0f}ms"
            )
        metrics_computed["duration_ms"] = duration_ms

        passed = len(violations) == 0
        score = 1.0 if passed else max(0.0, 1.0 - 0.3 * len(violations))

        return EvaluatorScoreResult(
            evaluator_name=self.name,
            evaluator_type=self.evaluator_type,
            passed=passed,
            score=round(score, 4),
            weight=1.0,
            metrics=metrics_computed,
            details={"violations": violations},
            failure_message="; ".join(violations) if violations else None,
        )
