"""AgentTask ORM model — extended with self-heal tracking and reviewer state."""
import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Text, Integer, ForeignKey
from sqlalchemy.orm import relationship

from app.database.base import Base


class AgentTask(Base):
    __tablename__ = "agent_tasks"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_name = Column(String(100), nullable=False, index=True)
    status = Column(
        String(50),
        nullable=False,
        default="pending",
        # Values: pending | running | done | failed | retrying | skipped | blocked | healing
    )
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    retry_count = Column(String(10), nullable=True, default="0")
    input_json = Column(Text, nullable=True)
    output_json = Column(Text, nullable=True)
    logs = Column(Text, nullable=True)
    error = Column(Text, nullable=True)

    # Phase 2: self-healing
    self_heal_attempts = Column(Text, nullable=True)  # JSON: list of {cause, fix_applied, outcome, timestamp}

    # Phase 2: reviewer agent fields
    reviewer_decision = Column(String(20), nullable=True)   # approved | blocked | override
    reviewer_reason = Column(Text, nullable=True)
    overridden_by = Column(String(36), ForeignKey("users.id"), nullable=True)
    override_justification = Column(Text, nullable=True)
    overridden_at = Column(DateTime, nullable=True)

    # Relationships
    project = relationship("Project", back_populates="agent_tasks")
