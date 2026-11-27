"""Projects API routes — authenticated and tenant-isolated."""
import logging

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.rbac import (
    get_current_user,
    list_accessible_project_ids,
    require_data_scientist,
    verify_project_id_access,
)
from app.database.models.user import User
from app.database.session import get_db
from app.schemas.project import ProjectCreate, ProjectListResponse, ProjectResponse
from app.services.project_service import ProjectService

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("", response_model=ProjectResponse, status_code=201)
def create_project(
    payload: ProjectCreate,
    current_user: User = Depends(require_data_scientist),
    db: Session = Depends(get_db),
):
    """Create a new ML project owned by the authenticated user."""
    service = ProjectService(db)
    project = service.create(
        payload.name,
        payload.objective,
        owner_id=current_user.id,
        team_id=current_user.team_id,
    )
    return project


@router.get("", response_model=ProjectListResponse)
def list_projects(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List projects accessible to the authenticated user."""
    service = ProjectService(db)
    allowed_ids = list_accessible_project_ids(db, current_user)
    projects = service.list_all(allowed_project_ids=allowed_ids)
    return ProjectListResponse(projects=projects, total=len(projects))


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get a single project by ID (tenant-isolated)."""
    return verify_project_id_access(db, project_id, current_user)


@router.delete("/{project_id}", status_code=204)
def delete_project(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a project and all its associated data (requires write permission)."""
    verify_project_id_access(db, project_id, current_user, require_write=True)
    service = ProjectService(db)
    service.delete(project_id)
