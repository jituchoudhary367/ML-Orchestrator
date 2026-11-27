"""Database models for Phase 4 Operational Alert Rules and Incidents."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, String, Text

from app.database.base import Base


class ObservabilityAlertRule(Base):
    """Configurable operational alert rules across workflows, agents, grounding, evals, and costs."""

    __tablename__ = "observability_alert_rules"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(160), nullable=False)
    description = Column(Text, nullable=True)
    rule_type = Column(String(64), nullable=False, index=True)
    severity = Column(String(24), nullable=False, default="high", index=True)  # critical | high | medium | low
    metric_name = Column(String(80), nullable=False)
    operator = Column(String(16), nullable=False, default=">")  # > | >= | < | <= | ==
    threshold = Column(Float, nullable=False)
    window_minutes = Column(Integer, nullable=False, default=60)

    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True)
    agent_id = Column(String(64), nullable=True, index=True)
    enabled = Column(Boolean, nullable=False, default=True, index=True)
    created_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class ObservabilityIncident(Base):
    """Deduplicated operational incident records triggered by alert rules or system anomalies."""

    __tablename__ = "observability_incidents"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    fingerprint = Column(String(128), nullable=False, index=True)  # Dedup key when status != resolved
    rule_id = Column(String(36), ForeignKey("observability_alert_rules.id", ondelete="SET NULL"), nullable=True, index=True)
    rule_type = Column(String(64), nullable=False, index=True)
    severity = Column(String(24), nullable=False, default="high", index=True)
    status = Column(String(24), nullable=False, default="open", index=True)  # open | acknowledged | resolved

    title = Column(String(255), nullable=False)
    summary = Column(Text, nullable=False)
    metric_name = Column(String(80), nullable=True)
    metric_value = Column(Float, nullable=True)
    threshold_value = Column(Float, nullable=True)

    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True)
    workflow_id = Column(String(64), nullable=True, index=True)
    trace_id = Column(String(64), nullable=True, index=True)
    agent_id = Column(String(64), nullable=True, index=True)
    evaluation_run_id = Column(String(64), nullable=True, index=True)

    occurrence_count = Column(Integer, nullable=False, default=1)
    first_seen_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    last_seen_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True)

    acknowledged_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    acknowledged_at = Column(DateTime, nullable=True)
    resolved_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resolved_at = Column(DateTime, nullable=True)
    resolution_note = Column(Text, nullable=True)

    metadata_json = Column(Text, nullable=True)

    __table_args__ = (
        Index("ix_obs_incident_fp_status", "fingerprint", "status"),
        Index("ix_obs_incident_status_seen", "status", "last_seen_at"),
    )
