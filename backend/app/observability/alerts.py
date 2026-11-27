"""Operational Alerts & Incident Management Service.

Supports configurable alert rules across workflows, agents, grounding,
evaluations, quality gates, recovery failures, and cost thresholds.
Deduplicates recurring alerts into grouped incidents via deterministic fingerprints.
"""
from __future__ import annotations

import json
import logging
import operator
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.database.models.evaluation import EvaluationRunModel, QualityGateResultModel
from app.database.models.evidence import ClaimModel
from app.database.models.harness import AgentExecutionRecord
from app.database.models.observability import ObservabilityAlertRule, ObservabilityIncident
from app.events.outbox import emit_event
from app.events.schemas import DomainEvent
from app.events.types import EventType

logger = logging.getLogger(__name__)

_OPS = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
    "!=": operator.ne,
}

DEFAULT_SYSTEM_ALERT_RULES: list[dict[str, Any]] = [
    {
        "id": "rule_agent_failure_rate",
        "name": "Agent Execution Failure Spike",
        "description": "Triggers when recent agent failure rate exceeds 25% over the evaluation window.",
        "rule_type": "agent_failure_spike",
        "severity": "critical",
        "metric_name": "agent_failure_rate",
        "operator": ">",
        "threshold": 0.25,
        "window_minutes": 60,
    },
    {
        "id": "rule_excessive_retries",
        "name": "Excessive Retry Rate",
        "description": "Triggers when retried executions exceed 30% of agent runs.",
        "rule_type": "excessive_retries",
        "severity": "high",
        "metric_name": "retry_rate",
        "operator": ">",
        "threshold": 0.30,
        "window_minutes": 60,
    },
    {
        "id": "rule_grounding_contradictions",
        "name": "Critical Contradicted Claims",
        "description": "Triggers when contradicted claims are detected in recent executions.",
        "rule_type": "grounding_failure",
        "severity": "critical",
        "metric_name": "contradicted_claims_count",
        "operator": ">",
        "threshold": 0.0,
        "window_minutes": 1440,
    },
    {
        "id": "rule_quality_gate_failures",
        "name": "Quality Gate Blocked Promotion",
        "description": "Triggers when any evaluation quality gate fails.",
        "rule_type": "quality_gate_failure",
        "severity": "high",
        "metric_name": "failed_quality_gates_count",
        "operator": ">",
        "threshold": 0.0,
        "window_minutes": 1440,
    },
]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _naive_utc(dt: datetime) -> datetime:
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


class AlertEvaluationService:
    """Evaluates operational alert rules against telemetry and manages incident lifecycles."""

    def __init__(self, db: Session):
        self.db = db

    def ensure_default_rules(self) -> None:
        """Seed baseline operational rules only if table is completely empty."""
        try:
            count = self.db.query(ObservabilityAlertRule).count()
            if count > 0:
                return
            for r in DEFAULT_SYSTEM_ALERT_RULES:
                self.db.add(ObservabilityAlertRule(**r))
            self.db.commit()
        except Exception as exc:
            logger.debug(f"Could not seed default alert rules: {exc}")
            self.db.rollback()

    def list_rules(self, project_id: str | None = None, accessible_project_ids: list[str] | None = None) -> list[dict[str, Any]]:
        self.ensure_default_rules()
        q = self.db.query(ObservabilityAlertRule)
        if project_id:
            q = q.filter(
                (ObservabilityAlertRule.project_id == project_id) | (ObservabilityAlertRule.project_id.is_(None))
            )
        elif accessible_project_ids is not None:
            q = q.filter(
                (ObservabilityAlertRule.project_id.in_(accessible_project_ids)) | (ObservabilityAlertRule.project_id.is_(None))
            )
        rows = q.order_by(ObservabilityAlertRule.created_at.desc()).all()
        return [self._rule_to_dict(r) for r in rows]

    def create_rule(self, payload: dict[str, Any], user_id: str | None = None) -> dict[str, Any]:
        rule = ObservabilityAlertRule(
            name=payload["name"],
            description=payload.get("description"),
            rule_type=payload["rule_type"],
            severity=payload.get("severity", "high"),
            metric_name=payload["metric_name"],
            operator=payload.get("operator", ">"),
            threshold=float(payload["threshold"]),
            window_minutes=int(payload.get("window_minutes", 60)),
            project_id=payload.get("project_id"),
            agent_id=payload.get("agent_id"),
            enabled=bool(payload.get("enabled", True)),
            created_by=user_id,
        )
        self.db.add(rule)
        self.db.commit()
        self.db.refresh(rule)
        return self._rule_to_dict(rule)

    def update_rule(self, rule_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        rule = self.db.query(ObservabilityAlertRule).filter(ObservabilityAlertRule.id == rule_id).first()
        if not rule:
            return None
        for field in ("name", "description", "severity", "operator", "threshold", "window_minutes", "enabled", "agent_id"):
            if field in updates and updates[field] is not None:
                setattr(rule, field, updates[field])
        self.db.commit()
        self.db.refresh(rule)
        return self._rule_to_dict(rule)

    def delete_rule(self, rule_id: str) -> bool:
        rule = self.db.query(ObservabilityAlertRule).filter(ObservabilityAlertRule.id == rule_id).first()
        if not rule:
            return False
        self.db.delete(rule)
        self.db.commit()
        return True

    def evaluate_rules(self, *, project_id: str | None = None, system_health: dict[str, Any] | None = None) -> dict[str, Any]:
        """Evaluate all enabled rules against actual DB telemetry and create/update deduplicated incidents."""
        self.ensure_default_rules()
        q = self.db.query(ObservabilityAlertRule).filter(ObservabilityAlertRule.enabled.is_(True))
        if project_id:
            q = q.filter(
                (ObservabilityAlertRule.project_id == project_id) | (ObservabilityAlertRule.project_id.is_(None))
            )
        rules = q.all()

        evaluated = 0
        triggered_incidents: list[dict[str, Any]] = []

        for rule in rules:
            evaluated += 1
            metric_val, context = self._compute_metric(rule, project_id_override=project_id, system_health=system_health)
            if metric_val is None:
                continue

            op_fn = _OPS.get(rule.operator, operator.gt)
            if op_fn(metric_val, rule.threshold):
                inc = self._upsert_incident(rule, metric_val, context)
                triggered_incidents.append(self._incident_to_dict(inc))

        self.db.commit()
        return {
            "rules_evaluated": evaluated,
            "incidents_triggered": len(triggered_incidents),
            "incidents": triggered_incidents,
            "evaluated_at": _utcnow().isoformat(),
        }

    def list_incidents(
        self,
        *,
        status: str | None = None,
        severity: str | None = None,
        project_id: str | None = None,
        accessible_project_ids: list[str] | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        q = self.db.query(ObservabilityIncident)
        if status and status != "all":
            q = q.filter(ObservabilityIncident.status == status)
        if severity and severity != "all":
            q = q.filter(ObservabilityIncident.severity == severity)
        if project_id:
            q = q.filter(ObservabilityIncident.project_id == project_id)
        elif accessible_project_ids is not None:
            q = q.filter(
                (ObservabilityIncident.project_id.in_(accessible_project_ids)) | (ObservabilityIncident.project_id.is_(None))
            )
        total = q.count()
        rows = q.order_by(ObservabilityIncident.last_seen_at.desc()).offset(offset).limit(limit).all()
        return {
            "total": total,
            "items": [self._incident_to_dict(r) for r in rows],
        }

    def acknowledge_incident(self, incident_id: str, user_id: str) -> dict[str, Any] | None:
        inc = self.db.query(ObservabilityIncident).filter(ObservabilityIncident.id == incident_id).first()
        if not inc:
            return None
        if inc.status == "open":
            inc.status = "acknowledged"
            inc.acknowledged_by = user_id
            inc.acknowledged_at = _utcnow()
            try:
                emit_event(
                    self.db,
                    DomainEvent.create(
                        event_type=EventType.ALERT_ACKNOWLEDGED,
                        entity_id=inc.id,
                        project_id=inc.project_id,
                        user_id=user_id,
                        payload={"incident_id": inc.id, "title": inc.title, "severity": inc.severity},
                    ),
                )
            except Exception:
                pass
            self.db.commit()
            self.db.refresh(inc)
        return self._incident_to_dict(inc)

    def resolve_incident(self, incident_id: str, user_id: str, note: str | None = None) -> dict[str, Any] | None:
        inc = self.db.query(ObservabilityIncident).filter(ObservabilityIncident.id == incident_id).first()
        if not inc:
            return None
        inc.status = "resolved"
        inc.resolved_by = user_id
        inc.resolved_at = _utcnow()
        inc.resolution_note = note
        try:
            emit_event(
                self.db,
                DomainEvent.create(
                    event_type=EventType.ALERT_RESOLVED,
                    entity_id=inc.id,
                    project_id=inc.project_id,
                    user_id=user_id,
                    payload={"incident_id": inc.id, "title": inc.title, "resolution_note": note},
                ),
            )
        except Exception:
            pass
        self.db.commit()
        self.db.refresh(inc)
        return self._incident_to_dict(inc)

    def _compute_metric(
        self,
        rule: ObservabilityAlertRule,
        *,
        project_id_override: str | None = None,
        system_health: dict[str, Any] | None = None,
    ) -> tuple[float | None, dict[str, Any]]:
        since = _naive_utc(_utcnow() - timedelta(minutes=rule.window_minutes))
        target_project = project_id_override or rule.project_id
        metric = rule.metric_name

        exec_q = self.db.query(AgentExecutionRecord).filter(AgentExecutionRecord.started_at >= since)
        if target_project:
            exec_q = exec_q.filter(AgentExecutionRecord.project_id == target_project)
        if rule.agent_id:
            exec_q = exec_q.filter(AgentExecutionRecord.agent_id == rule.agent_id)

        if metric in ("agent_failure_rate", "workflow_failure_rate", "retry_rate", "avg_latency_seconds", "failed_recovery_count", "total_cost_usd"):
            records = exec_q.all()
            if not records:
                return None, {}
            total = len(records)
            latest = records[-1]
            ctx = {
                "project_id": target_project or latest.project_id,
                "workflow_id": latest.workflow_id,
                "trace_id": latest.trace_id,
                "agent_id": rule.agent_id or latest.agent_id,
            }
            if metric == "agent_failure_rate":
                failed = sum(1 for r in records if r.status in ("failed", "rejected", "budget_exhausted", "requires_escalation"))
                return round(failed / total, 4), ctx
            if metric == "workflow_failure_rate":
                by_wf: dict[str, list[AgentExecutionRecord]] = {}
                for r in records:
                    by_wf.setdefault(r.workflow_id, []).append(r)
                wf_failed = sum(
                    1 for grp in by_wf.values()
                    if any(x.status in ("failed", "rejected", "budget_exhausted", "requires_escalation") for x in grp)
                )
                return round(wf_failed / len(by_wf), 4), ctx
            if metric == "retry_rate":
                retried = sum(1 for r in records if (r.attempt or 0) > 0 or (r.retry_count or 0) > 0)
                return round(retried / total, 4), ctx
            if metric == "avg_latency_seconds":
                durs = [r.duration_seconds for r in records if r.duration_seconds is not None]
                return (round(sum(durs) / len(durs), 4) if durs else None), ctx
            if metric == "failed_recovery_count":
                failed_rec = sum(
                    1 for r in records
                    if r.status == "requires_escalation" or (r.recovery_outcome_json and '"escalated": true' in r.recovery_outcome_json)
                )
                return float(failed_rec), ctx
            if metric == "total_cost_usd":
                cost = sum(float(r.estimated_cost_usd or 0.0) for r in records)
                return round(cost, 6), ctx

        if metric in ("contradicted_claims_count", "unverified_claims_count"):
            cq = self.db.query(ClaimModel).filter(ClaimModel.created_at >= since)
            if target_project:
                cq = cq.filter(ClaimModel.project_id == target_project)
            if rule.agent_id:
                cq = cq.filter(ClaimModel.agent_id == rule.agent_id)
            if metric == "contradicted_claims_count":
                bad = cq.filter(ClaimModel.verification_status == "contradicted").all()
            else:
                bad = cq.filter(ClaimModel.verification_status == "unverified").all()
            if not bad:
                return 0.0, {}
            last = bad[-1]
            return float(len(bad)), {
                "project_id": last.project_id,
                "workflow_id": last.workflow_id,
                "agent_id": last.agent_id,
            }

        if metric == "failed_quality_gates_count":
            gates = (
                self.db.query(QualityGateResultModel)
                .filter(QualityGateResultModel.created_at >= since, QualityGateResultModel.overall_passed.is_(False))
                .all()
            )
            if not gates:
                return 0.0, {}
            return float(len(gates)), {"evaluation_run_id": gates[-1].run_id}

        if metric == "evaluation_regression_count":
            runs = (
                self.db.query(EvaluationRunModel)
                .filter(EvaluationRunModel.created_at >= since, EvaluationRunModel.failed_cases > 0)
                .all()
            )
            if not runs:
                return 0.0, {}
            return float(len(runs)), {"evaluation_run_id": runs[-1].id}

        if metric == "infrastructure_down_count" and system_health:
            deps = system_health.get("dependencies", [])
            down = [d["name"] for d in deps if d.get("status") == "down"]
            return float(len(down)), {"down_services": down}

        return None, {}

    def _upsert_incident(
        self,
        rule: ObservabilityAlertRule,
        metric_val: float,
        context: dict[str, Any],
    ) -> ObservabilityIncident:
        fingerprint = f"{rule.id}:{context.get('project_id') or 'global'}:{context.get('agent_id') or 'all'}"
        existing = (
            self.db.query(ObservabilityIncident)
            .filter(
                ObservabilityIncident.fingerprint == fingerprint,
                ObservabilityIncident.status != "resolved",
            )
            .first()
        )
        now = _utcnow()
        if existing:
            existing.occurrence_count += 1
            existing.last_seen_at = now
            existing.metric_value = metric_val
            existing.workflow_id = context.get("workflow_id") or existing.workflow_id
            existing.trace_id = context.get("trace_id") or existing.trace_id
            existing.evaluation_run_id = context.get("evaluation_run_id") or existing.evaluation_run_id
            return existing

        inc = ObservabilityIncident(
            fingerprint=fingerprint,
            rule_id=rule.id,
            rule_type=rule.rule_type,
            severity=rule.severity,
            status="open",
            title=rule.name,
            summary=(
                f"Alert rule '{rule.name}' triggered: {rule.metric_name}={metric_val} "
                f"(condition {rule.operator} {rule.threshold} within {rule.window_minutes}m)."
            ),
            metric_name=rule.metric_name,
            metric_value=metric_val,
            threshold_value=rule.threshold,
            project_id=context.get("project_id"),
            workflow_id=context.get("workflow_id"),
            trace_id=context.get("trace_id"),
            agent_id=context.get("agent_id"),
            evaluation_run_id=context.get("evaluation_run_id"),
            occurrence_count=1,
            first_seen_at=now,
            last_seen_at=now,
            metadata_json=json.dumps(context, default=str),
        )
        self.db.add(inc)
        self.db.flush()
        try:
            emit_event(
                self.db,
                DomainEvent.create(
                    event_type=EventType.ALERT_CREATED,
                    entity_id=inc.id,
                    project_id=inc.project_id,
                    workflow_id=inc.workflow_id,
                    payload={
                        "incident_id": inc.id,
                        "rule_type": inc.rule_type,
                        "severity": inc.severity,
                        "title": inc.title,
                        "metric_name": inc.metric_name,
                        "metric_value": inc.metric_value,
                        "threshold": inc.threshold_value,
                    },
                ),
            )
        except Exception:
            pass
        return inc

    @staticmethod
    def _rule_to_dict(r: ObservabilityAlertRule) -> dict[str, Any]:
        return {
            "id": r.id,
            "name": r.name,
            "description": r.description,
            "rule_type": r.rule_type,
            "severity": r.severity,
            "metric_name": r.metric_name,
            "operator": r.operator,
            "threshold": r.threshold,
            "window_minutes": r.window_minutes,
            "project_id": r.project_id,
            "agent_id": r.agent_id,
            "enabled": r.enabled,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        }

    @staticmethod
    def _incident_to_dict(i: ObservabilityIncident) -> dict[str, Any]:
        meta = {}
        if i.metadata_json:
            try:
                meta = json.loads(i.metadata_json)
            except Exception:
                pass
        return {
            "id": i.id,
            "fingerprint": i.fingerprint,
            "rule_id": i.rule_id,
            "rule_type": i.rule_type,
            "severity": i.severity,
            "status": i.status,
            "title": i.title,
            "summary": i.summary,
            "metric_name": i.metric_name,
            "metric_value": i.metric_value,
            "threshold_value": i.threshold_value,
            "project_id": i.project_id,
            "workflow_id": i.workflow_id,
            "trace_id": i.trace_id,
            "agent_id": i.agent_id,
            "evaluation_run_id": i.evaluation_run_id,
            "occurrence_count": i.occurrence_count,
            "first_seen_at": i.first_seen_at.isoformat() if i.first_seen_at else None,
            "last_seen_at": i.last_seen_at.isoformat() if i.last_seen_at else None,
            "acknowledged_by": i.acknowledged_by,
            "acknowledged_at": i.acknowledged_at.isoformat() if i.acknowledged_at else None,
            "resolved_by": i.resolved_by,
            "resolved_at": i.resolved_at.isoformat() if i.resolved_at else None,
            "resolution_note": i.resolution_note,
            "metadata": meta,
        }
