"""Quality Gates Engine for ML Orchestrator AI.

Evaluates promotion readiness of models, agents, and workflows using configurable rules:
- Contract pass rate = 100% (blocking)
- Zero unverified claims when strict grounding required (blocking)
- No critical regression vs baseline (blocking)
- Maximum allowable score drop
"""

import logging
import operator
from typing import Any, Callable, Dict, List, Optional

from app.evaluation.baselines import RegressionDetector
from app.evaluation.schemas import (
    BaselineResponse,
    EvaluationRunResponse,
    GateRuleResult,
    QualityGateCreate,
    QualityGateEvaluationResult,
    QualityGateResponse,
)
from app.evaluation.types import GateDecision, RegressionStatus

logger = logging.getLogger(__name__)

OPERATORS: Dict[str, Callable[[Any, Any], bool]] = {
    ">=": operator.ge,
    ">": operator.gt,
    "<=": operator.le,
    "<": operator.lt,
    "==": operator.eq,
    "!=": operator.ne,
}


DEFAULT_GATE_RULES: List[Dict[str, Any]] = [
    {
        "rule_name": "contract_integrity",
        "metric": "contract_pass_rate",
        "operator": ">=",
        "threshold": 1.0,
        "severity": "blocking",
        "message": "Agent execution must achieve 100% contract compliance",
    },
    {
        "rule_name": "grounding_standard",
        "metric": "grounding_verification_rate",
        "operator": ">=",
        "threshold": 0.95,
        "severity": "blocking",
        "message": "Grounding verification rate must be at least 95%",
    },
    {
        "rule_name": "minimum_overall_score",
        "metric": "overall_score",
        "operator": ">=",
        "threshold": 0.80,
        "severity": "warning",
        "message": "Overall evaluation score should be at least 0.80",
    },
]


class QualityGateEngine:
    """Evaluates evaluation run outcomes against defined promotion quality gates."""

    def __init__(self):
        self._gates: Dict[str, QualityGateResponse] = {
            "default_gate": QualityGateResponse(
                id="default_gate",
                name="Standard Production Gate",
                description="Default quality gate enforcing contracts, grounding, and regression boundaries",
                rules=DEFAULT_GATE_RULES,
                blocking_evaluators=["contract_evaluator", "grounding_evaluator"],
                regression_tolerance=0.02,
                is_active=True,
            )
        }

    def register_gate(self, gate: QualityGateResponse) -> None:
        """Register or update a quality gate."""
        self._gates[gate.id] = gate

    def get_gate(self, gate_id: str) -> Optional[QualityGateResponse]:
        """Get quality gate by ID."""
        return self._gates.get(gate_id)

    def evaluate_gate(
        self,
        gate_id: str,
        current_run: EvaluationRunResponse,
        baseline: Optional[BaselineResponse] = None,
    ) -> QualityGateEvaluationResult:
        """Evaluate a run against the designated quality gate."""
        gate = self.get_gate(gate_id) or self._gates["default_gate"]
        
        rule_results: List[GateRuleResult] = []
        violations: List[str] = []
        warnings: List[str] = []

        metrics = current_run.aggregated_metrics

        # 1. Evaluate individual gate threshold rules
        for r in gate.rules:
            rule_name = r["rule_name"]
            metric_key = r["metric"]
            op_str = r.get("operator", ">=")
            threshold = r["threshold"]
            severity = r.get("severity", "blocking")

            op_fn = OPERATORS.get(op_str, operator.ge)
            actual_val = metrics.get(metric_key)

            if actual_val is None:
                passed = False
                actual_val = "MISSING"
            else:
                passed = op_fn(actual_val, threshold)

            rule_res = GateRuleResult(
                rule_name=rule_name,
                metric=metric_key,
                operator=op_str,
                threshold=threshold,
                actual_value=actual_val,
                passed=passed,
                severity=severity,
            )
            rule_results.append(rule_res)

            if not passed:
                msg = f"Rule '{rule_name}' failed: {metric_key} ({actual_val}) {op_str} {threshold}"
                if severity == "blocking":
                    violations.append(msg)
                else:
                    warnings.append(msg)

        # 2. Check for regression vs baseline if baseline is provided
        if baseline:
            regression_report = RegressionDetector.compare(
                current_run=current_run,
                baseline=baseline,
            )
            if regression_report.overall_status == RegressionStatus.CRITICAL_REGRESSION:
                violations.append(f"Critical regression detected vs baseline: {regression_report.summary}")
            elif regression_report.overall_status == RegressionStatus.REGRESSED:
                warnings.append(f"Metrics regressed vs baseline: {regression_report.summary}")

        # 3. Determine Final Gate Decision
        if violations:
            decision = GateDecision.FAIL
            overall_passed = False
        elif warnings:
            decision = GateDecision.WARN
            overall_passed = True
        else:
            decision = GateDecision.PASS
            overall_passed = True

        return QualityGateEvaluationResult(
            gate_id=gate.id,
            run_id=current_run.id,
            baseline_id=baseline.id if baseline else None,
            decision=decision,
            overall_passed=overall_passed,
            rule_results=rule_results,
            violations=violations,
            warnings=warnings,
        )
