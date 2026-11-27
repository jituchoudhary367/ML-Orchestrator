"""
Database models package.
Import all models here so that:
1. Alembic can discover them for migrations.
2. Base.metadata.create_all() knows about every table.
"""
# ── Core MVP models ────────────────────────────────────────────────────────
from app.database.models.dataset import Dataset
from app.database.models.experiment import Experiment
from app.database.models.model import MLModel

# ── Phase 2 models ─────────────────────────────────────────────────────────
from app.database.models.notification import AlertRule, Notification
from app.database.models.project import Project
from app.database.models.user import AuditLog, Team, User
from app.database.models.workflow import AgentTask
from app.events.idempotency import IdempotencyKey

# ── Real-Time Event Infrastructure (Phase 3) ───────────────────────────────
from app.events.outbox import EventLog, EventOutbox

# ── Agent Harness Foundation ───────────────────────────────────────────────
from app.database.models.harness import AgentExecutionRecord

# ── Grounding, Evidence & Provenance (Phase 2) ─────────────────────────────
from app.database.models.evidence import ClaimModel, EvidenceModel, ProvenanceEdgeModel

# ── Evaluation Engine (Phase 3) ────────────────────────────────────────────
from app.database.models.evaluation import (
    CaseResultModel,
    EvaluationBaselineModel,
    EvaluationCaseModel,
    EvaluationDatasetModel,
    EvaluationRunModel,
    EvaluatorResultModel,
    QualityGateModel,
    QualityGateResultModel,
)

# ── Observability & Incidents (Phase 4) ────────────────────────────────────
from app.database.models.observability import (
    ObservabilityAlertRule,
    ObservabilityIncident,
)

__all__ = [
    "AgentExecutionRecord",
    "AgentTask",
    "AlertRule",
    "AuditLog",
    "CaseResultModel",
    "ClaimModel",
    "Dataset",
    "EvaluationBaselineModel",
    "EvaluationCaseModel",
    "EvaluationDatasetModel",
    "EvaluationRunModel",
    "EvaluatorResultModel",
    "EventLog",
    # Real-Time Event Infrastructure
    "EventOutbox",
    "EvidenceModel",
    "Experiment",
    "IdempotencyKey",
    "MLModel",
    "Notification",
    "ObservabilityAlertRule",
    "ObservabilityIncident",
    # Grounding & Provenance
    "ProvenanceEdgeModel",
    # Quality Gates & Evaluation
    "QualityGateModel",
    "QualityGateResultModel",
    # Core
    "Project",
    "Team",
    # Phase 2
    "User",
]
