"""
MLState — extended with reviewer fields for Phase 2.
"""
from typing import Any

from pydantic import BaseModel, Field


class MLState(BaseModel):
    """Shared pipeline state passed between all agents."""

    # ── Project identifiers ────────────────────────────────────────────────
    project_id: str
    user_id: str | None = None
    dataset_id: str | None = None
    dataset_path: str
    objective: str
    workflow_id: str | None = None
    trace_id: str | None = None

    # ── Problem context ────────────────────────────────────────────────────
    problem_type: str | None = None
    target_column: str | None = None

    # ── Execution plan ─────────────────────────────────────────────────────
    execution_plan: list[str] = Field(default_factory=list)
    retrain_from_stage: str | None = None

    # ── Adaptive Data Engine (Phase 3) ─────────────────────────────────────
    # Serialised DataExecutionContext summary dict — set by executor before
    # any agent runs.  Agents read engine/mode from here instead of deciding
    # individually how to load data.
    data_execution_context: dict[str, Any] | None = None

    # ── Research suggestions (Phase 2) ─────────────────────────────────────
    research_suggestions: list[dict[str, Any]] = Field(default_factory=list)

    # ── Stage 3: Data Analysis ─────────────────────────────────────────────
    analysis_result: dict[str, Any] = Field(default_factory=dict)

    # ── Stage 4: Data Cleaning ─────────────────────────────────────────────
    cleaned_dataset_path: str | None = None
    cleaning_summary: dict[str, Any] = Field(default_factory=dict)

    # ── Stage 5: Feature Engineering ───────────────────────────────────────
    feature_set_path: str | None = None
    new_features: list[str] = Field(default_factory=list)
    selected_features: list[str] = Field(default_factory=list)

    # ── Stage 6: Model Selection ───────────────────────────────────────────
    candidate_models: list[dict[str, Any]] = Field(default_factory=list)

    # ── Stage 7: Training ─────────────────────────────────────────────────
    training_results: dict[str, Any] = Field(default_factory=dict)
    best_model_id: str | None = None
    best_model_name: str | None = None
    best_model_path: str | None = None
    best_model_score: float | None = None
    mlflow_experiment_id: str | None = None
    preprocessor_path: str | None = None

    # ── Stage 8: Evaluation ────────────────────────────────────────────────
    evaluation_report: dict[str, Any] = Field(default_factory=dict)
    feature_importances: list[dict[str, Any]] = Field(default_factory=list)
    plain_english_summary: str | None = None

    # ── Phase 2: Reviewer Agent ────────────────────────────────────────────
    reviewer_pre_decision: str | None = None   # approved | blocked | override
    reviewer_pre_reason: str | None = None
    reviewer_post_decision: str | None = None
    reviewer_post_reason: str | None = None

    # ── Stage 9: Deployment ────────────────────────────────────────────────
    deployment_url: str | None = None
    docker_image: str | None = None
    deployment_status: str | None = None

    # ── Stage 10: Monitoring ───────────────────────────────────────────────
    monitoring_report: dict[str, Any] = Field(default_factory=dict)
    retrain_recommended: bool = False
    retrain_reason: str | None = None

    # ── Pipeline metadata ──────────────────────────────────────────────────
    status: str = "pending"   # pending | running | completed | failed | blocked
    current_stage: str | None = None
    error_log: list[str] = Field(default_factory=list)

    # ── Per-agent raw outputs (for UI) ─────────────────────────────────────
    agent_outputs: dict[str, Any] = Field(default_factory=dict)

    def log_error(self, stage: str, error: str):
        self.error_log.append(f"[{stage}] {error}")
