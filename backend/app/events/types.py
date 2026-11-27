"""
Comprehensive event type taxonomy for ML Orchestrator AI.

Every meaningful state transition in the ML lifecycle has a dedicated event type.
"""


class EventType:
    # ── Workflow ───────────────────────────────────────────────────────────
    WORKFLOW_CREATED = "workflow.created"
    WORKFLOW_QUEUED = "workflow.queued"
    WORKFLOW_STARTED = "workflow.started"
    WORKFLOW_PAUSED = "workflow.paused"
    WORKFLOW_RESUMED = "workflow.resumed"
    WORKFLOW_CANCEL_REQUESTED = "workflow.cancel_requested"
    WORKFLOW_CANCELLED = "workflow.cancelled"
    WORKFLOW_RETRYING = "workflow.retrying"
    WORKFLOW_COMPLETED = "workflow.completed"
    WORKFLOW_FAILED = "workflow.failed"
    WORKFLOW_RECOVERED = "workflow.recovered"

    # ── Agent ──────────────────────────────────────────────────────────────
    AGENT_STARTED = "agent.started"
    AGENT_PROGRESS = "agent.progress"
    AGENT_TOOL_CALLED = "agent.tool_called"
    AGENT_TOOL_COMPLETED = "agent.tool_completed"
    AGENT_COMPLETED = "agent.completed"
    AGENT_FAILED = "agent.failed"
    AGENT_RETRYING = "agent.retrying"
    AGENT_SKIPPED = "agent.skipped"

    # ── Harness Governance & Telemetry ─────────────────────────────────────
    HARNESS_EXECUTION_STARTED = "harness.execution_started"
    HARNESS_EXECUTION_COMPLETED = "harness.execution_completed"
    HARNESS_VALIDATION_FAILED = "harness.validation_failed"
    HARNESS_BUDGET_EXHAUSTED = "harness.budget_exhausted"
    HARNESS_POLICY_VIOLATION = "harness.policy_violation"
    HARNESS_STATE_REJECTED = "harness.state_rejected"
    HARNESS_RECOVERY_ATTEMPTED = "harness.recovery_attempted"

    # ── Dataset ────────────────────────────────────────────────────────────
    DATASET_UPLOADED = "dataset.uploaded"
    DATASET_VALIDATING = "dataset.validating"
    DATASET_VALIDATED = "dataset.validated"
    DATASET_PROCESSING = "dataset.processing"
    DATASET_PROCESSED = "dataset.processed"
    DATASET_FAILED = "dataset.failed"
    DATASET_DELETED = "dataset.deleted"

    # ── Data Engine / Profiling ────────────────────────────────────────────
    DATA_PROFILING_STARTED = "data_engine.profiling_started"
    DATA_PROFILING_COMPLETED = "data_engine.profiling_completed"
    DATA_ENGINE_SELECTED = "data_engine.selected"
    DATA_ENGINE_FALLBACK = "data_engine.fallback"
    DATA_ENGINE_SWITCHED = "data_engine.switched"
    DATA_PROCESSING_STARTED = "data_engine.processing_started"
    DATA_PROCESSING_PROGRESS = "data_engine.processing_progress"
    DATA_PROCESSING_COMPLETED = "data_engine.processing_completed"
    MEMORY_WARNING = "data_engine.memory_warning"
    MEMORY_LIMIT_DETECTED = "data_engine.memory_limit_detected"

    # ── Analysis ───────────────────────────────────────────────────────────
    ANALYSIS_STARTED = "analysis.started"
    ANALYSIS_PROGRESS = "analysis.progress"
    ANALYSIS_COMPLETED = "analysis.completed"
    ANALYSIS_FAILED = "analysis.failed"

    # ── Cleaning ───────────────────────────────────────────────────────────
    CLEANING_STARTED = "cleaning.started"
    CLEANING_PROGRESS = "cleaning.progress"
    CLEANING_COMPLETED = "cleaning.completed"
    CLEANING_FAILED = "cleaning.failed"

    # ── Feature Engineering ────────────────────────────────────────────────
    FEATURE_ENGINEERING_STARTED = "feature_engineering.started"
    FEATURE_ENGINEERING_PROGRESS = "feature_engineering.progress"
    FEATURE_ENGINEERING_COMPLETED = "feature_engineering.completed"
    FEATURE_ENGINEERING_FAILED = "feature_engineering.failed"

    # ── Model Selection ────────────────────────────────────────────────────
    MODEL_SELECTION_STARTED = "model_selection.started"
    MODEL_CANDIDATE_GENERATED = "model_candidate.generated"
    MODEL_CANDIDATE_EVALUATED = "model_candidate.evaluated"
    MODEL_SELECTION_COMPLETED = "model_selection.completed"

    # ── Training ───────────────────────────────────────────────────────────
    TRAINING_STARTED = "training.started"
    TRAINING_PROGRESS = "training.progress"
    TRAINING_TRIAL_STARTED = "training.trial_started"
    TRAINING_TRIAL_COMPLETED = "training.trial_completed"
    TRAINING_BEST_MODEL_UPDATED = "training.best_model_updated"
    TRAINING_COMPLETED = "training.completed"
    TRAINING_FAILED = "training.failed"
    TRAINING_CANCELLED = "training.cancelled"

    # ── Evaluation ─────────────────────────────────────────────────────────
    EVALUATION_STARTED = "evaluation.started"
    EVALUATION_PROGRESS = "evaluation.progress"
    EVALUATION_COMPLETED = "evaluation.completed"
    EVALUATION_FAILED = "evaluation.failed"

    # ── Reviewer ───────────────────────────────────────────────────────────
    REVIEW_STARTED = "review.started"
    REVIEW_APPROVED = "review.approved"
    REVIEW_REJECTED = "review.rejected"
    REVIEW_WARNING = "review.warning"

    # ── Model Registry ─────────────────────────────────────────────────────
    MODEL_REGISTERED = "model.registered"
    MODEL_VERSION_CREATED = "model.version_created"
    MODEL_STAGE_CHANGED = "model.stage_changed"
    MODEL_PROMOTED = "model.promoted"
    MODEL_DEMOTED = "model.demoted"
    MODEL_ARCHIVED = "model.archived"

    # ── Deployment ─────────────────────────────────────────────────────────
    DEPLOYMENT_CREATED = "deployment.created"
    DEPLOYMENT_QUEUED = "deployment.queued"
    DEPLOYMENT_BUILDING = "deployment.building"
    DEPLOYMENT_IMAGE_BUILT = "deployment.image_built"
    DEPLOYMENT_PUSHING = "deployment.pushing"
    DEPLOYMENT_STARTING = "deployment.starting"
    DEPLOYMENT_HEALTH_CHECK = "deployment.health_check"
    DEPLOYMENT_READY = "deployment.ready"
    DEPLOYMENT_SCALING = "deployment.scaling"
    DEPLOYMENT_STOPPING = "deployment.stopping"
    DEPLOYMENT_STOPPED = "deployment.stopped"
    DEPLOYMENT_FAILED = "deployment.failed"
    DEPLOYMENT_ROLLBACK = "deployment.rollback"
    DEPLOYMENT_ROLLED_BACK = "deployment.rolled_back"

    # ── Monitoring ─────────────────────────────────────────────────────────
    MONITORING_STARTED = "monitoring.started"
    MONITORING_METRIC_UPDATED = "monitoring.metric_updated"
    MONITORING_DRIFT_CHECKED = "monitoring.drift_checked"
    DRIFT_DETECTED = "drift.detected"
    DRIFT_RESOLVED = "drift.resolved"
    PERFORMANCE_DEGRADED = "performance.degraded"
    PERFORMANCE_RECOVERED = "performance.recovered"

    # ── Notifications & Alerts ─────────────────────────────────────────────
    NOTIFICATION_CREATED = "notification.created"
    NOTIFICATION_READ = "notification.read"
    NOTIFICATION_DISMISSED = "notification.dismissed"
    ALERT_CREATED = "alert.created"
    ALERT_ACKNOWLEDGED = "alert.acknowledged"
    ALERT_RESOLVED = "alert.resolved"

    # ── Project ────────────────────────────────────────────────────────────
    PROJECT_CREATED = "project.created"
    PROJECT_UPDATED = "project.updated"
    PROJECT_DELETED = "project.deleted"
    PROJECT_ARCHIVED = "project.archived"

    # ── System ─────────────────────────────────────────────────────────────
    SYSTEM_HEALTH_DEGRADED = "system.health_degraded"
    SYSTEM_HEALTH_RECOVERED = "system.health_recovered"

    # ── Audit ──────────────────────────────────────────────────────────────
    USER_LOGIN = "user.login"
    USER_LOGOUT = "user.logout"
    RBAC_CHANGED = "rbac.changed"
    API_KEY_CREATED = "api_key.created"
    SETTINGS_CHANGED = "settings.changed"

    @classmethod
    def all_types(cls) -> list[str]:
        return [v for k, v in vars(cls).items() if not k.startswith("_") and isinstance(v, str)]

    @classmethod
    def is_valid(cls, event_type: str) -> bool:
        return event_type in cls.all_types()
