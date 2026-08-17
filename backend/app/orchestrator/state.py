"""
MLState — extended with reviewer fields for Phase 2.
"""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class MLState(BaseModel):
    """Shared pipeline state passed between all agents."""

    # ── Project identifiers ────────────────────────────────────────────────
    project_id: str
    dataset_id: Optional[str] = None
    dataset_path: str
    objective: str

    # ── Problem context ────────────────────────────────────────────────────
    problem_type: Optional[str] = None
    target_column: Optional[str] = None

    # ── Execution plan ─────────────────────────────────────────────────────
    execution_plan: List[str] = Field(default_factory=list)
    retrain_from_stage: Optional[str] = None

    # ── Adaptive Data Engine (Phase 3) ─────────────────────────────────────
    # Serialised DataExecutionContext summary dict — set by executor before
    # any agent runs.  Agents read engine/mode from here instead of deciding
    # individually how to load data.
    data_execution_context: Optional[Dict[str, Any]] = None

    # ── Research suggestions (Phase 2) ─────────────────────────────────────
    research_suggestions: List[Dict[str, Any]] = Field(default_factory=list)

    # ── Stage 3: Data Analysis ─────────────────────────────────────────────
    analysis_result: Dict[str, Any] = Field(default_factory=dict)

    # ── Stage 4: Data Cleaning ─────────────────────────────────────────────
    cleaned_dataset_path: Optional[str] = None
    cleaning_summary: Dict[str, Any] = Field(default_factory=dict)

    # ── Stage 5: Feature Engineering ───────────────────────────────────────
    feature_set_path: Optional[str] = None
    new_features: List[str] = Field(default_factory=list)
    selected_features: List[str] = Field(default_factory=list)

    # ── Stage 6: Model Selection ───────────────────────────────────────────
    candidate_models: List[Dict[str, Any]] = Field(default_factory=list)

    # ── Stage 7: Training ─────────────────────────────────────────────────
    training_results: Dict[str, Any] = Field(default_factory=dict)
    best_model_id: Optional[str] = None
    best_model_name: Optional[str] = None
    best_model_path: Optional[str] = None
    best_model_score: Optional[float] = None
    mlflow_experiment_id: Optional[str] = None
    preprocessor_path: Optional[str] = None

    # ── Stage 8: Evaluation ────────────────────────────────────────────────
    evaluation_report: Dict[str, Any] = Field(default_factory=dict)
    feature_importances: List[Dict[str, Any]] = Field(default_factory=list)
    plain_english_summary: Optional[str] = None

    # ── Phase 2: Reviewer Agent ────────────────────────────────────────────
    reviewer_pre_decision: Optional[str] = None   # approved | blocked | override
    reviewer_pre_reason: Optional[str] = None
    reviewer_post_decision: Optional[str] = None
    reviewer_post_reason: Optional[str] = None

    # ── Stage 9: Deployment ────────────────────────────────────────────────
    deployment_url: Optional[str] = None
    docker_image: Optional[str] = None
    deployment_status: Optional[str] = None

    # ── Stage 10: Monitoring ───────────────────────────────────────────────
    monitoring_report: Dict[str, Any] = Field(default_factory=dict)
    retrain_recommended: bool = False
    retrain_reason: Optional[str] = None

    # ── Pipeline metadata ──────────────────────────────────────────────────
    status: str = "pending"   # pending | running | completed | failed | blocked
    current_stage: Optional[str] = None
    error_log: List[str] = Field(default_factory=list)

    # ── Per-agent raw outputs (for UI) ─────────────────────────────────────
    agent_outputs: Dict[str, Any] = Field(default_factory=dict)

    def log_error(self, stage: str, error: str):
        self.error_log.append(f"[{stage}] {error}")
