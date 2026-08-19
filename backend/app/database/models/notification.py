"""Notification and AlertRule ORM models."""
import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String, Text
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import relationship

from app.database.base import Base


class NotificationType(str, enum.Enum):
    pipeline_complete = "pipeline_complete"
    pipeline_failed = "pipeline_failed"
    stage_complete = "stage_complete"
    reviewer_blocked = "reviewer_blocked"
    deployment_live = "deployment_live"
    deployment_failed = "deployment_failed"
    drift_detected = "drift_detected"
    performance_drop = "performance_drop"
    retrain_recommended = "retrain_recommended"
    team_activity = "team_activity"
    system = "system"


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    type = Column(
        SAEnum(NotificationType, native_enum=False),
        nullable=False,
    )
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    link = Column(String(500), nullable=True)    # Relative URL to navigate to
    read = Column(Boolean, default=False, nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    user = relationship("User", back_populates="notifications")


class AlertRule(Base):
    __tablename__ = "alert_rules"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    name = Column(String(255), nullable=False)
    metric_name = Column(String(100), nullable=False)   # e.g. "accuracy", "drift_score"
    threshold = Column(String(20), nullable=False)       # stored as string for flexibility
    direction = Column(String(10), nullable=False)       # "above" | "below"
    # JSON: {"slack": true, "email": false, "in_app": true}
    channels = Column(Text, nullable=False, default='{"in_app": true}')
    enabled = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
