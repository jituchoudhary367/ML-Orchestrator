"""MLModel ORM model — extended with staging, versioning, and rollback."""
import enum
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import relationship

from app.database.base import Base


class ModelStage(str, enum.Enum):
    development = "development"
    staging = "staging"
    production = "production"
    archived = "archived"


class MLModel(Base):
    __tablename__ = "ml_models"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    experiment_id = Column(String(36), ForeignKey("experiments.id", ondelete="SET NULL"), nullable=True)

    model_name = Column(String(255), nullable=False)
    version = Column(Integer, nullable=False, default=1)
    model_path = Column(String(500), nullable=True)
    preprocessor_path = Column(String(500), nullable=True)

    primary_metric_name = Column(String(100), nullable=True)
    primary_metric_value = Column(Float, nullable=True)
    evaluation_json = Column(Text, nullable=True)   # Full metrics dict
    feature_importance_json = Column(Text, nullable=True)

    status = Column(String(50), nullable=False, default="trained")  # trained | deployed | failed
    stage = Column(
        SAEnum(ModelStage, native_enum=False),
        nullable=False,
        default=ModelStage.development,
    )

    deploy_url = Column(String(500), nullable=True)
    docker_image = Column(String(255), nullable=True)
    deployment_version = Column(Integer, nullable=False, default=1)
    k8s_manifest_path = Column(String(500), nullable=True)

    # Rollback chain
    rollback_from_id = Column(String(36), ForeignKey("ml_models.id"), nullable=True)

    # Promotion tracking
    promoted_by = Column(String(36), ForeignKey("users.id"), nullable=True)
    promoted_at = Column(DateTime, nullable=True)

    mlflow_run_id = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    project = relationship("Project", back_populates="models")
    experiment = relationship("Experiment", back_populates="model")
    previous_version = relationship("MLModel", remote_side=[id], foreign_keys=[rollback_from_id])
