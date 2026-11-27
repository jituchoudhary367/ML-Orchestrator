"""Alert rules API routes — authenticated and tenant-isolated."""
import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.rbac import get_current_user, require_data_scientist, verify_project_id_access
from app.database.models.notification import AlertRule
from app.database.models.user import User
from app.database.session import get_db

router = APIRouter()


class AlertRuleCreate(BaseModel):
    project_id: str
    name: str
    metric_name: str
    threshold: float
    direction: str  # "above" | "below"
    channels: dict = {"in_app": True}
    enabled: bool = True


@router.get("/{project_id}")
def list_alert_rules(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_id_access(db, project_id, current_user)
    rules = (
        db.query(AlertRule)
        .filter(AlertRule.project_id == project_id)
        .all()
    )
    return [
        {
            "id": r.id,
            "name": r.name,
            "metric_name": r.metric_name,
            "threshold": r.threshold,
            "direction": r.direction,
            "channels": json.loads(r.channels),
            "enabled": r.enabled,
            "created_at": r.created_at.isoformat(),
        }
        for r in rules
    ]


@router.post("")
def create_alert_rule(
    req: AlertRuleCreate,
    current_user: User = Depends(require_data_scientist),
    db: Session = Depends(get_db),
):
    verify_project_id_access(db, req.project_id, current_user, require_write=True)
    rule = AlertRule(
        project_id=req.project_id,
        user_id=current_user.id,
        name=req.name,
        metric_name=req.metric_name,
        threshold=str(req.threshold),
        direction=req.direction,
        channels=json.dumps(req.channels),
        enabled=req.enabled,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return {"id": rule.id, "status": "created"}


@router.put("/{rule_id}")
def update_alert_rule(
    rule_id: str,
    enabled: bool | None = None,
    current_user: User = Depends(require_data_scientist),
    db: Session = Depends(get_db),
):
    rule = db.query(AlertRule).filter(AlertRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Alert rule not found")
    verify_project_id_access(db, rule.project_id, current_user, require_write=True)
    if enabled is not None:
        rule.enabled = enabled
    db.commit()
    return {"status": "ok"}


@router.delete("/{rule_id}")
def delete_alert_rule(
    rule_id: str,
    current_user: User = Depends(require_data_scientist),
    db: Session = Depends(get_db),
):
    rule = db.query(AlertRule).filter(AlertRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Alert rule not found")
    verify_project_id_access(db, rule.project_id, current_user, require_write=True)
    db.delete(rule)
    db.commit()
    return {"status": "deleted"}
