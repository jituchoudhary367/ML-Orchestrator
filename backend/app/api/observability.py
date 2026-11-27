"""FastAPI Observability & Operational Intelligence API Router."""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.rbac import get_current_user, require_team_lead
from app.database.models.user import User, UserRole
from app.database.session import get_db
from app.observability.alerts import AlertEvaluationService
from app.observability.service import ObservabilityService
from app.observability.system_health import get_system_health_snapshot

router = APIRouter()


class ObservabilityAlertRuleCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    description: Optional[str] = None
    rule_type: str = Field(..., min_length=2, max_length=64)
    severity: str = Field(default="high")
    metric_name: str = Field(..., min_length=2, max_length=80)
    operator: str = Field(default=">")
    threshold: float
    window_minutes: int = Field(default=60, ge=1, le=43200)
    project_id: Optional[str] = None
    agent_id: Optional[str] = None
    enabled: bool = True


class ObservabilityAlertRuleUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    severity: Optional[str] = None
    operator: Optional[str] = None
    threshold: Optional[float] = None
    window_minutes: Optional[int] = Field(default=None, ge=1, le=43200)
    enabled: Optional[bool] = None
    agent_id: Optional[str] = None


class ResolveIncidentRequest(BaseModel):
    note: Optional[str] = Field(default=None, max_length=1000)


@router.get("/overview")
def get_observability_overview(
    time_range: str = Query("24h", description="1h | 6h | 24h | 7d | 30d | all"),
    project_id: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return ObservabilityService(db).get_overview(
        current_user,
        time_range=time_range,
        project_id=project_id,
    )


@router.get("/traces")
def list_workflow_traces(
    time_range: str = Query("all"),
    project_id: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    agent_id: Optional[str] = Query(None),
    model: Optional[str] = Query(None),
    provider: Optional[str] = Query(None),
    failure_category: Optional[str] = Query(None),
    eval_outcome: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return ObservabilityService(db).list_traces(
        current_user,
        time_range=time_range,
        project_id=project_id,
        status_filter=status_filter,
        agent_id=agent_id,
        model=model,
        provider=provider,
        failure_category=failure_category,
        eval_outcome=eval_outcome,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.get("/traces/{trace_or_workflow_id}")
def get_workflow_trace_detail(
    trace_or_workflow_id: str,
    include_prompts: bool = Query(False, description="Include redacted prompt/response previews (admin/team_lead only)"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return ObservabilityService(db).get_trace_detail(
        current_user,
        trace_or_workflow_id,
        include_prompts=include_prompts,
    )


@router.get("/executions/{execution_id}")
def get_execution_detail(
    execution_id: str,
    include_prompts: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return ObservabilityService(db).get_execution_detail(
        current_user,
        execution_id,
        include_prompts=include_prompts,
    )


@router.get("/agents/performance")
def get_agents_performance(
    time_range: str = Query("7d"),
    project_id: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return ObservabilityService(db).get_agent_performance(
        current_user,
        time_range=time_range,
        project_id=project_id,
    )


@router.get("/evaluations")
def get_evaluation_analytics(
    time_range: str = Query("30d"),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return ObservabilityService(db).get_evaluation_analytics(
        current_user,
        time_range=time_range,
        limit=limit,
        offset=offset,
    )


@router.get("/grounding")
def get_grounding_analytics(
    time_range: str = Query("7d"),
    project_id: Optional[str] = Query(None),
    agent_id: Optional[str] = Query(None),
    verification_status: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return ObservabilityService(db).get_grounding_analytics(
        current_user,
        time_range=time_range,
        project_id=project_id,
        agent_id=agent_id,
        verification_status=verification_status,
        limit=limit,
        offset=offset,
    )


@router.get("/self-healing")
def get_self_healing_analytics(
    time_range: str = Query("7d"),
    project_id: Optional[str] = Query(None),
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return ObservabilityService(db).get_self_healing_analytics(
        current_user,
        time_range=time_range,
        project_id=project_id,
        limit=limit,
        offset=offset,
    )


@router.get("/costs")
def get_cost_analytics(
    time_range: str = Query("7d"),
    project_id: Optional[str] = Query(None),
    agent_id: Optional[str] = Query(None),
    provider: Optional[str] = Query(None),
    model: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return ObservabilityService(db).get_cost_analytics(
        current_user,
        time_range=time_range,
        project_id=project_id,
        agent_id=agent_id,
        provider=provider,
        model=model,
    )


@router.get("/system-health")
def get_system_health(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return get_system_health_snapshot(db)


# ── Alerts & Incidents ────────────────────────────────────────────────────────

@router.get("/alerts/rules")
def list_observability_alert_rules(
    project_id: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    allowed_ids, _ = ObservabilityService(db)._scope_projects(current_user, project_id)
    return AlertEvaluationService(db).list_rules(project_id=project_id, accessible_project_ids=allowed_ids)


@router.post("/alerts/rules", status_code=status.HTTP_201_CREATED)
def create_observability_alert_rule(
    req: ObservabilityAlertRuleCreate,
    current_user: User = Depends(require_team_lead),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if req.project_id:
        ObservabilityService(db)._scope_projects(current_user, req.project_id)
    return AlertEvaluationService(db).create_rule(req.model_dump(), user_id=current_user.id)


@router.put("/alerts/rules/{rule_id}")
def update_observability_alert_rule(
    rule_id: str,
    req: ObservabilityAlertRuleUpdate,
    current_user: User = Depends(require_team_lead),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    updated = AlertEvaluationService(db).update_rule(rule_id, req.model_dump(exclude_unset=True))
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert rule not found")
    return updated


@router.delete("/alerts/rules/{rule_id}")
def delete_observability_alert_rule(
    rule_id: str,
    current_user: User = Depends(require_team_lead),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    ok = AlertEvaluationService(db).delete_rule(rule_id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert rule not found")
    return {"status": "deleted"}


@router.post("/alerts/evaluate")
def evaluate_observability_alerts(
    project_id: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if project_id:
        ObservabilityService(db)._scope_projects(current_user, project_id)
    health_snap = get_system_health_snapshot(db)
    return AlertEvaluationService(db).evaluate_rules(project_id=project_id, system_health=health_snap)


@router.get("/alerts/incidents")
def list_observability_incidents(
    status_filter: Optional[str] = Query(None, alias="status"),
    severity: Optional[str] = Query(None),
    project_id: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    allowed_ids, _ = ObservabilityService(db)._scope_projects(current_user, project_id)
    return AlertEvaluationService(db).list_incidents(
        status=status_filter,
        severity=severity,
        project_id=project_id,
        accessible_project_ids=allowed_ids,
        limit=limit,
        offset=offset,
    )


@router.post("/alerts/incidents/{incident_id}/acknowledge")
def acknowledge_observability_incident(
    incident_id: str,
    current_user: User = Depends(require_team_lead),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    inc = AlertEvaluationService(db).acknowledge_incident(incident_id, current_user.id)
    if not inc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    return inc


@router.post("/alerts/incidents/{incident_id}/resolve")
def resolve_observability_incident(
    incident_id: str,
    req: ResolveIncidentRequest = ResolveIncidentRequest(),
    current_user: User = Depends(require_team_lead),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    inc = AlertEvaluationService(db).resolve_incident(incident_id, current_user.id, note=req.note)
    if not inc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    return inc
