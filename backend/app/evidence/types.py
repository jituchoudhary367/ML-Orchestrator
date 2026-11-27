"""
Types and enumerations for the Grounding, Evidence & Provenance System.
"""
from __future__ import annotations

from enum import Enum


class EvidenceType(str, Enum):
    DATASET_PROFILE = "dataset_profile"
    DATASET_SPLIT = "dataset_split"
    TRANSFORMATION_RECORD = "transformation_record"
    FEATURE_SET = "feature_set"
    TRAINING_RUN = "training_run"
    MLFLOW_RUN = "mlflow_run"
    EVALUATION_METRIC = "evaluation_metric"
    MODEL_ARTIFACT = "model_artifact"
    TOOL_EXECUTION = "tool_execution"
    AGENT_OUTPUT = "agent_output"
    RAG_REFERENCE = "rag_reference"
    SYSTEM_VALIDATION = "system_validation"
    DEPLOYMENT_RECORD = "deployment_record"
    MONITORING_RECORD = "monitoring_record"
    REPAIR_RECORD = "repair_record"


class SourceType(str, Enum):
    DATASET_FILE = "dataset_file"
    TOOL_EXECUTION = "tool_execution"
    MLFLOW = "mlflow"
    QDRANT = "qdrant"
    AGENT_EXECUTION = "agent_execution"
    FILE_SYSTEM = "file_system"
    DOCKER = "docker"
    METRIC_COMPUTATION = "metric_computation"
    HARNESS_VALIDATION = "harness_validation"


class ClaimCategory(str, Enum):
    OBSERVED_FACT = "observed_fact"
    COMPUTED_FACT = "computed_fact"
    EXECUTION_CLAIM = "execution_claim"
    ML_METRIC_CLAIM = "ml_metric_claim"
    RECOMMENDATION = "recommendation"
    INFERENCE = "inference"
    ASSUMPTION = "assumption"
    PREDICTION = "prediction"
    UNVERIFIED_CLAIM = "unverified_claim"


class VerificationOutcome(str, Enum):
    VERIFIED = "verified"
    PARTIALLY_VERIFIED = "partially_verified"
    UNVERIFIED = "unverified"
    CONTRADICTED = "contradicted"
    INVALID_EVIDENCE = "invalid_evidence"


class GroundingPolicyLevel(str, Enum):
    ADVISORY = "advisory"
    WARNING = "warning"
    STRICT = "strict"
    CRITICAL = "critical"
