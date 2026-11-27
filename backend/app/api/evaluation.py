"""FastAPI router for Phase 3 Evaluation Engine with optional DB persistence."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.rbac import get_current_user, require_team_lead
from app.database.models.user import User, UserRole
from app.database.models.evaluation import (
    CaseResultModel,
    EvaluationBaselineModel,
    EvaluationCaseModel,
    EvaluationDatasetModel,
    EvaluationRunModel,
    EvaluatorResultModel,
    QualityGateModel,
    QualityGateResultModel,
)
from app.database.session import get_db
from app.evaluation.baselines import BaselineManager, RegressionDetector
from app.evaluation.engine import EvaluationEngine
from app.evaluation.evaluators.base import EvaluatorRegistry
from app.evaluation.quality_gates import QualityGateEngine
from app.evaluation.schemas import (
    BaselineCreate,
    BaselineResponse,
    CaseEvaluationSummary,
    EvaluationCaseCreate,
    EvaluationRunCreate,
    EvaluationRunResponse,
    QualityGateEvaluationResult,
    QualityGateResponse,
    RegressionReport,
)
from app.evaluation.types import CaseCategory

router = APIRouter(prefix="/evaluation", tags=["Evaluation Engine"])

# Global singleton instances for in-memory catalog & fallback operation
_evaluation_engine = EvaluationEngine()
_baseline_manager = BaselineManager()
_quality_gate_engine = QualityGateEngine()


def _valid_db(db: Any) -> Session | None:
    return db if isinstance(db, Session) else None


def _ensure_dataset_and_cases_in_db(db: Session) -> str:
    dataset = (
        db.query(EvaluationDatasetModel)
        .filter(EvaluationDatasetModel.name == "ml_orchestrator_standard_eval_v1")
        .first()
    )
    if not dataset:
        dataset = EvaluationDatasetModel(
            id="eval_ds_standard_v1",
            name="ml_orchestrator_standard_eval_v1",
            version="1.0.0",
            description="Curated evaluation benchmark suite for all 11 specialized ML Orchestrator agents and full workflow.",
            dataset_metadata={"curated": True},
            is_active=True,
        )
        db.add(dataset)
        db.flush()

    existing_case_ids = {row[0] for row in db.query(EvaluationCaseModel.id).all()}
    for c in _evaluation_engine.list_cases():
        cid = c["id"]
        if cid not in existing_case_ids:
            cat = c.get("category")
            diff = c.get("difficulty")
            db.add(
                EvaluationCaseModel(
                    id=cid,
                    dataset_id=dataset.id,
                    name=c.get("name", cid),
                    category=cat.value if hasattr(cat, "value") else str(cat),
                    target_type=c.get("target_type", "agent"),
                    target_id=c.get("target_id", "unknown"),
                    difficulty=diff.value if hasattr(diff, "value") else str(diff),
                    scenario_description=c.get("scenario_description", ""),
                    input_configuration=c.get("input_configuration", {}),
                    expected_constraints=c.get("expected_constraints", {}),
                    grounding_requirements=c.get("grounding_requirements", {}),
                    evaluator_configs=c.get("evaluator_configs", []),
                    tags=c.get("tags", []),
                )
            )
    db.flush()
    return dataset.id


def _persist_run_to_db(db: Session, run: EvaluationRunResponse) -> None:
    try:
        ds_id = _ensure_dataset_and_cases_in_db(db)
        run_model = EvaluationRunModel(
            id=run.id,
            run_name=run.run_name,
            run_type=run.run_type,
            status=run.status.value if hasattr(run.status, "value") else str(run.status),
            target_type=run.target_type,
            dataset_id=run.dataset_id or ds_id,
            total_cases=run.total_cases,
            passed_cases=run.passed_cases,
            failed_cases=run.failed_cases,
            error_cases=run.error_cases,
            overall_score=run.overall_score,
            aggregated_metrics=run.aggregated_metrics,
            run_config=run.run_config,
            run_metadata=run.run_metadata,
            started_at=run.started_at,
            completed_at=run.completed_at,
            created_at=run.created_at,
        )
        db.add(run_model)
        db.flush()

        for cs in run.case_results or []:
            cr_id = f"cr_{uuid.uuid4().hex[:12]}"
            cr = CaseResultModel(
                id=cr_id,
                run_id=run.id,
                case_id=cs.case_id,
                status=cs.status.value if hasattr(cs.status, "value") else str(cs.status),
                overall_score=cs.overall_score,
                duration_ms=cs.duration_ms,
                execution_output=cs.execution_metadata,
                failure_reason=cs.failure_reason,
                case_metadata=cs.execution_metadata,
            )
            db.add(cr)
            db.flush()

            for er in cs.evaluator_results:
                db.add(
                    EvaluatorResultModel(
                        id=f"er_{uuid.uuid4().hex[:12]}",
                        case_result_id=cr_id,
                        evaluator_name=er.evaluator_name,
                        evaluator_type=er.evaluator_type.value if hasattr(er.evaluator_type, "value") else str(er.evaluator_type),
                        passed=er.passed,
                        score=er.score,
                        weight=er.weight,
                        metrics=er.metrics,
                        details=er.details,
                        failure_message=er.failure_message,
                    )
                )
        db.commit()
    except Exception:
        db.rollback()


# ── Evaluators Catalog ─────────────────────────────────────────────────────────

@router.get("/evaluators", response_model=List[Dict[str, Any]])
def list_evaluators(
    current_user: User = Depends(get_current_user),
) -> List[Dict[str, Any]]:
    """List all registered evaluators and their descriptions."""
    return EvaluatorRegistry.list_evaluators()


# ── Evaluation Cases ───────────────────────────────────────────────────────────

@router.get("/cases", response_model=List[Dict[str, Any]])
def list_cases(
    category: Optional[CaseCategory] = Query(None, description="Filter by case category"),
    target_id: Optional[str] = Query(None, description="Filter by target agent or workflow"),
    current_user: User = Depends(get_current_user),
) -> List[Dict[str, Any]]:
    """List available evaluation cases."""
    return _evaluation_engine.list_cases(category=category, target_id=target_id)


@router.get("/cases/{case_id}", response_model=Dict[str, Any])
def get_case(
    case_id: str,
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Get a specific evaluation case by ID."""
    case = _evaluation_engine.get_case(case_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Evaluation case '{case_id}' not found")
    return case


@router.post("/cases", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
def register_case(
    case_in: EvaluationCaseCreate,
    current_user: User = Depends(require_team_lead),
) -> Dict[str, Any]:
    """Register a new evaluation case in the catalog (team_lead+)."""
    case_dict = case_in.model_dump()
    _evaluation_engine.register_case(case_dict)
    return case_dict


# ── Evaluation Runs ────────────────────────────────────────────────────────────

@router.post("/runs", response_model=EvaluationRunResponse, status_code=status.HTTP_201_CREATED)
def execute_evaluation_run(
    request: EvaluationRunCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EvaluationRunResponse:
    """Execute an evaluation run across specified cases, categories, or agents."""
    if isinstance(current_user, User) and current_user.role == UserRole.viewer:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot trigger evaluation runs.")
    run = _evaluation_engine.run_suite(request=request)
    session = _valid_db(db)
    if session is not None:
        _persist_run_to_db(session, run)
    return run


@router.post("/cases/{case_id}/run", response_model=CaseEvaluationSummary)
def execute_single_case(
    case_id: str,
    current_user: User = Depends(get_current_user),
) -> CaseEvaluationSummary:
    """Execute an individual evaluation case and return detailed scoring."""
    if isinstance(current_user, User) and current_user.role == UserRole.viewer:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot execute evaluation cases.")
    case = _evaluation_engine.get_case(case_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Case '{case_id}' not found")
    return _evaluation_engine.run_case(case_dict=case)


# ── Baselines & Regressions ───────────────────────────────────────────────────

@router.post("/baselines", response_model=BaselineResponse, status_code=status.HTTP_201_CREATED)
def create_baseline(
    request: BaselineCreate,
    current_run: EvaluationRunResponse,
    current_user: User = Depends(require_team_lead),
    db: Session = Depends(get_db),
) -> BaselineResponse:
    """Create a new versioned reference baseline from an evaluation run (team_lead+)."""
    bl = _baseline_manager.create_baseline(request=request, run_data=current_run)
    session = _valid_db(db)
    if session is not None:
        try:
            # Ensure run exists in DB before inserting baseline FK
            if not session.query(EvaluationRunModel).filter(EvaluationRunModel.id == current_run.id).first():
                _persist_run_to_db(session, current_run)
            session.add(
                EvaluationBaselineModel(
                    id=bl.id,
                    name=bl.name,
                    version=bl.version,
                    description=bl.description,
                    run_id=bl.run_id,
                    dataset_id=bl.dataset_id,
                    is_active=True,
                    baseline_metrics=bl.baseline_metrics,
                    tolerance_thresholds=bl.tolerance_thresholds,
                    created_at=bl.created_at,
                    created_by=bl.created_by,
                )
            )
            session.commit()
        except Exception:
            session.rollback()
    return bl


@router.get("/baselines", response_model=List[BaselineResponse])
def list_baselines(current_user: User = Depends(get_current_user)) -> List[BaselineResponse]:
    """List all registered baselines."""
    return _baseline_manager.list_baselines()


@router.get("/baselines/{baseline_id}", response_model=BaselineResponse)
def get_baseline(
    baseline_id: str,
    current_user: User = Depends(get_current_user),
) -> BaselineResponse:
    """Get a baseline by ID."""
    bl = _baseline_manager.get_baseline(baseline_id)
    if not bl:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Baseline '{baseline_id}' not found")
    return bl


@router.post("/baselines/{baseline_id}/compare", response_model=RegressionReport)
def compare_run_to_baseline(
    baseline_id: str,
    current_run: EvaluationRunResponse,
    current_user: User = Depends(get_current_user),
) -> RegressionReport:
    """Compare a current evaluation run against a pinned baseline to detect regressions."""
    baseline = _baseline_manager.get_baseline(baseline_id)
    if not baseline:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Baseline '{baseline_id}' not found")
    return RegressionDetector.compare(current_run=current_run, baseline=baseline)


# ── Quality Gates ─────────────────────────────────────────────────────────────

@router.get("/gates", response_model=List[QualityGateResponse])
def list_quality_gates(current_user: User = Depends(get_current_user)) -> List[QualityGateResponse]:
    """List available quality gates."""
    return list(_quality_gate_engine._gates.values())


@router.post("/gates/evaluate", response_model=QualityGateEvaluationResult)
def evaluate_quality_gate(
    gate_id: str,
    current_run: EvaluationRunResponse,
    baseline_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QualityGateEvaluationResult:
    """Evaluate an evaluation run against a Quality Gate to determine promotion status."""
    baseline = _baseline_manager.get_baseline(baseline_id) if baseline_id else None
    result = _quality_gate_engine.evaluate_gate(
        gate_id=gate_id,
        current_run=current_run,
        baseline=baseline,
    )
    session = _valid_db(db)
    if session is not None:
        try:
            gate = _quality_gate_engine.get_gate(gate_id) or _quality_gate_engine._gates["default_gate"]
            if not session.query(QualityGateModel).filter(QualityGateModel.id == gate.id).first():
                session.add(
                    QualityGateModel(
                        id=gate.id,
                        name=gate.name,
                        description=gate.description,
                        rules=gate.rules,
                        blocking_evaluators=gate.blocking_evaluators,
                        regression_tolerance=gate.regression_tolerance,
                        is_active=True,
                    )
                )
            if not session.query(EvaluationRunModel).filter(EvaluationRunModel.id == current_run.id).first():
                _persist_run_to_db(session, current_run)
            session.add(
                QualityGateResultModel(
                    id=f"qgr_{uuid.uuid4().hex[:12]}",
                    gate_id=gate.id,
                    run_id=current_run.id,
                    baseline_id=baseline.id if baseline else None,
                    decision=result.decision.value if hasattr(result.decision, "value") else str(result.decision),
                    overall_passed=result.overall_passed,
                    rule_results=[r.model_dump() for r in result.rule_results],
                    violations=result.violations,
                    warnings=result.warnings,
                    created_at=datetime.now(timezone.utc),
                )
            )
            session.commit()
        except Exception:
            session.rollback()
    return result
