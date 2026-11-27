"""
Deployments API — version history, health status, rollback, promote.
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.rbac import (
    get_current_user,
    list_accessible_project_ids,
    require_team_lead,
    verify_project_id_access,
)
from app.database.models.model import MLModel, ModelStage
from app.database.models.user import User
from app.database.session import get_db
from app.events.distributed_lock import (
    acquire_lock,
    model_promotion_lock_key,
    rollback_lock_key,
)
from app.events.outbox import emit_event
from app.events.schemas import DomainEvent
from app.events.types import EventType

router = APIRouter()


@router.get("")
def list_deployments(
    environment: str | None = None,
    project_id: str | None = None,
    skip: int = 0,
    limit: int = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List deployed models accessible to the current user with pagination and filtering."""
    q = db.query(MLModel).filter(MLModel.stage.in_([ModelStage.staging, ModelStage.production]))
    if project_id:
        verify_project_id_access(db, project_id, current_user)
        q = q.filter(MLModel.project_id == project_id)
    else:
        allowed_ids = list_accessible_project_ids(db, current_user)
        if allowed_ids is not None:
            if not allowed_ids:
                return {"total": 0, "deployments": []}
            q = q.filter(MLModel.project_id.in_(allowed_ids))
    if environment:
        q = q.filter(MLModel.stage == environment)

    total = q.count()
    models = q.order_by(MLModel.created_at.desc()).offset(skip).limit(limit).all()

    return {
        "total": total,
        "deployments": [_model_to_deployment(m) for m in models],
    }


@router.get("/{model_id}")
def get_deployment(
    model_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    model = db.query(MLModel).filter(MLModel.id == model_id).first()
    if not model:
        raise HTTPException(status_code=404, detail="Deployment not found")
    verify_project_id_access(db, model.project_id, current_user)
    return _model_to_deployment(model, include_history=True)


@router.post("/{model_id}/rollback")
def rollback_deployment(
    model_id: str,
    target_version_id: str,
    current_user: User = Depends(require_team_lead),
    db: Session = Depends(get_db),
):
    """Roll back a deployment to a previous version."""
    current = db.query(MLModel).filter(MLModel.id == model_id).first()
    target = db.query(MLModel).filter(MLModel.id == target_version_id).first()

    if not current or not target:
        raise HTTPException(status_code=404, detail="Model version not found")
    verify_project_id_access(db, current.project_id, current_user, require_write=True)
    if current.project_id != target.project_id:
        raise HTTPException(status_code=400, detail="Cannot rollback across projects")

    try:
        with acquire_lock(rollback_lock_key(current.project_id), timeout=15):
            # Archive current, promote target
            prev_stage = current.stage
            current.stage = ModelStage.archived
            target.stage = prev_stage if prev_stage != ModelStage.archived else ModelStage.production
            target.promoted_by = current_user.id
            target.promoted_at = datetime.utcnow()
            target.rollback_from_id = current.id

            emit_event(
                db,
                DomainEvent.create(
                    event_type=EventType.DEPLOYMENT_ROLLBACK,
                    entity_id=current.project_id,
                    project_id=current.project_id,
                    user_id=current_user.id,
                    payload={
                        "from_model_id": model_id,
                        "from_version": current.version,
                        "to_model_id": target_version_id,
                        "to_version": target.version,
                        "rolled_back_by": current_user.name,
                    },
                ),
            )
            db.commit()
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))

    return {
        "status": "rolled_back",
        "from_version": current.version,
        "to_version": target.version,
        "rolled_back_by": current_user.name,
    }


@router.post("/{model_id}/promote")
def promote_deployment(
    model_id: str,
    target_stage: str,  # "staging" | "production"
    current_user: User = Depends(require_team_lead),
    db: Session = Depends(get_db),
):
    """Promote a model from development → staging or staging → production."""
    model = db.query(MLModel).filter(MLModel.id == model_id).first()
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    verify_project_id_access(db, model.project_id, current_user, require_write=True)

    valid_stages = {
        ModelStage.development: ModelStage.staging,
        ModelStage.staging: ModelStage.production,
    }
    next_stage = valid_stages.get(model.stage)
    if not next_stage:
        raise HTTPException(status_code=400, detail=f"Cannot promote from stage '{model.stage}'")
    if target_stage and target_stage != next_stage:
        raise HTTPException(status_code=400, detail=f"Next valid stage is '{next_stage}'")

    try:
        with acquire_lock(model_promotion_lock_key(model_id), timeout=15):
            prev_stage = model.stage
            model.stage = next_stage
            model.promoted_by = current_user.id
            model.promoted_at = datetime.utcnow()

            emit_event(
                db,
                DomainEvent.create(
                    event_type=EventType.MODEL_PROMOTED,
                    entity_id=model_id,
                    project_id=model.project_id,
                    user_id=current_user.id,
                    payload={
                        "model_id": model_id,
                        "model_name": model.model_name,
                        "from_stage": prev_stage,
                        "to_stage": next_stage,
                        "promoted_by": current_user.name,
                    },
                ),
            )
            db.commit()
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))

    return {
        "status": "promoted",
        "model_id": model_id,
        "stage": next_stage,
        "promoted_by": current_user.name,
    }


def _model_to_deployment(model: MLModel, include_history: bool = False) -> dict:
    result = {
        "id": model.id,
        "project_id": model.project_id,
        "model_name": model.model_name,
        "version": model.version,
        "deployment_version": model.deployment_version,
        "stage": model.stage,
        "status": model.status,
        "deploy_url": model.deploy_url,
        "docker_image": model.docker_image,
        "primary_metric_name": model.primary_metric_name,
        "primary_metric_value": model.primary_metric_value,
        "promoted_at": model.promoted_at.isoformat() if model.promoted_at else None,
        "created_at": model.created_at.isoformat(),
    }
    if include_history and model.rollback_from_id:
        result["rollback_from_id"] = model.rollback_from_id
    return result
