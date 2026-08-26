"""
Workflows / Orchestrator API routes.
Provides SSE endpoint for real-time status streaming.
"""
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.api.rbac import get_current_user
from app.events.outbox import emit_event
from app.events.schemas import DomainEvent
from app.events.types import EventType
from app.schemas.workflow import (
    PipelineStatus,
    StartWorkflowRequest,
    StartWorkflowResponse,
)
from app.services.workflow_service import WorkflowService

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/start", response_model=StartWorkflowResponse)
def start_workflow(
    payload: StartWorkflowRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user),
):
    """
    Kick off the full 9-stage ML orchestration pipeline as a background task.
    Returns immediately; poll /status/{project_id} or use SSE for live updates.
    """
    service = WorkflowService(db)

    # Validate project exists
    project = service.get_project(payload.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if project.status == "running":
        raise HTTPException(
            status_code=409,
            detail="Pipeline already running for this project. Stop it first.",
        )

    # Schedule the pipeline in the background
    background_tasks.add_task(
        service.run_pipeline,
        payload.project_id,
        payload.retrain_from_stage,
        current_user.id,
    )

    return StartWorkflowResponse(
        project_id=payload.project_id,
        status="started",
        message="Pipeline started. Poll /api/v1/agents/status/{project_id} for updates.",
    )


@router.post("/cancel/{project_id}")
def cancel_workflow(project_id: str, db: Session = Depends(get_db)):
    """Request cancellation of a running workflow."""
    service = WorkflowService(db)
    project = service.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    if project.status != "running":
        raise HTTPException(status_code=400, detail=f"Cannot cancel project in status {project.status}")
        
    # Update status to cancel_requested
    service.project_service.update_status(project_id, "cancel_requested")
    
    emit_event(
        db,
        DomainEvent.create(
            event_type=EventType.WORKFLOW_CANCEL_REQUESTED,
            entity_id=project_id,
            project_id=project_id,
            payload={"project_id": project_id},
        ),
    )
    db.commit()
    
    return {"status": "cancel_requested", "project_id": project_id}


@router.get("/status/{project_id}", response_model=PipelineStatus)
def get_pipeline_status(project_id: str, db: Session = Depends(get_db)):
    """Get the current per-stage pipeline status (polling endpoint)."""
    service = WorkflowService(db)
    status = service.get_status(project_id)
    if not status:
        raise HTTPException(status_code=404, detail="Project not found")
    return status


# Deprecated: The SSE stream endpoint has been moved to app.api.events.stream_project_events
# and is now powered by Redis Streams instead of DB polling.
