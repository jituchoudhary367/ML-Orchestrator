"""FastAPI router for Phase 3 Evaluation Engine."""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.evaluation.baselines import BaselineManager, RegressionDetector
from app.evaluation.engine import EvaluationEngine
from app.evaluation.evaluators.base import EvaluatorRegistry
from app.evaluation.quality_gates import QualityGateEngine
from app.evaluation.schemas import (
    BaselineCreate,
    BaselineResponse,
    CaseEvaluationSummary,
    EvaluationCaseCreate,
    EvaluationCaseResponse,
    EvaluationRunCreate,
    EvaluationRunResponse,
    QualityGateCreate,
    QualityGateEvaluationResult,
    QualityGateResponse,
    RegressionReport,
)
from app.evaluation.types import CaseCategory

router = APIRouter(prefix="/evaluation", tags=["Evaluation Engine"])

# Global singleton instances for API service
_evaluation_engine = EvaluationEngine()
_baseline_manager = BaselineManager()
_quality_gate_engine = QualityGateEngine()


# ── Evaluators Catalog ─────────────────────────────────────────────────────────

@router.get("/evaluators", response_model=List[Dict[str, Any]])
def list_evaluators() -> List[Dict[str, Any]]:
    """List all registered evaluators and their descriptions."""
    return EvaluatorRegistry.list_evaluators()


# ── Evaluation Cases ───────────────────────────────────────────────────────────

@router.get("/cases", response_model=List[Dict[str, Any]])
def list_cases(
    category: Optional[CaseCategory] = Query(None, description="Filter by case category"),
    target_id: Optional[str] = Query(None, description="Filter by target agent or workflow"),
) -> List[Dict[str, Any]]:
    """List available evaluation cases."""
    return _evaluation_engine.list_cases(category=category, target_id=target_id)


@router.get("/cases/{case_id}", response_model=Dict[str, Any])
def get_case(case_id: str) -> Dict[str, Any]:
    """Get a specific evaluation case by ID."""
    case = _evaluation_engine.get_case(case_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Evaluation case '{case_id}' not found")
    return case


@router.post("/cases", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
def register_case(case_in: EvaluationCaseCreate) -> Dict[str, Any]:
    """Register a new evaluation case in the catalog."""
    case_dict = case_in.dict()
    _evaluation_engine.register_case(case_dict)
    return case_dict


# ── Evaluation Runs ────────────────────────────────────────────────────────────

@router.post("/runs", response_model=EvaluationRunResponse, status_code=status.HTTP_201_CREATED)
def execute_evaluation_run(request: EvaluationRunCreate) -> EvaluationRunResponse:
    """Execute an evaluation run across specified cases, categories, or agents."""
    return _evaluation_engine.run_suite(request=request)


@router.post("/cases/{case_id}/run", response_model=CaseEvaluationSummary)
def execute_single_case(case_id: str) -> CaseEvaluationSummary:
    """Execute an individual evaluation case and return detailed scoring."""
    case = _evaluation_engine.get_case(case_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Case '{case_id}' not found")
    return _evaluation_engine.run_case(case_dict=case)


# ── Baselines & Regressions ───────────────────────────────────────────────────

@router.post("/baselines", response_model=BaselineResponse, status_code=status.HTTP_201_CREATED)
def create_baseline(
    request: BaselineCreate,
    current_run: EvaluationRunResponse,
) -> BaselineResponse:
    """Create a new versioned reference baseline from an evaluation run."""
    return _baseline_manager.create_baseline(request=request, run_data=current_run)


@router.get("/baselines", response_model=List[BaselineResponse])
def list_baselines() -> List[BaselineResponse]:
    """List all registered baselines."""
    return _baseline_manager.list_baselines()


@router.get("/baselines/{baseline_id}", response_model=BaselineResponse)
def get_baseline(baseline_id: str) -> BaselineResponse:
    """Get a baseline by ID."""
    bl = _baseline_manager.get_baseline(baseline_id)
    if not bl:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Baseline '{baseline_id}' not found")
    return bl


@router.post("/baselines/{baseline_id}/compare", response_model=RegressionReport)
def compare_run_to_baseline(
    baseline_id: str,
    current_run: EvaluationRunResponse,
) -> RegressionReport:
    """Compare a current evaluation run against a pinned baseline to detect regressions."""
    baseline = _baseline_manager.get_baseline(baseline_id)
    if not baseline:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Baseline '{baseline_id}' not found")
    return RegressionDetector.compare(current_run=current_run, baseline=baseline)


# ── Quality Gates ─────────────────────────────────────────────────────────────

@router.get("/gates", response_model=List[QualityGateResponse])
def list_quality_gates() -> List[QualityGateResponse]:
    """List available quality gates."""
    return list(_quality_gate_engine._gates.values())


@router.post("/gates/evaluate", response_model=QualityGateEvaluationResult)
def evaluate_quality_gate(
    gate_id: str,
    current_run: EvaluationRunResponse,
    baseline_id: Optional[str] = None,
) -> QualityGateEvaluationResult:
    """Evaluate an evaluation run against a Quality Gate to determine promotion status."""
    baseline = _baseline_manager.get_baseline(baseline_id) if baseline_id else None
    return _quality_gate_engine.evaluate_gate(
        gate_id=gate_id,
        current_run=current_run,
        baseline=baseline,
    )
