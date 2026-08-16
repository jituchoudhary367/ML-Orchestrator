"""
Standard event envelope for ML Orchestrator AI.

Every real-time event MUST conform to this schema.
Events are immutable once created.
"""
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _new_event_id() -> str:
    return f"evt_{uuid.uuid4().hex[:20]}"


def _new_sequence() -> int:
    """Placeholder — actual sequence assigned by publisher from Redis XADD."""
    return 0


class DomainEvent(BaseModel):
    """
    Immutable event envelope.
    All fields are required except those explicitly Optional.
    """

    # --- Identity ---
    event_id: str = Field(default_factory=_new_event_id)
    event_type: str  # e.g. "workflow.started"
    timestamp: datetime = Field(default_factory=_now_utc)
    version: int = Field(default=1)  # schema version

    # --- Scoping ---
    tenant_id: str = Field(default="default")  # future multi-tenancy
    user_id: Optional[str] = None
    project_id: Optional[str] = None
    workflow_id: Optional[str] = None
    entity_id: str  # primary entity this event is about

    # --- Ordering / tracing ---
    sequence: int = Field(default=0)  # assigned by publisher
    correlation_id: Optional[str] = None  # request/session group
    causation_id: Optional[str] = None  # event_id of the cause event

    # --- Data ---
    payload: Dict[str, Any] = Field(default_factory=dict)

    model_config = {"frozen": True}  # Events are immutable

    @classmethod
    def create(
        cls,
        event_type: str,
        entity_id: str,
        payload: Dict[str, Any] | None = None,
        project_id: str | None = None,
        user_id: str | None = None,
        workflow_id: str | None = None,
        correlation_id: str | None = None,
        causation_id: str | None = None,
        tenant_id: str = "default",
    ) -> "DomainEvent":
        return cls(
            event_type=event_type,
            entity_id=entity_id,
            payload=payload or {},
            project_id=project_id,
            user_id=user_id,
            workflow_id=workflow_id,
            correlation_id=correlation_id or str(uuid.uuid4()),
            causation_id=causation_id,
            tenant_id=tenant_id,
        )

    def to_redis_dict(self) -> Dict[str, str]:
        """Serialize for XADD — Redis requires str values."""
        import json
        return {
            "event_id": self.event_id,
            "event_type": self.event_type,
            "timestamp": self.timestamp.isoformat(),
            "version": str(self.version),
            "tenant_id": self.tenant_id,
            "user_id": self.user_id or "",
            "project_id": self.project_id or "",
            "workflow_id": self.workflow_id or "",
            "entity_id": self.entity_id,
            "sequence": str(self.sequence),
            "correlation_id": self.correlation_id or "",
            "causation_id": self.causation_id or "",
            "payload": json.dumps(self.payload),
        }

    @classmethod
    def from_redis_dict(cls, data: Dict[str, str]) -> "DomainEvent":
        import json
        return cls(
            event_id=data["event_id"],
            event_type=data["event_type"],
            timestamp=datetime.fromisoformat(data["timestamp"]),
            version=int(data.get("version", 1)),
            tenant_id=data.get("tenant_id", "default"),
            user_id=data.get("user_id") or None,
            project_id=data.get("project_id") or None,
            workflow_id=data.get("workflow_id") or None,
            entity_id=data["entity_id"],
            sequence=int(data.get("sequence", 0)),
            correlation_id=data.get("correlation_id") or None,
            causation_id=data.get("causation_id") or None,
            payload=json.loads(data.get("payload", "{}")),
        )
