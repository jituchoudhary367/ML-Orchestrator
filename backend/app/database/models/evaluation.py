"""SQLAlchemy models for the Phase 3 Evaluation Engine.

Includes tables for:
- evaluation_datasets
- evaluation_cases
- evaluation_runs
- case_results
- evaluator_results
- evaluation_baselines
- quality_gates
- quality_gate_results
"""

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.database.base import Base


class EvaluationDatasetModel(Base):
    """Catalog of versioned evaluation datasets."""

    __tablename__ = "evaluation_datasets"

    id = Column(String(64), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(128), nullable=False, unique=True, index=True)
    version = Column(String(32), nullable=False, default="1.0.0")
    description = Column(Text, nullable=True)
    dataset_metadata = Column(JSON, default=dict)  # tags, source, domain, format
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    cases = relationship("EvaluationCaseModel", back_populates="dataset", cascade="all, delete-orphan")


class EvaluationCaseModel(Base):
    """Specific evaluation scenario and test case definition."""

    __tablename__ = "evaluation_cases"

    id = Column(String(64), primary_key=True, default=lambda: str(uuid.uuid4()))
    dataset_id = Column(String(64), ForeignKey("evaluation_datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(128), nullable=False, index=True)
    category = Column(String(64), nullable=False, index=True)  # golden, regression, adversarial, edge, failure_recovery, grounding, performance
    target_type = Column(String(32), nullable=False, default="agent")  # agent, workflow, component
    target_id = Column(String(64), nullable=False, index=True)  # agent_id or 'full_workflow'
    difficulty = Column(String(32), default="medium")  # easy, medium, hard, extreme
    
    scenario_description = Column(Text, nullable=False)
    input_configuration = Column(JSON, default=dict)  # State snapshot, files, params
    expected_constraints = Column(JSON, default=dict)  # Expected schemas, metric thresholds, required keys
    grounding_requirements = Column(JSON, default=dict)  # Required claims, min verification rate, disallowed claims
    evaluator_configs = Column(JSON, default=list)  # List of evaluator names and configs to execute
    tags = Column(JSON, default=list)  # ['classification', 'missing_values', 'leakage']
    
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    dataset = relationship("EvaluationDatasetModel", back_populates="cases")
    case_results = relationship("CaseResultModel", back_populates="case", cascade="all, delete-orphan")


class EvaluationRunModel(Base):
    """An execution instance of an evaluation suite across cases."""

    __tablename__ = "evaluation_runs"

    id = Column(String(64), primary_key=True, default=lambda: str(uuid.uuid4()))
    run_name = Column(String(128), nullable=False, index=True)
    run_type = Column(String(64), nullable=False, default="suite")  # suite, single_case, regression_test, ci_gate
    status = Column(String(32), nullable=False, default="pending", index=True)  # pending, running, completed, failed, cancelled
    
    target_type = Column(String(32), nullable=False, default="multi")  # agent, workflow, multi
    dataset_id = Column(String(64), ForeignKey("evaluation_datasets.id", ondelete="SET NULL"), nullable=True)
    
    total_cases = Column(Integer, default=0)
    passed_cases = Column(Integer, default=0)
    failed_cases = Column(Integer, default=0)
    error_cases = Column(Integer, default=0)
    
    overall_score = Column(Float, default=0.0)
    aggregated_metrics = Column(JSON, default=dict)  # Accuracy, Latency, Grounding Rate, Contract Pass Rate
    run_config = Column(JSON, default=dict)  # Evaluator parameters, model overrides
    run_metadata = Column(JSON, default=dict)  # Git commit, branch, environment, trigger (manual/ci)
    
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    case_results = relationship("CaseResultModel", back_populates="evaluation_run", cascade="all, delete-orphan")
    quality_gate_results = relationship("QualityGateResultModel", back_populates="evaluation_run", cascade="all, delete-orphan")


class CaseResultModel(Base):
    """Result of running a specific evaluation case within an evaluation run."""

    __tablename__ = "case_results"

    id = Column(String(64), primary_key=True, default=lambda: str(uuid.uuid4()))
    run_id = Column(String(64), ForeignKey("evaluation_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    case_id = Column(String(64), ForeignKey("evaluation_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    
    status = Column(String(32), nullable=False, default="pending")  # passed, failed, error, skipped
    overall_score = Column(Float, default=0.0)
    duration_ms = Column(Float, default=0.0)
    
    agent_execution_id = Column(String(64), nullable=True)
    workflow_id = Column(String(64), nullable=True)
    
    execution_output = Column(JSON, default=dict)  # Actual agent/pipeline output
    failure_reason = Column(Text, nullable=True)
    case_metadata = Column(JSON, default=dict)
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    evaluation_run = relationship("EvaluationRunModel", back_populates="case_results")
    case = relationship("EvaluationCaseModel", back_populates="case_results")
    evaluator_results = relationship("EvaluatorResultModel", back_populates="case_result", cascade="all, delete-orphan")


class EvaluatorResultModel(Base):
    """Detailed score output from a specific evaluator on a single case."""

    __tablename__ = "evaluator_results"

    id = Column(String(64), primary_key=True, default=lambda: str(uuid.uuid4()))
    case_result_id = Column(String(64), ForeignKey("case_results.id", ondelete="CASCADE"), nullable=False, index=True)
    
    evaluator_name = Column(String(64), nullable=False, index=True)
    evaluator_type = Column(String(32), nullable=False)  # deterministic, ground_truth, statistical, rubric
    
    passed = Column(Boolean, nullable=False, default=False)
    score = Column(Float, default=0.0)  # Normalized 0.0 - 1.0
    weight = Column(Float, default=1.0)
    
    metrics = Column(JSON, default=dict)  # Specific metric breakdown (e.g. {'f1': 0.88, 'leakage': False})
    details = Column(JSON, default=dict)  # Detailed errors, diffs, warnings, claims checked
    failure_message = Column(Text, nullable=True)
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    case_result = relationship("CaseResultModel", back_populates="evaluator_results")


class EvaluationBaselineModel(Base):
    """Pinned reference benchmark for regression tracking and quality comparisons."""

    __tablename__ = "evaluation_baselines"

    id = Column(String(64), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(128), nullable=False, unique=True, index=True)
    version = Column(String(32), nullable=False, default="1.0.0")
    description = Column(Text, nullable=True)
    
    run_id = Column(String(64), ForeignKey("evaluation_runs.id", ondelete="RESTRICT"), nullable=False)
    dataset_id = Column(String(64), ForeignKey("evaluation_datasets.id", ondelete="SET NULL"), nullable=True)
    
    is_active = Column(Boolean, default=True)
    baseline_metrics = Column(JSON, default=dict)  # Pinned metric values per case / overall
    tolerance_thresholds = Column(JSON, default=dict)  # Allowed degradation (e.g. {'f1_drop_allowed': 0.02})
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    created_by = Column(String(64), nullable=True)


class QualityGateModel(Base):
    """Rules and threshold definitions governing workflow or release promotion."""

    __tablename__ = "quality_gates"

    id = Column(String(64), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(128), nullable=False, unique=True, index=True)
    description = Column(Text, nullable=True)
    
    rules = Column(JSON, default=list)  # List of condition objects: [{metric: 'contract_pass_rate', op: '>=', threshold: 1.0, severity: 'blocking'}]
    blocking_evaluators = Column(JSON, default=list)  # Evaluators that MUST pass 100%
    regression_tolerance = Column(Float, default=0.0)  # Max allowed aggregate regression vs baseline
    
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    results = relationship("QualityGateResultModel", back_populates="gate", cascade="all, delete-orphan")


class QualityGateResultModel(Base):
    """Evaluation decision record against a QualityGate for a specific run."""

    __tablename__ = "quality_gate_results"

    id = Column(String(64), primary_key=True, default=lambda: str(uuid.uuid4()))
    gate_id = Column(String(64), ForeignKey("quality_gates.id", ondelete="CASCADE"), nullable=False, index=True)
    run_id = Column(String(64), ForeignKey("evaluation_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    baseline_id = Column(String(64), ForeignKey("evaluation_baselines.id", ondelete="SET NULL"), nullable=True)
    
    decision = Column(String(32), nullable=False)  # PASS, FAIL, WARN, INCONCLUSIVE
    overall_passed = Column(Boolean, nullable=False, default=False)
    
    rule_results = Column(JSON, default=list)  # Details on each evaluated gate rule
    violations = Column(JSON, default=list)  # Specific blocking violations
    warnings = Column(JSON, default=list)
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    gate = relationship("QualityGateModel", back_populates="results")
    evaluation_run = relationship("EvaluationRunModel", back_populates="quality_gate_results")
