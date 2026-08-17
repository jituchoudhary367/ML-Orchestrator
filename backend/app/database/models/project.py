"""Project ORM model — extended with owner, team, archived flag."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import relationship

from app.database.base import Base


class Project(Base):
    __tablename__ = "projects"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(255), nullable=False)
    objective = Column(Text, nullable=False)
    status = Column(
        String(50),
        nullable=False,
        default="pending",
        # Values: pending | running | completed | failed | retraining | blocked
    )
    current_stage = Column(String(100), nullable=True)
    problem_type = Column(String(50), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    error = Column(Text, nullable=True)

    # Phase 2: ownership & team
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    team_id = Column(String(36), ForeignKey("teams.id", ondelete="SET NULL"), nullable=True)
    archived = Column(Boolean, default=False, nullable=False)

    # Relationships
    datasets = relationship("Dataset", back_populates="project", cascade="all, delete")
    experiments = relationship("Experiment", back_populates="project", cascade="all, delete")
    agent_tasks = relationship("AgentTask", back_populates="project", cascade="all, delete")
    models = relationship("MLModel", back_populates="project", cascade="all, delete")
    team = relationship("Team", back_populates="projects")
