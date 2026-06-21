"""Project service — CRUD operations."""
import logging
from sqlalchemy.orm import Session
from app.database.models.project import Project

logger = logging.getLogger(__name__)


class ProjectService:
    def __init__(self, db: Session):
        self.db = db

    def create(self, name: str, objective: str) -> Project:
        project = Project(name=name, objective=objective, status="pending")
        self.db.add(project)
        self.db.commit()
        self.db.refresh(project)
        logger.info(f"Created project: {project.id} — {name}")
        return project

    def get(self, project_id: str) -> Project | None:
        return self.db.query(Project).filter(Project.id == project_id).first()

    def list_all(self) -> list[Project]:
        return (
            self.db.query(Project)
            .order_by(Project.created_at.desc())
            .all()
        )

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
        self.db.commit()
        self.db.refresh(project)
        return project

    def delete(self, project_id: str) -> bool:
        project = self.get(project_id)
        if not project:
            return False
        self.db.delete(project)
        self.db.commit()
        return True
