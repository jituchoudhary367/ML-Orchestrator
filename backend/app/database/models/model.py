"""MLModel ORM model — model registry."""
import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Text, Float, Integer, ForeignKey
from sqlalchemy.orm import relationship

from app.database.base import Base


class MLModel(Base):
    __tablename__ = "models"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False)
    experiment_id = Column(String(36), ForeignKey("experiments.id"), nullable=True)
    model_name = Column(String(255), nullable=False)
    version = Column(Integer, default=1, nullable=False)
    file_path = Column(Text, nullable=True)           # Path to serialised .pkl/.joblib
    docker_image = Column(String(255), nullable=True) # Docker image tag
    deploy_url = Column(String(255), nullable=True)   # Local / cloud endpoint
    accuracy = Column(Float, nullable=True)
    primary_metric_name = Column(String(100), nullable=True)  # e.g. "accuracy" / "r2"
    primary_metric_value = Column(Float, nullable=True)
    evaluation_json = Column(Text, nullable=True)     # Full evaluation report JSON
    # Status: staging | production | archived
    status = Column(String(50), default="staging", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    project = relationship("Project", back_populates="models")
    experiment = relationship("Experiment", back_populates="model")
