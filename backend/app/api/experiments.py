"""Models & Experiments API routes — authenticated and tenant-isolated."""
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.rbac import (
    get_current_user,
    list_accessible_project_ids,
    require_team_lead,
    verify_project_id_access,
)
from app.database.models.model import MLModel
from app.database.models.user import User
from app.database.session import get_db
from app.schemas.experiment import (
    DeployResponse,
    LeaderboardResponse,
    ModelResponse,
)
from app.services.experiment_service import ExperimentService

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("", response_model=dict)
@router.get("/", response_model=dict)
def list_models(
    skip: int = 0,
    limit: int = 10,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List models accessible to the authenticated user."""
    allowed_ids = list_accessible_project_ids(db, current_user)
    q = db.query(MLModel)
    if allowed_ids is not None:
        if not allowed_ids:
            return {"models": [], "total": 0}
        q = q.filter(MLModel.project_id.in_(allowed_ids))
    total = q.count()
    models = q.order_by(MLModel.created_at.desc()).offset(skip).limit(limit).all()
    return {"models": models, "total": total}


@router.get("/{project_id}", response_model=LeaderboardResponse)
def get_leaderboard(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get the model leaderboard and winner for a project (tenant-isolated)."""
    verify_project_id_access(db, project_id, current_user)
    service = ExperimentService(db)
    leaderboard = service.get_leaderboard(project_id)
    if not leaderboard:
        raise HTTPException(
            status_code=404,
            detail="No experiments found for this project. Has training completed?",
        )
    return leaderboard


@router.get("/{project_id}/best", response_model=ModelResponse)
def get_best_model(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get the best deployed model for a project (tenant-isolated)."""
    verify_project_id_access(db, project_id, current_user)
    service = ExperimentService(db)
    model = service.get_best_model(project_id)
    if not model:
        raise HTTPException(
            status_code=404,
            detail="No production model found. Has deployment completed?",
        )
    return model


@router.post("/{model_id}/deploy", response_model=DeployResponse)
def deploy_model(
    model_id: str,
    current_user: User = Depends(require_team_lead),
    db: Session = Depends(get_db),
):
    """Manually trigger deployment of a specific model (requires team_lead + project write access)."""
    model = db.query(MLModel).filter(MLModel.id == model_id).first()
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    verify_project_id_access(db, model.project_id, current_user, require_write=True)

    service = ExperimentService(db)
    result = service.deploy_model(model_id)
    if not result:
        raise HTTPException(status_code=404, detail="Model not found")
    return result
