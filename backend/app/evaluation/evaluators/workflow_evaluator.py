"""Workflow and Multi-Agent Orchestration Evaluator.

Evaluates:
- End-to-end workflow completion and stage sequencing.
- Inter-agent state consistency and transition correctness.
- Reviewer quality gate decisions (pre-review and post-review approvals).
- Artifact generation and storage consistency.
"""

from typing import Any, Dict, List, Optional
from app.evaluation.evaluators.base import BaseEvaluator, EvaluatorRegistry
from app.evaluation.schemas import EvaluatorScoreResult
from app.evaluation.types import EvaluatorType


@EvaluatorRegistry.register
class WorkflowEvaluator(BaseEvaluator):
    """Evaluates end-to-end multi-agent orchestration, state transitions, and gate decisions."""

    name = "workflow_evaluator"
    evaluator_type = EvaluatorType.DETERMINISTIC
    description = "Evaluates pipeline stage completion, transitions, reviewer gates, and state integrity"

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

        # 1. Check final workflow status
        expected_status = expected_constraints.get("expected_workflow_status")
        actual_status = actual_output.get("status") or actual_output.get("workflow_status")
        metrics_computed["actual_status"] = actual_status
        if expected_status and actual_status != expected_status:
            violations.append(f"Expected workflow status '{expected_status}', got '{actual_status}'")

        # 2. Check required completed stages / agents
        required_stages = expected_constraints.get("required_stages", [])
        completed_stages = actual_output.get("completed_stages") or actual_output.get("stages_completed") or []
        metrics_computed["completed_stages"] = completed_stages
        
        for stage in required_stages:
            if stage not in completed_stages:
                violations.append(f"Required workflow stage '{stage}' was not completed")

        # 3. Check Reviewer Quality Gate decisions
        expected_reviewer_pre = expected_constraints.get("expected_reviewer_pre_approved")
        if expected_reviewer_pre is not None:
            actual_pre = actual_output.get("reviewer_pre_approved")
            if actual_pre != expected_reviewer_pre:
                violations.append(
                    f"Reviewer pre-split approval mismatch: expected {expected_reviewer_pre}, got {actual_pre}"
                )

        expected_reviewer_final = expected_constraints.get("expected_reviewer_final_approved")
        if expected_reviewer_final is not None:
            actual_final = actual_output.get("reviewer_final_approved")
            if actual_final != expected_reviewer_final:
                violations.append(
                    f"Reviewer final approval mismatch: expected {expected_reviewer_final}, got {actual_final}"
                )

        # 4. Check expected artifacts
        required_artifacts = expected_constraints.get("required_artifacts", [])
        produced_artifacts = actual_output.get("artifacts") or actual_output.get("artifact_paths") or {}
        metrics_computed["artifacts_count"] = len(produced_artifacts)
        for art_key in required_artifacts:
            if art_key not in produced_artifacts or not produced_artifacts[art_key]:
                violations.append(f"Missing required workflow artifact: '{art_key}'")

        passed = len(violations) == 0
        score = 1.0 if passed else max(0.0, 1.0 - 0.25 * len(violations))

        return EvaluatorScoreResult(
            evaluator_name=self.name,
            evaluator_type=self.evaluator_type,
            passed=passed,
            score=round(score, 4),
            weight=1.5,
            metrics=metrics_computed,
            details={"violations": violations},
            failure_message="; ".join(violations) if violations else None,
        )
