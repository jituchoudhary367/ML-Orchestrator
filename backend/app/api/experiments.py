"""Models & Experiments API routes."""
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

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
def list_models(skip: int = 0, limit: int = 10, db: Session = Depends(get_db)):
    """List all models."""
    service = ExperimentService(db)
    models, total = service.list_models(skip, limit)
    return {"models": models, "total": total}

@router.get("/{project_id}", response_model=LeaderboardResponse)
def get_leaderboard(project_id: str, db: Session = Depends(get_db)):
    """Get the model leaderboard and winner for a project."""
    service = ExperimentService(db)
    leaderboard = service.get_leaderboard(project_id)
    if not leaderboard:
        raise HTTPException(
            status_code=404,
            detail="No experiments found for this project. Has training completed?",
        )
    return leaderboard


@router.get("/{project_id}/best", response_model=ModelResponse)
def get_best_model(project_id: str, db: Session = Depends(get_db)):
    """Get the best deployed model for a project."""
    service = ExperimentService(db)
    model = service.get_best_model(project_id)
    if not model:
        raise HTTPException(
            status_code=404,
            detail="No production model found. Has deployment completed?",
        )
    return model


@router.post("/{model_id}/deploy", response_model=DeployResponse)
def deploy_model(model_id: str, db: Session = Depends(get_db)):
    """Manually trigger deployment of a specific model."""
    service = ExperimentService(db)
    result = service.deploy_model(model_id)
    if not result:
        raise HTTPException(status_code=404, detail="Model not found")
    return result
