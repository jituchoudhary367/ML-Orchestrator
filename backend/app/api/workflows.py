"""
Workflows / Orchestrator API routes.
Provides SSE endpoint for real-time status streaming.
"""
import asyncio
import json
import logging
from typing import AsyncGenerator

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.workflow import (
    StartWorkflowRequest,
    StartWorkflowResponse,
    PipelineStatus,
)
from app.services.workflow_service import WorkflowService

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/start", response_model=StartWorkflowResponse)
def start_workflow(
    payload: StartWorkflowRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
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
    )

    return StartWorkflowResponse(
        project_id=payload.project_id,
        status="started",
        message="Pipeline started. Poll /api/v1/agents/status/{project_id} for updates.",
    )


@router.get("/status/{project_id}", response_model=PipelineStatus)
def get_pipeline_status(project_id: str, db: Session = Depends(get_db)):
    """Get the current per-stage pipeline status (polling endpoint)."""
    service = WorkflowService(db)
    status = service.get_status(project_id)
    if not status:
        raise HTTPException(status_code=404, detail="Project not found")
    return status


@router.get("/stream/{project_id}")
async def stream_pipeline_status(project_id: str, db: Session = Depends(get_db)):
    """
    Server-Sent Events (SSE) endpoint for real-time pipeline status updates.
    The frontend subscribes to this to drive the live progress UI.
    """
    service = WorkflowService(db)

    async def event_generator() -> AsyncGenerator[str, None]:
        while True:
            status = service.get_status(project_id)
            if status:
                data = json.dumps(status.model_dump(mode="json"), default=str)
                yield f"data: {data}\n\n"

                # Stop streaming when pipeline reaches a terminal state
                if status.overall_status in ("completed", "failed"):
                    break
            await asyncio.sleep(1.5)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
