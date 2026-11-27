"""Monitoring API routes — authenticated, tenant-isolated, lock-guarded retrain."""
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.rbac import (
    get_current_user,
    require_data_scientist,
    verify_project_id_access,
)
from app.database.models.user import User
from app.database.session import get_db
from app.events.distributed_lock import acquire_lock, workflow_lock_key
from app.schemas.workflow import MonitoringReport, StartWorkflowResponse
from app.services.workflow_service import WorkflowService

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/drift/{project_id}", response_model=MonitoringReport)
def get_drift_report(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get the latest data drift report for a project (tenant-isolated)."""
    verify_project_id_access(db, project_id, current_user)
    service = WorkflowService(db)
    report = service.get_monitoring_report(project_id)
    if not report:
        raise HTTPException(
            status_code=404,
            detail="No monitoring report found. Has the pipeline completed?",
        )
    return report


@router.get("/performance/{project_id}")
def get_performance_metrics(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get live performance metrics vs baseline for a project (tenant-isolated)."""
    verify_project_id_access(db, project_id, current_user)
    service = WorkflowService(db)
    metrics = service.get_performance_metrics(project_id)
    if not metrics:
        raise HTTPException(status_code=404, detail="Project not found or no model deployed")
    return metrics


@router.post("/retrain/{project_id}", response_model=StartWorkflowResponse)
def trigger_retrain(
    project_id: str,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_data_scientist),
    db: Session = Depends(get_db),
):
    """
    Manual retrain trigger — re-runs the pipeline from Stage 7 (Training).
    Requires data_scientist+ and project write access.
    """
    verify_project_id_access(db, project_id, current_user, require_write=True)
    service = WorkflowService(db)

    try:
        with acquire_lock(workflow_lock_key(project_id), timeout=5):
            project = service.get_project(project_id)
            if not project:
                raise HTTPException(status_code=404, detail="Project not found")
            if project.status in ("running", "retraining"):
                raise HTTPException(
                    status_code=409,
                    detail="Pipeline already running. Wait for it to finish before retraining.",
                )
            service.project_service.update_status(project_id, "retraining")
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))

    background_tasks.add_task(
        service.run_pipeline,
        project_id,
        "training",
        current_user.id,
    )

    return StartWorkflowResponse(
        project_id=project_id,
        status="retraining",
        message="Retrain triggered. Pipeline will run from Training stage.",
    )
