"""Phase 3 Evaluation Engine package init."""

from app.evaluation.baselines import BaselineManager, RegressionDetector
from app.evaluation.engine import EvaluationEngine
from app.evaluation.evaluators import (
    BaseEvaluator,
    ContractEvaluator,
    EvaluatorRegistry,
    GroundingEvaluator,
    MLQualityEvaluator,
    ReliabilityEvaluator,
    WorkflowEvaluator,
)
from app.evaluation.quality_gates import QualityGateEngine
from app.evaluation.schemas import (
    BaselineCreate,
    BaselineResponse,
    CaseEvaluationSummary,
    EvaluationCaseCreate,
    EvaluationCaseResponse,
    EvaluationRunCreate,
    EvaluationRunResponse,
    QualityGateCreate,
    QualityGateEvaluationResult,
    QualityGateResponse,
    RegressionReport,
)
from app.evaluation.types import (
    CaseCategory,
    CaseResultStatus,
    DifficultyLevel,
    EvaluatorType,
    GateDecision,
    RegressionStatus,
    RunStatus,
)

__all__ = [
    "BaseEvaluator",
    "BaselineCreate",
    "BaselineManager",
    "BaselineResponse",
    "CaseCategory",
    "CaseEvaluationSummary",
    "CaseResultStatus",
    "ContractEvaluator",
    "DifficultyLevel",
    "EvaluationCaseCreate",
    "EvaluationCaseResponse",
    "EvaluationEngine",
    "EvaluationRunCreate",
    "EvaluationRunResponse",
    "EvaluatorRegistry",
    "EvaluatorType",
    "GateDecision",
    "GroundingEvaluator",
    "MLQualityEvaluator",
    "QualityGateCreate",
    "QualityGateEngine",
    "QualityGateEvaluationResult",
    "QualityGateResponse",
    "RegressionDetector",
    "RegressionReport",
    "RegressionStatus",
    "ReliabilityEvaluator",
    "RunStatus",
    "WorkflowEvaluator",
]
