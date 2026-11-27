"""
Standardized Agent Execution Contracts for all 11 specialized agents.

Every agent execution is governed by a declarative contract specifying:
- Agent identifier and semantic version
- Input and output Pydantic schemas
- Required input state fields and readable/writable state fields
- Allowed tools and explicitly restricted operations
- Required output fields and deterministic validation rules
- Execution budgets, retry policy, and failure escalation behavior
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.evidence.types import GroundingPolicyLevel
from app.harness.types import FailureCategory


class BudgetLimits(BaseModel):
    """Configurable execution limits at agent or workflow level."""

    max_duration_seconds: float = Field(default=300.0, gt=0)
    max_llm_calls: int = Field(default=5, ge=0)
    max_tokens: int = Field(default=16_000, ge=0)
    max_tool_calls: int = Field(default=50, ge=0)
    max_retries: int = Field(default=3, ge=0)
    max_context_bytes: int = Field(default=512_000, gt=0)
    max_memory_mb: float | None = Field(default=None, gt=0)


class RetryPolicy(BaseModel):
    """Retry, self-healing, and escalation rules per agent."""

    max_retries: int = Field(default=3, ge=0)
    allow_self_heal: bool = True
    retryable_failures: list[FailureCategory] = Field(
        default_factory=lambda: [
            FailureCategory.TOOL_FAILURE,
            FailureCategory.LLM_FAILURE,
            FailureCategory.TIMEOUT,
            FailureCategory.INFRASTRUCTURE_FAILURE,
        ]
    )
    escalate_on: list[FailureCategory] = Field(
        default_factory=lambda: [
            FailureCategory.POLICY_VIOLATION,
            FailureCategory.STATE_VALIDATION_FAILURE,
            FailureCategory.NON_RECOVERABLE_FAILURE,
        ]
    )
    fallback_mode: str | None = None


# ── Agent Input Schemas ──────────────────────────────────────────────────────

class BaseAgentInput(BaseModel):
    project_id: str = Field(..., min_length=1)
    user_id: str | None = None


class PlannerInput(BaseAgentInput):
    objective: str = Field(..., min_length=1)
    dataset_path: str = Field(..., min_length=1)
    retrain_from_stage: str | None = None


class AnalystInput(BaseAgentInput):
    dataset_path: str = Field(..., min_length=1)
    objective: str = Field(..., min_length=1)
    data_execution_context: dict[str, Any] | None = None


class CleanerInput(BaseAgentInput):
    dataset_path: str = Field(..., min_length=1)
    analysis_result: dict[str, Any] = Field(..., min_length=1)
    target_column: str | None = None
    data_execution_context: dict[str, Any] | None = None


class FeatureEngineerInput(BaseAgentInput):
    cleaned_dataset_path: str = Field(..., min_length=1)
    target_column: str | None = None
    data_execution_context: dict[str, Any] | None = None


class ModelSelectorInput(BaseAgentInput):
    problem_type: str | None = None
    feature_set_path: str | None = None


class TrainerInput(BaseAgentInput):
    feature_set_path: str | None = None
    cleaned_dataset_path: str | None = None
    target_column: str = Field(..., min_length=1)
    problem_type: str | None = None
    candidate_models: list[dict[str, Any]] = Field(default_factory=list)


class EvaluatorInput(BaseAgentInput):
    best_model_path: str = Field(..., min_length=1)
    best_model_name: str | None = None
    problem_type: str | None = None
    selected_features: list[str] = Field(default_factory=list)


class ReviewerPreInput(BaseAgentInput):
    evaluation_report: dict[str, Any] = Field(..., min_length=1)
    best_model_score: float | None = None
    problem_type: str | None = None


class ReviewerPostInput(BaseAgentInput):
    deployment_url: str | None = None


class ReviewerInput(BaseAgentInput):
    checkpoint: Literal["pre_deploy", "post_deploy"] = "pre_deploy"
    evaluation_report: dict[str, Any] = Field(default_factory=dict)
    best_model_score: float | None = None
    problem_type: str | None = None
    deployment_url: str | None = None


class DeployerInput(BaseAgentInput):
    best_model_path: str = Field(..., min_length=1)
    selected_features: list[str] = Field(default_factory=list)
    problem_type: str | None = None
    preprocessor_path: str | None = None


class MonitorInput(BaseAgentInput):
    feature_set_path: str | None = None
    cleaned_dataset_path: str | None = None
    target_column: str | None = None
    best_model_path: str | None = None
    best_model_score: float | None = None


class SelfHealerInput(BaseAgentInput):
    stage_name: str = Field(..., min_length=1)
    error: str = Field(..., min_length=1)
    problem_type: str | None = None
    dataset_path: str | None = None


# ── Agent Output Schemas ─────────────────────────────────────────────────────

class BaseAgentOutput(BaseModel):
    claims: list[dict[str, Any]] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)

    model_config = {"extra": "allow"}


class PlannerOutput(BaseAgentOutput):
    objective: str
    problem_type: Literal["classification", "regression", "timeseries"]
    execution_plan: list[str] = Field(..., min_length=1)
    llm_used: bool


class AnalystOutput(BaseAgentOutput):
    rows: int = Field(..., ge=0)
    columns: int = Field(..., ge=1)
    overall_missing_percentage: float = Field(..., ge=0.0, le=100.0)
    target_column: str | None = None
    numerical_columns: list[str]
    categorical_columns: list[str]
    recommendations: list[str]
    engine_used: str = "pandas"


class CleanerOutput(BaseAgentOutput):
    cleaned_dataset_path: str = Field(..., min_length=1)
    final_shape: dict[str, int]
    steps_applied: int = Field(..., ge=0)
    summary: dict[str, Any]


class FeatureEngineerOutput(BaseAgentOutput):
    feature_set_path: str = Field(..., min_length=1)
    new_features_created: list[str]
    selected_features: list[str]
    total_features: int = Field(..., ge=1)


class ModelSelectorOutput(BaseAgentOutput):
    problem_type: str
    dataset_size: int = Field(..., ge=0)
    candidates: list[dict[str, Any]] = Field(..., min_length=1)
    rationale: str


class TrainerOutput(BaseAgentOutput):
    leaderboard: list[dict[str, Any]] = Field(..., min_length=1)
    winner: str = Field(..., min_length=1)
    winner_score: float
    metric: str = Field(..., min_length=1)
    model_path: str = Field(..., min_length=1)


class EvaluatorOutput(BaseAgentOutput):
    model_name: str | None = None
    primary_metric_name: str = Field(..., min_length=1)
    primary_metric_value: float
    metrics: dict[str, Any] = Field(..., min_length=1)
    top_features: list[dict[str, Any]]
    plain_english_summary: str = Field(..., min_length=1)


class ReviewerOutput(BaseAgentOutput):
    decision: Literal["approved", "blocked", "override"]
    reason: str = Field(..., min_length=1)
    gates_checked: list[str] | None = None
    score: float | None = None


class DeployerOutput(BaseAgentOutput):
    deploy_url: str | None = None
    docker_image: str | None = None
    deployment_status: Literal["running", "failed", "docker_unavailable", "not_started"]
    server_code_path: str = Field(..., min_length=1)
    dockerfile_path: str = Field(..., min_length=1)


class MonitorOutput(BaseAgentOutput):
    drift_detected: bool
    drift_score: float = Field(..., ge=0.0)
    drift_threshold: float = Field(..., ge=0.0)
    feature_drifts: dict[str, float]
    retrain_recommended: bool
    retrain_reason: str | None = None


class SelfHealerOutput(BaseAgentOutput):
    cause: str = Field(..., min_length=1)
    fix_id: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    auto_fixable: bool
    source: Literal["rule_based", "llm", "fallback"]


# ── Contract Model ───────────────────────────────────────────────────────────

class AgentContract(BaseModel):
    """Execution contract and runtime policy for a single agent."""

    agent_id: str
    canonical_agent_id: str
    version: str = "1.0.0"
    description: str
    input_schema: type[BaseModel]
    output_schema: type[BaseModel]
    required_state_fields: list[str] = Field(default_factory=list)
    readable_state_fields: list[str] = Field(default_factory=list)
    writable_state_fields: list[str] = Field(default_factory=list)
    allowed_tools: list[str] = Field(default_factory=list)
    restricted_operations: list[str] = Field(default_factory=list)
    required_output_fields: list[str] = Field(default_factory=list)
    validation_rules: list[str] = Field(default_factory=list)
    budgets: BudgetLimits = Field(default_factory=BudgetLimits)
    retry_policy: RetryPolicy = Field(default_factory=RetryPolicy)
    escalation_behavior: Literal["pause_for_review", "fail_workflow", "fallback"] = "fail_workflow"
    requires_evidence: bool = True

    model_config = {"arbitrary_types_allowed": True}


# Shared base fields any stage may read for identification
_BASE_READABLE = ["project_id", "user_id", "dataset_id", "dataset_path", "objective", "status", "current_stage"]

_ALL_RESTRICTED_SHELL_AND_IO = ["shell_exec", "arbitrary_file_write", "arbitrary_network_call"]


def _build_default_contracts() -> dict[str, AgentContract]:
    contracts = {
        "planner": AgentContract(
            agent_id="planner",
            canonical_agent_id="planner",
            version="1.0.0",
            description="Determines ML problem type and execution plan from natural-language objective.",
            input_schema=PlannerInput,
            output_schema=PlannerOutput,
            required_state_fields=["project_id", "objective", "dataset_path"],
            readable_state_fields=[*_BASE_READABLE, "retrain_from_stage", "research_suggestions"],
            writable_state_fields=["problem_type", "execution_plan", "research_suggestions"],
            allowed_tools=["llm_complete_json", "knowledge_search"],
            restricted_operations=[*_ALL_RESTRICTED_SHELL_AND_IO, "docker_build", "docker_run", "artifact_write_csv", "artifact_write_joblib", "http_health_check", "db_persist_model"],
            required_output_fields=["objective", "problem_type", "execution_plan", "llm_used"],
            validation_rules=["problem_type_valid", "execution_plan_non_empty", "llm_claim_grounded"],
            budgets=BudgetLimits(max_duration_seconds=60.0, max_llm_calls=3, max_tokens=4096, max_tool_calls=10, max_retries=2, max_context_bytes=131_072),
            retry_policy=RetryPolicy(max_retries=2, allow_self_heal=True, fallback_mode="keyword_heuristics"),
            escalation_behavior="fallback",
            requires_evidence=True,
        ),
        "analyst": AgentContract(
            agent_id="analyst",
            canonical_agent_id="analyst",
            version="1.0.0",
            description="Profiles dataset schema, missing values, target column, outliers, and correlations.",
            input_schema=AnalystInput,
            output_schema=AnalystOutput,
            required_state_fields=["project_id", "dataset_path", "objective"],
            readable_state_fields=[*_BASE_READABLE, "problem_type", "data_execution_context", "analysis_result"],
            writable_state_fields=["target_column", "analysis_result"],
            allowed_tools=["data_read", "storage_download"],
            restricted_operations=[*_ALL_RESTRICTED_SHELL_AND_IO, "docker_build", "docker_run", "artifact_write_csv", "artifact_write_joblib", "http_health_check", "mlflow_log_run"],
            required_output_fields=["rows", "columns", "overall_missing_percentage", "numerical_columns", "categorical_columns", "recommendations"],
            validation_rules=["dataset_exists", "positive_column_count", "missing_pct_bounded"],
            budgets=BudgetLimits(max_duration_seconds=180.0, max_llm_calls=1, max_tokens=4096, max_tool_calls=15, max_retries=3, max_context_bytes=262_144),
            retry_policy=RetryPolicy(max_retries=3, allow_self_heal=True),
            escalation_behavior="pause_for_review",
            requires_evidence=True,
        ),
        "cleaner": AgentContract(
            agent_id="cleaner",
            canonical_agent_id="cleaner",
            version="1.0.0",
            description="Cleans, deduplicates, imputes, encodes, and scales dataset; saves preprocessor artifact.",
            input_schema=CleanerInput,
            output_schema=CleanerOutput,
            required_state_fields=["project_id", "dataset_path", "analysis_result"],
            readable_state_fields=[*_BASE_READABLE, "problem_type", "target_column", "analysis_result", "cleaning_summary", "data_execution_context"],
            writable_state_fields=["cleaned_dataset_path", "preprocessor_path", "cleaning_summary", "target_column"],
            allowed_tools=["storage_download", "data_read", "artifact_write_csv", "artifact_write_joblib", "storage_upload"],
            restricted_operations=[*_ALL_RESTRICTED_SHELL_AND_IO, "docker_build", "docker_run", "http_health_check", "mlflow_log_run"],
            required_output_fields=["cleaned_dataset_path", "final_shape", "steps_applied", "summary"],
            validation_rules=["cleaned_dataset_artifact_exists", "preprocessor_artifact_exists", "non_empty_final_shape"],
            budgets=BudgetLimits(max_duration_seconds=300.0, max_llm_calls=0, max_tokens=0, max_tool_calls=25, max_retries=3, max_context_bytes=524_288),
            retry_policy=RetryPolicy(max_retries=3, allow_self_heal=True),
            escalation_behavior="pause_for_review",
            requires_evidence=True,
        ),
        "feature_engineer": AgentContract(
            agent_id="feature_engineer",
            canonical_agent_id="feature_engineer",
            version="1.0.0",
            description="Extracts datetime, interaction, and aggregation features and selects signal features.",
            input_schema=FeatureEngineerInput,
            output_schema=FeatureEngineerOutput,
            required_state_fields=["project_id", "cleaned_dataset_path"],
            readable_state_fields=[*_BASE_READABLE, "target_column", "cleaned_dataset_path", "feature_set_path", "data_execution_context"],
            writable_state_fields=["feature_set_path", "new_features", "selected_features"],
            allowed_tools=["storage_download", "data_read", "artifact_write_csv", "storage_upload"],
            restricted_operations=[*_ALL_RESTRICTED_SHELL_AND_IO, "docker_build", "docker_run", "http_health_check", "mlflow_log_run"],
            required_output_fields=["feature_set_path", "new_features_created", "selected_features", "total_features"],
            validation_rules=["feature_set_artifact_exists", "total_features_positive"],
            budgets=BudgetLimits(max_duration_seconds=300.0, max_llm_calls=0, max_tokens=0, max_tool_calls=20, max_retries=3, max_context_bytes=524_288),
            retry_policy=RetryPolicy(max_retries=3, allow_self_heal=True, fallback_mode="skip_feature_eng"),
            escalation_behavior="pause_for_review",
            requires_evidence=True,
        ),
        "model_selector": AgentContract(
            agent_id="model_selector",
            canonical_agent_id="model_selector",
            version="1.0.0",
            description="Selects candidate ML model architectures based on problem type and dataset size.",
            input_schema=ModelSelectorInput,
            output_schema=ModelSelectorOutput,
            required_state_fields=["project_id"],
            readable_state_fields=[*_BASE_READABLE, "problem_type", "feature_set_path"],
            writable_state_fields=["candidate_models"],
            allowed_tools=["data_inspect_rows", "data_read"],
            restricted_operations=[*_ALL_RESTRICTED_SHELL_AND_IO, "docker_build", "docker_run", "artifact_write_csv", "artifact_write_joblib", "http_health_check"],
            required_output_fields=["problem_type", "dataset_size", "candidates", "rationale"],
            validation_rules=["candidates_non_empty"],
            budgets=BudgetLimits(max_duration_seconds=60.0, max_llm_calls=1, max_tokens=2048, max_tool_calls=10, max_retries=2, max_context_bytes=131_072),
            retry_policy=RetryPolicy(max_retries=2, allow_self_heal=True),
            escalation_behavior="fail_workflow",
            requires_evidence=True,
        ),
        "trainer": AgentContract(
            agent_id="trainer",
            canonical_agent_id="trainer",
            version="1.0.0",
            description="Trains candidate models with cross-validation, logs to MLflow, persists best model.",
            input_schema=TrainerInput,
            output_schema=TrainerOutput,
            required_state_fields=["project_id", "target_column"],
            readable_state_fields=[*_BASE_READABLE, "problem_type", "target_column", "feature_set_path", "cleaned_dataset_path", "candidate_models"],
            writable_state_fields=["training_results", "best_model_id", "best_model_name", "best_model_path", "best_model_score", "mlflow_experiment_id", "selected_features"],
            allowed_tools=["storage_download", "data_read", "mlflow_log_run", "artifact_write_joblib", "storage_upload", "db_persist_experiment", "db_persist_model"],
            restricted_operations=[*_ALL_RESTRICTED_SHELL_AND_IO, "docker_build", "docker_run", "http_health_check"],
            required_output_fields=["leaderboard", "winner", "winner_score", "metric", "model_path"],
            validation_rules=["best_model_artifact_exists", "test_data_artifact_exists", "winner_in_training_results", "finite_winner_score"],
            budgets=BudgetLimits(max_duration_seconds=900.0, max_llm_calls=0, max_tokens=0, max_tool_calls=50, max_retries=3, max_context_bytes=524_288),
            retry_policy=RetryPolicy(max_retries=3, allow_self_heal=True),
            escalation_behavior="pause_for_review",
            requires_evidence=True,
        ),
        "evaluator": AgentContract(
            agent_id="evaluator",
            canonical_agent_id="evaluator",
            version="1.0.0",
            description="Evaluates champion model on held-out test set and computes feature importances.",
            input_schema=EvaluatorInput,
            output_schema=EvaluatorOutput,
            required_state_fields=["project_id", "best_model_path"],
            readable_state_fields=[*_BASE_READABLE, "problem_type", "best_model_id", "best_model_name", "best_model_path", "selected_features"],
            writable_state_fields=["evaluation_report", "feature_importances", "plain_english_summary"],
            allowed_tools=["storage_download", "artifact_load_joblib", "db_update_model"],
            restricted_operations=[*_ALL_RESTRICTED_SHELL_AND_IO, "docker_build", "docker_run", "http_health_check", "artifact_write_csv"],
            required_output_fields=["primary_metric_name", "primary_metric_value", "metrics", "top_features", "plain_english_summary"],
            validation_rules=["model_artifact_exists", "metrics_non_empty", "finite_primary_metric"],
            budgets=BudgetLimits(max_duration_seconds=300.0, max_llm_calls=1, max_tokens=4096, max_tool_calls=20, max_retries=3, max_context_bytes=524_288),
            retry_policy=RetryPolicy(max_retries=3, allow_self_heal=True),
            escalation_behavior="fail_workflow",
            requires_evidence=True,
        ),
        "reviewer": AgentContract(
            agent_id="reviewer",
            canonical_agent_id="reviewer",
            version="1.0.0",
            description="Enforces pre-deployment quality gates and post-deployment endpoint health checks.",
            input_schema=ReviewerInput,
            output_schema=ReviewerOutput,
            required_state_fields=["project_id"],
            readable_state_fields=[*_BASE_READABLE, "problem_type", "evaluation_report", "best_model_score", "best_model_path", "best_model_name", "deployment_url"],
            writable_state_fields=["reviewer_pre_decision", "reviewer_pre_reason", "reviewer_post_decision", "reviewer_post_reason", "status"],
            allowed_tools=["http_health_check"],
            restricted_operations=[*_ALL_RESTRICTED_SHELL_AND_IO, "docker_build", "docker_run", "artifact_write_csv", "artifact_write_joblib", "mlflow_log_run"],
            required_output_fields=["decision", "reason"],
            validation_rules=["decision_valid", "status_consistent_with_decision"],
            budgets=BudgetLimits(max_duration_seconds=60.0, max_llm_calls=0, max_tokens=0, max_tool_calls=5, max_retries=1, max_context_bytes=262_144),
            retry_policy=RetryPolicy(max_retries=1, allow_self_heal=False),
            escalation_behavior="pause_for_review",
            requires_evidence=True,
        ),
        "reviewer_pre": AgentContract(
            agent_id="reviewer_pre",
            canonical_agent_id="reviewer",
            version="1.0.0",
            description="Pre-deployment quality and leakage gate checkpoint.",
            input_schema=ReviewerPreInput,
            output_schema=ReviewerOutput,
            required_state_fields=["project_id", "evaluation_report"],
            readable_state_fields=[*_BASE_READABLE, "problem_type", "evaluation_report", "best_model_score", "best_model_path", "best_model_name"],
            writable_state_fields=["reviewer_pre_decision", "reviewer_pre_reason", "status"],
            allowed_tools=[],
            restricted_operations=[*_ALL_RESTRICTED_SHELL_AND_IO, "docker_build", "docker_run", "http_health_check", "artifact_write_csv", "artifact_write_joblib"],
            required_output_fields=["decision", "reason", "gates_checked"],
            validation_rules=["decision_valid", "gates_checked_non_empty", "status_consistent_with_decision"],
            budgets=BudgetLimits(max_duration_seconds=30.0, max_llm_calls=0, max_tokens=0, max_tool_calls=0, max_retries=0, max_context_bytes=262_144),
            retry_policy=RetryPolicy(max_retries=0, allow_self_heal=False),
            escalation_behavior="pause_for_review",
            requires_evidence=True,
        ),
        "reviewer_post": AgentContract(
            agent_id="reviewer_post",
            canonical_agent_id="reviewer",
            version="1.0.0",
            description="Post-deployment endpoint reachability and latency gate checkpoint.",
            input_schema=ReviewerPostInput,
            output_schema=ReviewerOutput,
            required_state_fields=["project_id"],
            readable_state_fields=[*_BASE_READABLE, "deployment_url", "deployment_status"],
            writable_state_fields=["reviewer_post_decision", "reviewer_post_reason"],
            allowed_tools=["http_health_check"],
            restricted_operations=[*_ALL_RESTRICTED_SHELL_AND_IO, "docker_build", "docker_run", "artifact_write_csv", "artifact_write_joblib"],
            required_output_fields=["decision", "reason"],
            validation_rules=["decision_valid"],
            budgets=BudgetLimits(max_duration_seconds=45.0, max_llm_calls=0, max_tokens=0, max_tool_calls=5, max_retries=1, max_context_bytes=131_072),
            retry_policy=RetryPolicy(max_retries=1, allow_self_heal=False),
            escalation_behavior="pause_for_review",
            requires_evidence=True,
        ),
        "deployer": AgentContract(
            agent_id="deployer",
            canonical_agent_id="deployer",
            version="1.0.0",
            description="Generates FastAPI inference server, Dockerfile, and builds/runs local container.",
            input_schema=DeployerInput,
            output_schema=DeployerOutput,
            required_state_fields=["project_id", "best_model_path"],
            readable_state_fields=[*_BASE_READABLE, "problem_type", "best_model_id", "best_model_path", "selected_features", "preprocessor_path"],
            writable_state_fields=["deployment_url", "docker_image", "deployment_status"],
            allowed_tools=["artifact_write_text", "artifact_copy", "docker_build", "docker_run", "db_update_model"],
            restricted_operations=[*_ALL_RESTRICTED_SHELL_AND_IO, "arbitrary_subprocess", "data_read", "mlflow_log_run"],
            required_output_fields=["deployment_status", "server_code_path", "dockerfile_path"],
            validation_rules=["deployment_files_exist", "deployment_status_grounded"],
            budgets=BudgetLimits(max_duration_seconds=300.0, max_llm_calls=0, max_tokens=0, max_tool_calls=20, max_retries=2, max_context_bytes=262_144),
            retry_policy=RetryPolicy(max_retries=2, allow_self_heal=True),
            escalation_behavior="fail_workflow",
            requires_evidence=True,
        ),
        "monitor": AgentContract(
            agent_id="monitor",
            canonical_agent_id="monitor",
            version="1.0.0",
            description="Computes feature drift (KS-test) and performance drop vs baseline.",
            input_schema=MonitorInput,
            output_schema=MonitorOutput,
            required_state_fields=["project_id"],
            readable_state_fields=[*_BASE_READABLE, "feature_set_path", "cleaned_dataset_path", "target_column", "best_model_path", "best_model_score"],
            writable_state_fields=["monitoring_report", "retrain_recommended", "retrain_reason"],
            allowed_tools=["data_read", "artifact_load_joblib"],
            restricted_operations=[*_ALL_RESTRICTED_SHELL_AND_IO, "docker_build", "docker_run", "artifact_write_csv", "artifact_write_joblib", "http_health_check"],
            required_output_fields=["drift_detected", "drift_score", "drift_threshold", "feature_drifts", "retrain_recommended"],
            validation_rules=["finite_drift_score"],
            budgets=BudgetLimits(max_duration_seconds=180.0, max_llm_calls=0, max_tokens=0, max_tool_calls=15, max_retries=2, max_context_bytes=262_144),
            retry_policy=RetryPolicy(max_retries=2, allow_self_heal=True),
            escalation_behavior="fail_workflow",
            requires_evidence=True,
        ),
        "self_healer": AgentContract(
            agent_id="self_healer",
            canonical_agent_id="self_healer",
            version="1.0.0",
            description="Diagnoses stage failures using safe pattern catalog / LLM and applies bounded repairs.",
            input_schema=SelfHealerInput,
            output_schema=SelfHealerOutput,
            required_state_fields=["project_id"],
            readable_state_fields=[*_BASE_READABLE, "problem_type", "data_execution_context", "cleaning_summary", "candidate_models", "analysis_result", "cleaned_dataset_path", "feature_set_path"],
            writable_state_fields=["cleaning_summary", "candidate_models", "analysis_result", "cleaned_dataset_path", "feature_set_path", "new_features", "data_execution_context"],
            allowed_tools=["llm_complete_json"],
            restricted_operations=[*_ALL_RESTRICTED_SHELL_AND_IO, "docker_build", "docker_run", "http_health_check", "artifact_write_csv", "artifact_write_joblib", "arbitrary_code_execution"],
            required_output_fields=["cause", "fix_id", "description", "auto_fixable", "source"],
            validation_rules=["fix_id_in_allowed_catalog", "manual_review_not_autofixable"],
            budgets=BudgetLimits(max_duration_seconds=30.0, max_llm_calls=2, max_tokens=2048, max_tool_calls=5, max_retries=0, max_context_bytes=131_072),
            retry_policy=RetryPolicy(max_retries=0, allow_self_heal=False),
            escalation_behavior="pause_for_review",
            requires_evidence=True,
        ),
    }
    return contracts


class ContractRegistry:
    """Central registry of execution contracts for all 11 agents."""

    def __init__(self, overrides: dict[str, AgentContract] | None = None):
        self._contracts = _build_default_contracts()
        if overrides:
            self._contracts.update(overrides)

    def get(self, agent_id: str) -> AgentContract:
        if agent_id not in self._contracts:
            raise KeyError(f"No execution contract registered for agent '{agent_id}'")
        return self._contracts[agent_id]

    def has(self, agent_id: str) -> bool:
        return agent_id in self._contracts

    def list_contracts(self) -> dict[str, AgentContract]:
        return dict(self._contracts)

    def canonical_agents(self) -> list[str]:
        seen: list[str] = []
        for contract in self._contracts.values():
            if contract.canonical_agent_id not in seen:
                seen.append(contract.canonical_agent_id)
        return seen


default_contract_registry = ContractRegistry()
