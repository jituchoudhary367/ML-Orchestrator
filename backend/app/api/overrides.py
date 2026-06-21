"""Reviewer override API — Team Leads can unblock a blocked pipeline."""
import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database.models.user import User, UserRole
from app.database.models.workflow import AgentTask
from app.database.models.project import Project
from app.database.models.user import AuditLog
from app.database.session import get_db
from app.api.rbac import require_team_lead

router = APIRouter()


class OverrideRequest(BaseModel):
    justification: str


@router.post("/{project_id}")
def override_reviewer_block(
    project_id: str,
    req: OverrideRequest,
    current_user: User = Depends(require_team_lead),
    db: Session = Depends(get_db),
):
    """
    Team Lead overrides a reviewer block.
    - Sets the project back to running
    - Marks the reviewer task as overridden
    - Logs to AuditLog
    - Resumes pipeline from the deployer stage
    """
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.status != "blocked":
        raise HTTPException(status_code=400, detail="Project is not in 'blocked' state")

    # Update reviewer task
    reviewer_task = (
        db.query(AgentTask)
        .filter(
            AgentTask.project_id == project_id,
            AgentTask.agent_name == "reviewer_pre",
        )
        .first()
    )
    if reviewer_task:
        reviewer_task.reviewer_decision = "override"
        reviewer_task.overridden_by = current_user.id
        reviewer_task.override_justification = req.justification
        reviewer_task.overridden_at = datetime.utcnow()

    # Audit log
    audit = AuditLog(
        user_id=current_user.id,
        action="reviewer.override",
        resource_type="project",
        resource_id=project_id,
        details=json.dumps({
            "justification": req.justification,
            "previous_status": project.status,
        }),
    )
    db.add(audit)

    # Resume pipeline from deployer
    project.status = "running"
    project.current_stage = "deployer"
    project.error = None
    db.commit()

    # Trigger pipeline resume in background
    from fastapi import BackgroundTasks
    from app.services.workflow_service import WorkflowService
    import threading

    def resume():
        from app.database.session import SessionLocal
        bg_db = SessionLocal()
        try:
            from app.orchestrator.executor import PipelineExecutor
            executor = PipelineExecutor(bg_db)
            executor.execute(project_id, retrain_from_stage="deployer")
        finally:
            bg_db.close()

    thread = threading.Thread(target=resume, daemon=True)
    thread.start()

    return {
        "status": "override_applied",
        "project_id": project_id,
        "resumed_from": "deployer",
        "overridden_by": current_user.name,
        "justification": req.justification,
    }
