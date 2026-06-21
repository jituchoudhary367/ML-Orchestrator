"""AgentTask ORM model — per-stage task log (workflow.py / agent_tasks table)."""
import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Text, ForeignKey
from sqlalchemy.orm import relationship

from app.database.base import Base


class AgentTask(Base):
    __tablename__ = "agent_tasks"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False)
    agent_name = Column(String(100), nullable=False)
    # Status: pending | running | done | failed | retrying
    status = Column(String(50), default="pending", nullable=False)
    input_json = Column(Text, nullable=True)          # Serialised input state slice
    output_json = Column(Text, nullable=True)         # Serialised agent output
    logs = Column(Text, nullable=True)                # Log lines for the UI
    retry_count = Column(String(10), default="0")
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    project = relationship("Project", back_populates="agent_tasks")
