"""
Database models package.
Import all models here so that:
1. Alembic can discover them for migrations.
2. Base.metadata.create_all() knows about every table.
"""
# ── Core MVP models ────────────────────────────────────────────────────────
from app.database.models.user import User, Team, AuditLog
from app.database.models.project import Project
from app.database.models.dataset import Dataset
from app.database.models.experiment import Experiment
from app.database.models.model import MLModel
from app.database.models.workflow import AgentTask

# ── Phase 2 models ─────────────────────────────────────────────────────────
from app.database.models.notification import Notification, AlertRule

# ── Real-Time Event Infrastructure (Phase 3) ───────────────────────────────
from app.events.outbox import EventOutbox, EventLog
from app.events.idempotency import IdempotencyKey

__all__ = [
    # Phase 2
    "User",
    "Team",
    "AuditLog",
    "Notification",
    "AlertRule",
    # Core
    "Project",
    "Dataset",
    "Experiment",
    "MLModel",
    "AgentTask",
    # Real-Time Event Infrastructure
    "EventOutbox",
    "EventLog",
    "IdempotencyKey",
]
