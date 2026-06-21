"""Monitoring API routes — drift, performance, retrain trigger."""
import logging
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.workflow import MonitoringReport, StartWorkflowResponse
from app.services.workflow_service import WorkflowService

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/drift/{project_id}", response_model=MonitoringReport)
def get_drift_report(project_id: str, db: Session = Depends(get_db)):
    """Get the latest data drift report for a project."""
    service = WorkflowService(db)
    report = service.get_monitoring_report(project_id)
    if not report:
        raise HTTPException(
            status_code=404,
            detail="No monitoring report found. Has the pipeline completed?",
        )
    return report


@router.get("/performance/{project_id}")
def get_performance_metrics(project_id: str, db: Session = Depends(get_db)):
    """Get live performance metrics vs baseline for a project."""
    service = WorkflowService(db)
    metrics = service.get_performance_metrics(project_id)
    if not metrics:
        raise HTTPException(status_code=404, detail="Project not found or no model deployed")
    return metrics


@router.post("/retrain/{project_id}", response_model=StartWorkflowResponse)
def trigger_retrain(
    project_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """
    Manual retrain trigger — re-runs the pipeline from Stage 7 (Training).
    This implements the feedback loop from the Monitoring Agent.
    """
    service = WorkflowService(db)

    project = service.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if project.status == "running":
        raise HTTPException(
            status_code=409,
            detail="Pipeline already running. Wait for it to finish before retraining.",
        )

    # Retrain starting from the training stage (skips data prep stages)
    background_tasks.add_task(
        service.run_pipeline,
        project_id,
        "training",  # retrain_from_stage
    )

    return StartWorkflowResponse(
        project_id=project_id,
        status="retraining",
        message="Retrain triggered. Pipeline will run from Training stage.",
    )
