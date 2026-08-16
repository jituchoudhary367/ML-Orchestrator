"""
Outbox pattern implementation for ML Orchestrator AI.

Guarantees:
  - Events are persisted atomically with state changes in the same DB transaction.
  - A background publisher reads the outbox and publishes to Redis Streams.
  - No event is lost even if Redis is temporarily unavailable.

Usage:
    with db.begin():
        # 1. Make state change
        project.status = "running"
        db.add(project)

        # 2. Emit event in SAME transaction
        emit_event(db, DomainEvent.create(
            event_type=EventType.WORKFLOW_STARTED,
            entity_id=project_id,
            project_id=project_id,
            payload={"objective": project.objective},
        ))
    # Transaction commits both atomically.
"""
import json
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Column, String, DateTime, Text, Integer, Index
from sqlalchemy.orm import Session

from app.database.base import Base
from app.events.schemas import DomainEvent


class EventOutbox(Base):
    """
    Transactional outbox table.
    Events are inserted here atomically with state changes,
    then published to Redis Streams by the background publisher.
    """
    __tablename__ = "event_outbox"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    event_id = Column(String(50), nullable=False, unique=True, index=True)
    event_type = Column(String(100), nullable=False, index=True)
    aggregate_type = Column(String(50), nullable=True, index=True)   # "project" | "workflow" | etc.
    aggregate_id = Column(String(36), nullable=True, index=True)
    tenant_id = Column(String(50), nullable=False, default="default", index=True)
    project_id = Column(String(36), nullable=True, index=True)
    payload = Column(Text, nullable=False, default="{}")
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    published_at = Column(DateTime, nullable=True)
    attempt_count = Column(Integer, nullable=False, default=0)
    last_error = Column(Text, nullable=True)
    status = Column(
        String(20),
        nullable=False,
        default="pending",
        index=True,
        # Values: pending | published | failed | dead_letter
    )

    __table_args__ = (
        Index("ix_outbox_status_created", "status", "created_at"),
    )


class EventLog(Base):
    """
    Durable append-only event log — the authoritative event history.
    Populated by the publisher after successful Redis Streams publish.
    """
    __tablename__ = "event_log"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    event_id = Column(String(50), nullable=False, unique=True, index=True)
    event_type = Column(String(100), nullable=False, index=True)
    tenant_id = Column(String(50), nullable=False, default="default", index=True)
    project_id = Column(String(36), nullable=True, index=True)
    workflow_id = Column(String(36), nullable=True, index=True)
    entity_id = Column(String(36), nullable=True, index=True)
    sequence = Column(Integer, nullable=True, index=True)   # Redis Stream sequence
    redis_stream_id = Column(String(50), nullable=True)     # e.g. "1234567890-0"
    payload = Column(Text, nullable=False, default="{}")
    correlation_id = Column(String(50), nullable=True, index=True)
    causation_id = Column(String(50), nullable=True)
    created_at = Column(DateTime, nullable=False, index=True)
    published_at = Column(DateTime, nullable=True, index=True)

    __table_args__ = (
        Index("ix_eventlog_project_type", "project_id", "event_type"),
        Index("ix_eventlog_tenant_created", "tenant_id", "created_at"),
    )


def emit_event(db: Session, event: DomainEvent) -> EventOutbox:
    """
    Insert event into the outbox within the current DB session.

    IMPORTANT: This must be called within the same transaction as the
    state change it accompanies. The caller is responsible for committing.

    Example:
        project.status = "running"
        db.add(project)
        emit_event(db, DomainEvent.create(...))
        db.commit()  # <-- commits both atomically
    """
    outbox_entry = EventOutbox(
        event_id=event.event_id,
        event_type=event.event_type,
        aggregate_type=_infer_aggregate_type(event.event_type),
        aggregate_id=event.entity_id,
        tenant_id=event.tenant_id,
        project_id=event.project_id,
        payload=json.dumps(event.model_dump(mode="json"), default=str),
        status="pending",
        attempt_count=0,
    )
    db.add(outbox_entry)
    return outbox_entry


def _infer_aggregate_type(event_type: str) -> str:
    """Derive aggregate type from the event type prefix."""
    prefix = event_type.split(".")[0]
    mapping = {
        "workflow": "workflow",
        "agent": "agent",
        "dataset": "dataset",
        "training": "training",
        "evaluation": "evaluation",
        "deployment": "deployment",
        "monitoring": "monitoring",
        "drift": "monitoring",
        "performance": "monitoring",
        "model": "model",
        "model_selection": "model",
        "model_candidate": "model",
        "notification": "notification",
        "alert": "alert",
        "project": "project",
        "review": "review",
        "analysis": "analysis",
        "cleaning": "cleaning",
        "feature_engineering": "feature_engineering",
        "user": "user",
    }
    return mapping.get(prefix, "system")
