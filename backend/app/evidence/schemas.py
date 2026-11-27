"""
Pydantic schemas for Evidence, Claims, Provenance, and Verification outcomes.
"""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.evidence.types import (
    ClaimCategory,
    EvidenceType,
    GroundingPolicyLevel,
    SourceType,
    VerificationOutcome,
)


def compute_file_sha256(path: str | Path) -> str:
    """Compute SHA-256 hash of a file safely."""
    p = Path(path)
    if not p.exists() or not p.is_file():
        return ""
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


class IntegrityMetadata(BaseModel):
    """Cryptographic and physical integrity metadata for an evidence source."""

    sha256_hash: str | None = None
    file_size_bytes: int | None = None
    content_type: str | None = None
    source_locator: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @classmethod
    def from_file(cls, path: str | Path, content_type: str | None = None) -> IntegrityMetadata:
        p = Path(path)
        if not p.exists() or not p.is_file():
            return cls(source_locator=str(path))
        return cls(
            sha256_hash=compute_file_sha256(p),
            file_size_bytes=p.stat().st_size,
            content_type=content_type or p.suffix.lstrip("."),
            source_locator=str(p.resolve()),
        )


class ProvenancePointer(BaseModel):
    """Execution context and agent origin pointer for claims and evidence."""

    workflow_id: str
    project_id: str
    agent_id: str
    execution_id: str
    trace_id: str | None = None
    parent_execution_id: str | None = None


class EvidenceRecord(BaseModel):
    """
    Standardized Evidence Record.
    Grounds observations, metrics, artifacts, and decisions in verifiable sources.
    """

    evidence_id: str = Field(default_factory=lambda: f"ev_{uuid.uuid4().hex[:16]}")
    evidence_type: EvidenceType
    source_type: SourceType
    source_identifier: str
    workflow_id: str
    project_id: str
    agent_id: str
    execution_id: str
    trace_id: str | None = None
    dataset_or_artifact_ref: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    provenance_reference: ProvenancePointer | None = None
    integrity: IntegrityMetadata = Field(default_factory=IntegrityMetadata)
    verification_status: VerificationOutcome = VerificationOutcome.VERIFIED
    metadata: dict[str, Any] = Field(default_factory=dict)
    payload_summary: dict[str, Any] = Field(default_factory=dict)

    model_config = {"arbitrary_types_allowed": True}


class ClaimRecord(BaseModel):
    """
    Standardized Claim Record made by an agent, tool, or system node.
    Can reference one or more evidence records.
    """

    claim_id: str = Field(default_factory=lambda: f"claim_{uuid.uuid4().hex[:16]}")
    statement: str
    claim_type: ClaimCategory
    value: Any = None
    evidence_refs: list[str] = Field(default_factory=list)
    verification_status: VerificationOutcome = VerificationOutcome.UNVERIFIED
    provenance: ProvenancePointer
    confidence: float = 1.0
    verification_details: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)

    model_config = {"arbitrary_types_allowed": True}


class ProvenanceEdge(BaseModel):
    """
    Directed edge in the pipeline lineage graph.
    Connects upstream artifacts/actions to downstream artifacts/claims.
    """

    edge_id: str = Field(default_factory=lambda: f"edge_{uuid.uuid4().hex[:16]}")
    workflow_id: str
    project_id: str
    source_node_type: str  # dataset, artifact, agent_run, tool_run, etc.
    source_node_id: str
    target_node_type: str
    target_node_id: str
    relationship_type: str  # transformed_into, generated_by, trained_on, evaluated_on, approved_by, repaired_by
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ClaimVerificationResult(BaseModel):
    """Deterministic result of evaluating a claim against registered evidence."""

    claim_id: str
    outcome: VerificationOutcome
    matched_evidence_ids: list[str] = Field(default_factory=list)
    discrepancy_details: list[str] = Field(default_factory=list)
    rule_name: str
    verified_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class GroundingEvaluationReport(BaseModel):
    """Complete grounding and evidence evaluation report for an agent execution."""

    workflow_id: str
    project_id: str
    agent_id: str
    execution_id: str
    policy_level: GroundingPolicyLevel
    total_claims: int = 0
    verified_claims: int = 0
    partially_verified_claims: int = 0
    unverified_claims: int = 0
    contradicted_claims: int = 0
    invalid_evidence_claims: int = 0
    passed: bool = True
    blocking_reasons: list[str] = Field(default_factory=list)
    claims: list[ClaimRecord] = Field(default_factory=list)
    verification_results: list[ClaimVerificationResult] = Field(default_factory=list)
