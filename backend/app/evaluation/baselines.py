"""Evaluation Baseline Management and Regression Detection for ML Orchestrator AI.

Features:
- Baseline creation and versioning.
- Metric-level and suite-level regression comparisons.
- Configurable tolerance thresholds.
- Categorization into NO_REGRESSION, IMPROVED, REGRESSED, and CRITICAL_REGRESSION.
"""

import logging
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.evaluation.schemas import (
    BaselineCreate,
    BaselineResponse,
    EvaluationRunResponse,
    MetricComparison,
    RegressionReport,
)
from app.evaluation.types import RegressionStatus

logger = logging.getLogger(__name__)

DEFAULT_METRIC_TOLERANCES: Dict[str, float] = {
    "overall_score": 0.02,
    "pass_rate": 0.0,
    "contract_pass_rate": 0.0,  # Zero tolerance for contract breakage
    "grounding_verification_rate": 0.02,
    "accuracy": 0.02,
    "f1": 0.02,
    "avg_latency_ms": 500.0,  # +500ms latency allowed before flag
}


class BaselineManager:
    """Manages versioned benchmark baselines for regression tracking."""

    def __init__(self):
        self._baselines: Dict[str, BaselineResponse] = {}

    def create_baseline(
        self,
        request: BaselineCreate,
        run_data: EvaluationRunResponse,
    ) -> BaselineResponse:
        """Create a new versioned baseline from an existing completed evaluation run."""
        baseline_id = f"baseline_{uuid.uuid4().hex[:12]}"
        
        # Merge tolerances
        tolerances = dict(DEFAULT_METRIC_TOLERANCES)
        tolerances.update(request.tolerance_thresholds)

        baseline = BaselineResponse(
            id=baseline_id,
            name=request.name,
            version=request.version,
            description=request.description,
            run_id=run_data.id,
            dataset_id=run_data.dataset_id,
            is_active=True,
            baseline_metrics=run_data.aggregated_metrics,
            tolerance_thresholds=tolerances,
            created_at=datetime.utcnow(),
            created_by="system",
        )
        self._baselines[baseline_id] = baseline
        logger.info("Created baseline '%s' (v%s) with ID: %s", baseline.name, baseline.version, baseline_id)
        return baseline

    def get_baseline(self, baseline_id: str) -> Optional[BaselineResponse]:
        """Retrieve baseline by ID."""
        return self._baselines.get(baseline_id)

    def list_baselines(self) -> List[BaselineResponse]:
        """List all baselines."""
        return list(self._baselines.values())


class RegressionDetector:
    """Compares current evaluation runs against a pinned baseline."""

    @classmethod
    def compare(
        cls,
        current_run: EvaluationRunResponse,
        baseline: BaselineResponse,
        custom_tolerances: Optional[Dict[str, float]] = None,
    ) -> RegressionReport:
        """Compare current run aggregated metrics against baseline metrics."""
        tolerances = dict(baseline.tolerance_thresholds)
        if custom_tolerances:
            tolerances.update(custom_tolerances)

        comparisons: List[MetricComparison] = []
        regressed_count = 0
        critical_regression = False

        base_metrics = baseline.baseline_metrics
        curr_metrics = current_run.aggregated_metrics

        for metric_name, base_val in base_metrics.items():
            if not isinstance(base_val, (int, float)):
                continue

            curr_val = curr_metrics.get(metric_name)
            if curr_val is None or not isinstance(curr_val, (int, float)):
                continue

            delta = curr_val - base_val
            delta_pct = (delta / base_val * 100.0) if base_val != 0 else 0.0
            allowed_tol = tolerances.get(metric_name, 0.02)

            # For latencies or error rates: higher is worse
            is_lower_better = "latency" in metric_name.lower() or "error" in metric_name.lower()

            if is_lower_better:
                # Latency regressed if current > baseline + tolerance
                if curr_val > (base_val + allowed_tol):
                    status = RegressionStatus.REGRESSED
                    regressed_count += 1
                elif curr_val < (base_val - allowed_tol):
                    status = RegressionStatus.IMPROVED
                else:
                    status = RegressionStatus.NO_REGRESSION
            else:
                # Standard metrics (accuracy, score, pass_rate): higher is better
                if curr_val < (base_val - allowed_tol):
                    # Metric dropped beyond allowable tolerance
                    if metric_name in ["contract_pass_rate", "pass_rate"]:
                        status = RegressionStatus.CRITICAL_REGRESSION
                        critical_regression = True
                    else:
                        status = RegressionStatus.REGRESSED
                    regressed_count += 1
                elif curr_val > (base_val + allowed_tol):
                    status = RegressionStatus.IMPROVED
                else:
                    status = RegressionStatus.NO_REGRESSION

            comparisons.append(
                MetricComparison(
                    metric_name=metric_name,
                    baseline_value=float(base_val),
                    current_value=float(curr_val),
                    delta=round(delta, 4),
                    delta_pct=round(delta_pct, 2),
                    status=status,
                    allowed_tolerance=float(allowed_tol),
                )
            )

        if critical_regression:
            overall_status = RegressionStatus.CRITICAL_REGRESSION
            summary = f"CRITICAL REGRESSION: Safety, contract or pass rate broken vs baseline '{baseline.name}'"
        elif regressed_count > 0:
            overall_status = RegressionStatus.REGRESSED
            summary = f"REGRESSION: {regressed_count} metric(s) regressed beyond tolerance vs baseline '{baseline.name}'"
        else:
            overall_status = RegressionStatus.NO_REGRESSION
            summary = f"NO REGRESSION: Current run meets or exceeds baseline '{baseline.name}'"

        return RegressionReport(
            run_id=current_run.id,
            baseline_id=baseline.id,
            overall_status=overall_status,
            regressed_metrics_count=regressed_count,
            metric_comparisons=comparisons,
            summary=summary,
        )
