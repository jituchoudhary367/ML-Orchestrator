"""Experiment ORM model (MLflow run tracking in our DB)."""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import relationship

from app.database.base import Base


class Experiment(Base):
    __tablename__ = "experiments"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False)
    mlflow_run_id = Column(String(255), nullable=True)
    model_name = Column(String(255), nullable=False)
    parameters_json = Column(Text, nullable=True)   # JSON: hyperparameter dict
    metrics_json = Column(Text, nullable=True)       # JSON: metric dict
    primary_metric = Column(Float, nullable=True)    # Quick-sort column
    status = Column(String(50), default="pending")  # pending | running | done | failed
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    completed_at = Column(DateTime, nullable=True)

    # Relationships
    project = relationship("Project", back_populates="experiments")
    model = relationship("MLModel", back_populates="experiment", uselist=False)
