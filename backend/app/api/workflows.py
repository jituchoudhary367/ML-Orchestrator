"""Workflows / Orchestrator API routes — RBAC, locking, and idempotency hardened."""
import hashlib
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.api.rbac import (
    get_current_user,
    require_data_scientist,
    verify_project_id_access,
)
from app.database.models.user import User
from app.database.session import get_db
from app.events.distributed_lock import acquire_lock, workflow_lock_key
from app.events.idempotency import IdempotencyService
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
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_data_scientist),
):
    """
    Kick off the ML orchestration pipeline as a background task.
    Enforces project write access, optional Idempotency-Key deduplication,
    and a distributed lock around concurrent start checks.
    """
    verify_project_id_access(db, payload.project_id, current_user, require_write=True)

    idem_svc = IdempotencyService(db)
    idem_record_id: str | None = None
    if idempotency_key:
        req_hash = hashlib.sha256(payload.model_dump_json().encode("utf-8")).hexdigest()
        try:
            idem_res = idem_svc.check_or_create(
                key=f"workflow_start:{current_user.id}:{idempotency_key}",
                operation="start_workflow",
                user_id=current_user.id,
                request_hash=req_hash,
            )
        except ValueError as ve:
            raise HTTPException(status_code=409, detail=str(ve))
        if idem_res.already_exists and idem_res.cached_response:
            return StartWorkflowResponse(**idem_res.cached_response)
        idem_record_id = idem_res.record.id

    service = WorkflowService(db)
    try:
        with acquire_lock(workflow_lock_key(payload.project_id), timeout=5):
            project = service.get_project(payload.project_id)
            if not project:
                raise HTTPException(status_code=404, detail="Project not found")
            if project.status in ("running", "retraining"):
                raise HTTPException(
                    status_code=409,
                    detail="Pipeline already running for this project. Stop it first.",
                )
            service.project_service.update_status(payload.project_id, "running")
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))

    background_tasks.add_task(
        service.run_pipeline,
        payload.project_id,
        payload.retrain_from_stage,
        current_user.id,
    )

    resp = StartWorkflowResponse(
        project_id=payload.project_id,
        status="started",
        message="Pipeline started. Poll /api/v1/agents/status/{project_id} for updates.",
    )
    if idem_record_id:
        idem_svc.complete(idem_record_id, resp.model_dump())
    return resp


@router.post("/cancel/{project_id}")
def cancel_workflow(
    project_id: str,
    current_user: User = Depends(require_data_scientist),
    db: Session = Depends(get_db),
):
    """Request cancellation of a running workflow (tenant-isolated)."""
    project = verify_project_id_access(db, project_id, current_user, require_write=True)
    if project.status not in ("running", "retraining"):
        raise HTTPException(status_code=400, detail=f"Cannot cancel project in status {project.status}")

    service = WorkflowService(db)
    service.project_service.update_status(project_id, "cancel_requested")

    emit_event(
        db,
        DomainEvent.create(
            event_type=EventType.WORKFLOW_CANCEL_REQUESTED,
            entity_id=project_id,
            project_id=project_id,
            user_id=current_user.id,
            payload={"project_id": project_id},
        ),
    )
    db.commit()

    return {"status": "cancel_requested", "project_id": project_id}


@router.get("/status/{project_id}", response_model=PipelineStatus)
def get_pipeline_status(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get the current per-stage pipeline status (tenant-isolated)."""
    verify_project_id_access(db, project_id, current_user)
    service = WorkflowService(db)
    status = service.get_status(project_id)
    if not status:
        raise HTTPException(status_code=404, detail="Project not found")
    return status
