"""
Database models package.
Import all models here so that:
1. Alembic can discover them for migrations.
2. Base.metadata.create_all() knows about every table.
"""
from app.database.models.project import Project
from app.database.models.dataset import Dataset
from app.database.models.experiment import Experiment
from app.database.models.model import MLModel
from app.database.models.workflow import AgentTask

__all__ = [
    "Project",
    "Dataset",
    "Experiment",
    "MLModel",
    "AgentTask",
]
