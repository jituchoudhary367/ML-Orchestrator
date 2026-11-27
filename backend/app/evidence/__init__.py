"""
Grounding, Evidence & Provenance System package.
"""
from app.evidence.cross_agent import CrossAgentConsistencyChecker, CrossAgentConsistencyResult
from app.evidence.extractor import ClaimExtractor
from app.evidence.policies import GroundingPolicyEngine, default_grounding_policy_engine
from app.evidence.provenance import ProvenanceTracker, default_provenance_tracker
from app.evidence.registry import EvidenceRegistry, default_evidence_registry
from app.evidence.schemas import (
    ClaimRecord,
    ClaimVerificationResult,
    EvidenceRecord,
    GroundingEvaluationReport,
    IntegrityMetadata,
    ProvenanceEdge,
    ProvenancePointer,
    compute_file_sha256,
)
from app.evidence.types import (
    ClaimCategory,
    EvidenceType,
    GroundingPolicyLevel,
    SourceType,
    VerificationOutcome,
)
from app.evidence.verification import ClaimVerificationEngine

__all__ = [
    "ClaimCategory",
    "ClaimRecord",
    "ClaimVerificationEngine",
    "ClaimVerificationResult",
    "CrossAgentConsistencyChecker",
    "CrossAgentConsistencyResult",
    "EvidenceRecord",
    "EvidenceRegistry",
    "EvidenceType",
    "GroundingEvaluationReport",
    "GroundingPolicyEngine",
    "GroundingPolicyLevel",
    "IntegrityMetadata",
    "ProvenanceEdge",
    "ProvenancePointer",
    "ProvenanceTracker",
    "SourceType",
    "VerificationOutcome",
    "compute_file_sha256",
    "default_evidence_registry",
    "default_grounding_policy_engine",
    "default_provenance_tracker",
]
