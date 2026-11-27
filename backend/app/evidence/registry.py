"""
Centralized Evidence Registry.

Provides:
- Registration of evidence and claims during agent and tool execution.
- Verification and resolution of evidence references.
- Tenancy and workflow isolation (prevents cross-workflow reference bleeding).
- Cryptographic hash verification and metadata resolution.
- Dual storage: in-memory fast cache and optional durable PostgreSQL/SQLite storage.
"""
from __future__ import annotations

import json
import logging
from typing import Any
from pathlib import Path

from sqlalchemy.orm import Session

from app.database.models.evidence import ClaimModel, EvidenceModel
from app.evidence.schemas import (
    ClaimRecord,
    EvidenceRecord,
    IntegrityMetadata,
    compute_file_sha256,
)
from app.evidence.types import (
    ClaimCategory,
    EvidenceType,
    SourceType,
    VerificationOutcome,
)

logger = logging.getLogger("ml_orchestrator.evidence.registry")


class EvidenceRegistry:
    """
    Centralized store and lookup engine for Evidence and Claim records.
    """

    def __init__(self, db: Session | None = None):
        self.db = db
        self._evidence_by_id: dict[str, EvidenceRecord] = {}
        self._claims_by_id: dict[str, ClaimRecord] = {}
        self._workflow_evidence_index: dict[str, list[str]] = {}
        self._workflow_claim_index: dict[str, list[str]] = {}

    # ── Evidence Operations ──────────────────────────────────────────────────

    def register_evidence(
        self,
        record: EvidenceRecord,
        *,
        persist: bool = True,
    ) -> EvidenceRecord:
        """Register an evidence record with workflow tenancy isolation and optional persistence."""
        # 1. Compute/verify integrity hash if artifact path exists
        if record.dataset_or_artifact_ref and (not record.integrity.sha256_hash or not record.integrity.file_size_bytes):
            p = Path(record.dataset_or_artifact_ref)
            if p.exists() and p.is_file():
                record.integrity = IntegrityMetadata.from_file(p)

        # 2. Store in in-memory index
        self._evidence_by_id[record.evidence_id] = record
        self._workflow_evidence_index.setdefault(record.workflow_id, []).append(record.evidence_id)

        # 3. Persist to DB if session provided
        if persist and self.db is not None:
            try:
                db_model = EvidenceModel(
                    evidence_id=record.evidence_id,
                    evidence_type=record.evidence_type.value,
                    source_type=record.source_type.value,
                    source_identifier=record.source_identifier,
                    workflow_id=record.workflow_id,
                    project_id=record.project_id,
                    agent_id=record.agent_id,
                    execution_id=record.execution_id,
                    trace_id=record.trace_id,
                    dataset_or_artifact_ref=record.dataset_or_artifact_ref,
                    sha256_hash=record.integrity.sha256_hash,
                    file_size_bytes=record.integrity.file_size_bytes,
                    verification_status=record.verification_status.value,
                    metadata_json=json.dumps(record.metadata) if record.metadata else None,
                    payload_summary_json=json.dumps(record.payload_summary) if record.payload_summary else None,
                    created_at=record.timestamp,
                )
                self.db.add(db_model)
                self.db.flush()
            except Exception as exc:
                logger.warning(f"Failed to persist EvidenceModel to database: {exc}")

        return record

    def register_artifact_evidence(
        self,
        *,
        workflow_id: str,
        project_id: str,
        agent_id: str,
        execution_id: str,
        evidence_type: EvidenceType,
        source_type: SourceType,
        source_identifier: str,
        file_path: str | Path,
        trace_id: str | None = None,
        metadata: dict[str, Any] | None = None,
        payload_summary: dict[str, Any] | None = None,
    ) -> EvidenceRecord:
        """Helper to create and register evidence for a file artifact."""
        p = Path(file_path)
        integrity = IntegrityMetadata.from_file(p) if (p.exists() and p.is_file()) else IntegrityMetadata(source_locator=str(p))
        record = EvidenceRecord(
            evidence_type=evidence_type,
            source_type=source_type,
            source_identifier=source_identifier,
            workflow_id=workflow_id,
            project_id=project_id,
            agent_id=agent_id,
            execution_id=execution_id,
            trace_id=trace_id,
            dataset_or_artifact_ref=str(p),
            integrity=integrity,
            metadata=metadata or {},
            payload_summary=payload_summary or {},
        )
        return self.register_evidence(record)

    def get_evidence(
        self,
        evidence_id: str,
        expected_workflow_id: str | None = None,
        expected_project_id: str | None = None,
    ) -> EvidenceRecord | None:
        """
        Retrieve an evidence record by ID, enforcing workflow and project tenancy.
        """
        # Look in memory first
        record = self._evidence_by_id.get(evidence_id)

        # Fallback to DB
        if not record and self.db is not None:
            try:
                db_model = (
                    self.db.query(EvidenceModel)
                    .filter(EvidenceModel.evidence_id == evidence_id)
                    .first()
                )
                if db_model:
                    meta = json.loads(db_model.metadata_json) if db_model.metadata_json else {}
                    summary = json.loads(db_model.payload_summary_json) if db_model.payload_summary_json else {}
                    record = EvidenceRecord(
                        evidence_id=db_model.evidence_id,
                        evidence_type=EvidenceType(db_model.evidence_type),
                        source_type=SourceType(db_model.source_type),
                        source_identifier=db_model.source_identifier,
                        workflow_id=db_model.workflow_id,
                        project_id=db_model.project_id,
                        agent_id=db_model.agent_id,
                        execution_id=db_model.execution_id,
                        trace_id=db_model.trace_id,
                        dataset_or_artifact_ref=db_model.dataset_or_artifact_ref,
                        timestamp=db_model.created_at,
                        integrity=IntegrityMetadata(
                            sha256_hash=db_model.sha256_hash,
                            file_size_bytes=db_model.file_size_bytes,
                            source_locator=db_model.dataset_or_artifact_ref,
                        ),
                        verification_status=VerificationOutcome(db_model.verification_status),
                        metadata=meta,
                        payload_summary=summary,
                    )
                    self._evidence_by_id[record.evidence_id] = record
            except Exception as exc:
                logger.warning(f"Failed to query EvidenceModel from DB: {exc}")

        if not record:
            return None

        # Enforce tenancy isolation
        if expected_workflow_id and record.workflow_id != expected_workflow_id:
            logger.warning(f"Tenancy violation: Evidence {evidence_id} belongs to workflow {record.workflow_id}, not {expected_workflow_id}")
            return None
        if expected_project_id and record.project_id != expected_project_id:
            logger.warning(f"Tenancy violation: Evidence {evidence_id} belongs to project {record.project_id}, not {expected_project_id}")
            return None

        return record

    def list_evidence_for_workflow(self, workflow_id: str) -> list[EvidenceRecord]:
        """List all evidence recorded for a workflow."""
        ids = self._workflow_evidence_index.get(workflow_id, [])
        return [self._evidence_by_id[i] for i in ids if i in self._evidence_by_id]

    def list_evidence_by_type(self, workflow_id: str, evidence_type: EvidenceType) -> list[EvidenceRecord]:
        """List evidence for a workflow filtered by EvidenceType."""
        all_wf = self.list_evidence_for_workflow(workflow_id)
        return [e for e in all_wf if e.evidence_type == evidence_type]

    # ── Claim Operations ─────────────────────────────────────────────────────

    def register_claim(
        self,
        claim: ClaimRecord,
        *,
        persist: bool = True,
    ) -> ClaimRecord:
        """Register a claim asserted by an agent, tool, or system."""
        self._claims_by_id[claim.claim_id] = claim
        self._workflow_claim_index.setdefault(claim.provenance.workflow_id, []).append(claim.claim_id)

        if persist and self.db is not None:
            try:
                db_model = ClaimModel(
                    claim_id=claim.claim_id,
                    statement=claim.statement,
                    claim_type=claim.claim_type.value,
                    value_json=json.dumps(claim.value) if claim.value is not None else None,
                    workflow_id=claim.provenance.workflow_id,
                    project_id=claim.provenance.project_id,
                    agent_id=claim.provenance.agent_id,
                    execution_id=claim.provenance.execution_id,
                    verification_status=claim.verification_status.value,
                    confidence=claim.confidence,
                    evidence_refs_json=json.dumps(claim.evidence_refs) if claim.evidence_refs else None,
                    verification_details_json=json.dumps(claim.verification_details) if claim.verification_details else None,
                    metadata_json=json.dumps(claim.metadata) if claim.metadata else None,
                )
                self.db.add(db_model)
                self.db.flush()
            except Exception as exc:
                logger.warning(f"Failed to persist ClaimModel to database: {exc}")

        return claim

    def get_claim(self, claim_id: str) -> ClaimRecord | None:
        return self._claims_by_id.get(claim_id)

    def list_claims_for_workflow(self, workflow_id: str) -> list[ClaimRecord]:
        ids = self._workflow_claim_index.get(workflow_id, [])
        return [self._claims_by_id[i] for i in ids if i in self._claims_by_id]

    def update_claim_verification(
        self,
        claim_id: str,
        status: VerificationOutcome,
        details: dict[str, Any] | None = None,
    ) -> bool:
        """Update the verification status of a registered claim."""
        claim = self._claims_by_id.get(claim_id)
        if not claim:
            return False
        claim.verification_status = status
        if details:
            claim.verification_details.update(details)

        if self.db is not None:
            try:
                row = self.db.query(ClaimModel).filter(ClaimModel.claim_id == claim_id).first()
                if row:
                    row.verification_status = status.value
                    if details:
                        row.verification_details_json = json.dumps(claim.verification_details)
                    self.db.flush()
            except Exception as exc:
                logger.warning(f"Failed to update ClaimModel in DB: {exc}")

        return True


default_evidence_registry = EvidenceRegistry()
