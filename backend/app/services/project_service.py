"""Project service — CRUD operations with real-time event emission."""
import logging

from sqlalchemy.orm import Session

from app.database.models.project import Project
from app.events.outbox import emit_event
from app.events.schemas import DomainEvent
from app.events.types import EventType

logger = logging.getLogger(__name__)


class ProjectService:
    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        name: str,
        objective: str,
        *,
        owner_id: str | None = None,
        team_id: str | None = None,
    ) -> Project:
        project = Project(
            name=name,
            objective=objective,
            status="pending",
            owner_id=owner_id,
            team_id=team_id,
        )
        self.db.add(project)
        self.db.flush()
        emit_event(
            self.db,
            DomainEvent.create(
                event_type=EventType.PROJECT_CREATED,
                entity_id=project.id,
                project_id=project.id,
                user_id=owner_id,
                payload={"name": name, "objective": objective, "status": "pending"},
            ),
        )
        self.db.commit()
        self.db.refresh(project)
        logger.info(f"Created project: {project.id} — {name}")
        return project

    def get(self, project_id: str) -> Project | None:
        return self.db.query(Project).filter(Project.id == project_id).first()

    def list_all(self, allowed_project_ids: list[str] | None = None) -> list[Project]:
        q = self.db.query(Project)
        if allowed_project_ids is not None:
            if not allowed_project_ids:
                return []
            q = q.filter(Project.id.in_(allowed_project_ids))
        return q.order_by(Project.created_at.desc()).all()

    def update_status(
        self,
        project_id: str,
        status: str,
        current_stage: str | None = None,
        problem_type: str | None = None,
        error: str | None = None,
    ) -> Project | None:
        project = self.get(project_id)
        if not project:
            return None
        project.status = status
        if current_stage is not None:
            project.current_stage = current_stage
        if problem_type is not None:
            project.problem_type = problem_type
        if error is not None:
            project.error = error

        emit_event(
            self.db,
            DomainEvent.create(
                event_type=EventType.PROJECT_UPDATED,
                entity_id=project_id,
                project_id=project_id,
                payload={
                    "status": status,
                    "current_stage": current_stage,
                    "problem_type": problem_type,
                    "error": error,
                },
            ),
        )
        self.db.commit()
        self.db.refresh(project)
        return project

    def delete(self, project_id: str) -> bool:
        project = self.get(project_id)
        if not project:
            return False
        emit_event(
            self.db,
            DomainEvent.create(
                event_type=EventType.PROJECT_DELETED,
                entity_id=project_id,
                project_id=project_id,
                payload={"project_id": project_id, "name": project.name},
            ),
        )
        self.db.delete(project)
        self.db.commit()
        return True

