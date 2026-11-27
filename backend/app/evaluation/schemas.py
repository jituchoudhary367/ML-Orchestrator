"""Pydantic schemas for the Phase 3 Evaluation Engine."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.evaluation.types import (
    CaseCategory,
    CaseResultStatus,
    DifficultyLevel,
    EvaluatorType,
    GateDecision,
    RegressionStatus,
    RunStatus,
)


class EvaluationCaseCreate(BaseModel):
    name: str = Field(..., max_length=128)
    category: CaseCategory = Field(default=CaseCategory.GOLDEN)
    target_type: str = Field(default="agent", description="agent, workflow, or component")
    target_id: str = Field(..., description="Agent ID (e.g. analyst) or 'full_workflow'")
    difficulty: DifficultyLevel = Field(default=DifficultyLevel.MEDIUM)
    scenario_description: str
    input_configuration: Dict[str, Any] = Field(default_factory=dict)
    expected_constraints: Dict[str, Any] = Field(default_factory=dict)
    grounding_requirements: Dict[str, Any] = Field(default_factory=dict)
    evaluator_configs: List[Dict[str, Any]] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list)


class EvaluationCaseResponse(EvaluationCaseCreate):
    id: str
    dataset_id: str
    is_active: bool
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class EvaluationDatasetCreate(BaseModel):
    name: str = Field(..., max_length=128)
    version: str = Field(default="1.0.0")
    description: Optional[str] = None
    dataset_metadata: Dict[str, Any] = Field(default_factory=dict)


class EvaluationDatasetResponse(EvaluationDatasetCreate):
    id: str
    is_active: bool
    created_at: datetime
    updated_at: Optional[datetime] = None
    cases: Optional[List[EvaluationCaseResponse]] = None

    class Config:
        from_attributes = True


class EvaluatorScoreResult(BaseModel):
    evaluator_name: str
    evaluator_type: EvaluatorType
    passed: bool
    score: float = Field(ge=0.0, le=1.0)
    weight: float = Field(default=1.0, ge=0.0)
    metrics: Dict[str, Any] = Field(default_factory=dict)
    details: Dict[str, Any] = Field(default_factory=dict)
    failure_message: Optional[str] = None


class CaseEvaluationSummary(BaseModel):
    case_id: str
    case_name: str
    target_id: str
    status: CaseResultStatus
    overall_score: float
    duration_ms: float
    evaluator_results: List[EvaluatorScoreResult] = Field(default_factory=list)
    failure_reason: Optional[str] = None
    execution_metadata: Dict[str, Any] = Field(default_factory=dict)


class EvaluationRunCreate(BaseModel):
    run_name: str
    dataset_id: Optional[str] = None
    case_ids: Optional[List[str]] = None
    target_id: Optional[str] = None  # If set, filter cases for this target
    categories: Optional[List[CaseCategory]] = None
    run_type: str = "suite"
    run_config: Dict[str, Any] = Field(default_factory=dict)
    run_metadata: Dict[str, Any] = Field(default_factory=dict)


class EvaluationRunResponse(BaseModel):
    id: str
    run_name: str
    run_type: str
    status: RunStatus
    target_type: str
    dataset_id: Optional[str] = None
    total_cases: int
    passed_cases: int
    failed_cases: int
    error_cases: int
    overall_score: float
    aggregated_metrics: Dict[str, Any]
    run_config: Dict[str, Any]
    run_metadata: Dict[str, Any]
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime
    case_results: Optional[List[CaseEvaluationSummary]] = None

    class Config:
        from_attributes = True


class BaselineCreate(BaseModel):
    name: str = Field(..., max_length=128)
    version: str = Field(default="1.0.0")
    run_id: str
    description: Optional[str] = None
    tolerance_thresholds: Dict[str, float] = Field(default_factory=dict)


class BaselineResponse(BaseModel):
    id: str
    name: str
    version: str
    description: Optional[str] = None
    run_id: str
    dataset_id: Optional[str] = None
    is_active: bool
    baseline_metrics: Dict[str, Any]
    tolerance_thresholds: Dict[str, float]
    created_at: datetime
    created_by: Optional[str] = None

    class Config:
        from_attributes = True


class MetricComparison(BaseModel):
    metric_name: str
    baseline_value: float
    current_value: float
    delta: float
    delta_pct: float
    status: RegressionStatus
    allowed_tolerance: float


class RegressionReport(BaseModel):
    run_id: str
    baseline_id: str
    overall_status: RegressionStatus
    regressed_metrics_count: int
    metric_comparisons: List[MetricComparison]
    summary: str


class QualityGateCreate(BaseModel):
    name: str = Field(..., max_length=128)
    description: Optional[str] = None
    rules: List[Dict[str, Any]] = Field(default_factory=list)
    blocking_evaluators: List[str] = Field(default_factory=list)
    regression_tolerance: float = Field(default=0.02)


class QualityGateResponse(QualityGateCreate):
    id: str
    is_active: bool
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class GateRuleResult(BaseModel):
    rule_name: str
    metric: str
    operator: str
    threshold: Any
    actual_value: Any
    passed: bool
    severity: str = "blocking"


class QualityGateEvaluationResult(BaseModel):
    gate_id: str
    run_id: str
    baseline_id: Optional[str] = None
    decision: GateDecision
    overall_passed: bool
    rule_results: List[GateRuleResult]
    violations: List[str]
    warnings: List[str]
    created_at: datetime = Field(default_factory=datetime.utcnow)
