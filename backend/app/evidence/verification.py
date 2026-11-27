"""
Deterministic Claim Verification Engine.

Verifies agent and tool claims against authoritative evidence sources:
- Exact value checks (row counts, column counts, null percentages, metric values)
- Artifact existence, non-emptiness, ownership, and SHA-256 integrity
- Tool execution status and output grounding
- MLflow run tracking and metric consistency
- Provenance and workflow tenancy isolation
- RAG recommendation classification (ensuring past run suggestions aren't treated as current dataset observations)
"""
from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Any

from app.evidence.registry import EvidenceRegistry
from app.evidence.schemas import (
    ClaimRecord,
    ClaimVerificationResult,
    compute_file_sha256,
)
from app.evidence.types import (
    ClaimCategory,
    EvidenceType,
    SourceType,
    VerificationOutcome,
)

logger = logging.getLogger("ml_orchestrator.evidence.verification")


def _is_close_numeric(a: Any, b: Any, rel_tol: float = 1e-4, abs_tol: float = 1e-4) -> bool:
    try:
        fa, fb = float(a), float(b)
        if not math.isfinite(fa) or not math.isfinite(fb):
            return False
        return math.isclose(fa, fb, rel_tol=rel_tol, abs_tol=abs_tol)
    except (ValueError, TypeError):
        return False


class ClaimVerificationEngine:
    """
    Deterministic verification engine for all agent assertions and claims.
    """

    def __init__(self, registry: EvidenceRegistry):
        self.registry = registry

    def verify_claim(self, claim: ClaimRecord) -> ClaimVerificationResult:
        """
        Verify a single claim against registered evidence deterministically.
        """
        # If category is recommendation, inference, or assumption, it is an epistemic
        # statement, not an empirical fact. Verify that it is properly tagged.
        if claim.claim_type in (
            ClaimCategory.RECOMMENDATION,
            ClaimCategory.INFERENCE,
            ClaimCategory.ASSUMPTION,
            ClaimCategory.PREDICTION,
        ):
            return self._verify_epistemic_claim(claim)

        # For empirical claims (observed_fact, computed_fact, execution_claim, ml_metric_claim),
        # evidence references are strictly mandatory.
        if not claim.evidence_refs:
            return ClaimVerificationResult(
                claim_id=claim.claim_id,
                outcome=VerificationOutcome.UNVERIFIED,
                matched_evidence_ids=[],
                discrepancy_details=[f"Empirical claim '{claim.claim_type.value}' has no supporting evidence references."],
                rule_name="mandatory_evidence_refs",
            )

        # Resolve all referenced evidence records
        resolved_evidence = []
        invalid_refs = []
        for ref_id in claim.evidence_refs:
            ev = self.registry.get_evidence(
                ref_id,
                expected_workflow_id=claim.provenance.workflow_id,
                expected_project_id=claim.provenance.project_id,
            )
            if ev is None:
                invalid_refs.append(ref_id)
            else:
                resolved_evidence.append(ev)

        if invalid_refs:
            return ClaimVerificationResult(
                claim_id=claim.claim_id,
                outcome=VerificationOutcome.INVALID_EVIDENCE,
                matched_evidence_ids=[e.evidence_id for e in resolved_evidence],
                discrepancy_details=[f"Evidence references could not be resolved or violated tenancy: {invalid_refs}"],
                rule_name="resolve_evidence_references",
            )

        # Dispatch verification based on claim category
        if claim.claim_type == ClaimCategory.OBSERVED_FACT:
            return self._verify_observed_fact(claim, resolved_evidence)
        elif claim.claim_type == ClaimCategory.COMPUTED_FACT:
            return self._verify_computed_fact(claim, resolved_evidence)
        elif claim.claim_type == ClaimCategory.EXECUTION_CLAIM:
            return self._verify_execution_claim(claim, resolved_evidence)
        elif claim.claim_type == ClaimCategory.ML_METRIC_CLAIM:
            return self._verify_ml_metric_claim(claim, resolved_evidence)

        return ClaimVerificationResult(
            claim_id=claim.claim_id,
            outcome=VerificationOutcome.UNVERIFIED,
            matched_evidence_ids=[e.evidence_id for e in resolved_evidence],
            discrepancy_details=["Unsupported or unrecognized claim category."],
            rule_name="default_fallback",
        )

    # ── Epistemic Claims (Recommendations, Inferences, Assumptions) ───────────

    def _verify_epistemic_claim(self, claim: ClaimRecord) -> ClaimVerificationResult:
        discrepancies = []
        matched = []

        # If claim cites RAG references, ensure the evidence is indeed a RAG_REFERENCE
        for ref_id in claim.evidence_refs:
            ev = self.registry.get_evidence(
                ref_id,
                expected_workflow_id=claim.provenance.workflow_id,
                expected_project_id=claim.provenance.project_id,
            )
            if not ev:
                discrepancies.append(f"Referenced supporting evidence '{ref_id}' not found.")
            else:
                matched.append(ev.evidence_id)
                # Check for RAG misrepresentation: past runs cannot claim to be current facts
                if ev.evidence_type == EvidenceType.RAG_REFERENCE:
                    if "guarantee" in claim.statement.lower() or "certain" in claim.statement.lower():
                        discrepancies.append("Historical RAG evidence cannot be represented as a guaranteed outcome.")

        if discrepancies:
            return ClaimVerificationResult(
                claim_id=claim.claim_id,
                outcome=VerificationOutcome.CONTRADICTED if "guarantee" in claim.statement.lower() else VerificationOutcome.PARTIALLY_VERIFIED,
                matched_evidence_ids=matched,
                discrepancy_details=discrepancies,
                rule_name="epistemic_rag_grounding",
            )

        return ClaimVerificationResult(
            claim_id=claim.claim_id,
            outcome=VerificationOutcome.VERIFIED,
            matched_evidence_ids=matched,
            discrepancy_details=[],
            rule_name="epistemic_recommendation_valid",
        )

    # ── Observed Facts ────────────────────────────────────────────────────────

    def _verify_observed_fact(self, claim: ClaimRecord, evidence_list: list) -> ClaimVerificationResult:
        matched = []
        discrepancies = []

        for ev in evidence_list:
            matched.append(ev.evidence_id)
            # Check artifact integrity if artifact reference present
            if ev.dataset_or_artifact_ref:
                p = Path(ev.dataset_or_artifact_ref)
                if not p.exists() or not p.is_file():
                    discrepancies.append(f"Evidence artifact missing: {ev.dataset_or_artifact_ref}")
                    continue
                if ev.integrity.sha256_hash:
                    current_hash = compute_file_sha256(p)
                    if current_hash != ev.integrity.sha256_hash:
                        discrepancies.append(f"Integrity violation: SHA-256 mismatch for {p.name}")
                        continue

            # Compare value if specified in claim metadata
            target_key = claim.metadata.get("fact_key")
            if target_key:
                reported_val = claim.value
                if isinstance(reported_val, dict) and target_key in reported_val:
                    reported_val = reported_val[target_key]
                evidence_val = ev.payload_summary.get(target_key)
                if evidence_val is None:
                    evidence_val = ev.metadata.get(target_key)

                if evidence_val is not None:
                    if isinstance(reported_val, (int, float)) and isinstance(evidence_val, (int, float)):
                        if not _is_close_numeric(reported_val, evidence_val):
                            discrepancies.append(
                                f"Observed fact '{target_key}' mismatch: claimed={reported_val}, evidence={evidence_val}"
                            )
                    elif str(reported_val) != str(evidence_val):
                        discrepancies.append(
                            f"Observed fact '{target_key}' mismatch: claimed={reported_val}, evidence={evidence_val}"
                        )

        if discrepancies:
            return ClaimVerificationResult(
                claim_id=claim.claim_id,
                outcome=VerificationOutcome.CONTRADICTED,
                matched_evidence_ids=matched,
                discrepancy_details=discrepancies,
                rule_name="observed_fact_grounding",
            )

        return ClaimVerificationResult(
            claim_id=claim.claim_id,
            outcome=VerificationOutcome.VERIFIED,
            matched_evidence_ids=matched,
            discrepancy_details=[],
            rule_name="observed_fact_verified",
        )

    # ── Computed Facts ────────────────────────────────────────────────────────

    def _verify_computed_fact(self, claim: ClaimRecord, evidence_list: list) -> ClaimVerificationResult:
        matched = []
        discrepancies = []

        for ev in evidence_list:
            matched.append(ev.evidence_id)
            # Verify file artifact existence and size
            if ev.dataset_or_artifact_ref:
                p = Path(ev.dataset_or_artifact_ref)
                if not p.exists() or not p.is_file() or p.stat().st_size == 0:
                    discrepancies.append(f"Computed artifact is missing or empty: {ev.dataset_or_artifact_ref}")
                    continue

            # Key comparison if specified
            target_key = claim.metadata.get("computed_key")
            if target_key:
                val = claim.value
                if isinstance(val, dict) and target_key in val:
                    val = val[target_key]
                ev_val = ev.payload_summary.get(target_key, ev.metadata.get(target_key))
                if ev_val is not None:
                    if isinstance(val, (int, float)) and isinstance(ev_val, (int, float)):
                        if not _is_close_numeric(val, ev_val):
                            discrepancies.append(
                                f"Computed value '{target_key}' mismatch: claimed={val}, evidence={ev_val}"
                            )
                    elif isinstance(val, list) and isinstance(ev_val, list):
                        missing_in_ev = set(val) - set(ev_val)
                        if missing_in_ev:
                            discrepancies.append(f"Computed list '{target_key}' contains unsupported elements: {missing_in_ev}")
                    elif str(val) != str(ev_val):
                        discrepancies.append(f"Computed value '{target_key}' mismatch: claimed={val}, evidence={ev_val}")

        if discrepancies:
            return ClaimVerificationResult(
                claim_id=claim.claim_id,
                outcome=VerificationOutcome.CONTRADICTED,
                matched_evidence_ids=matched,
                discrepancy_details=discrepancies,
                rule_name="computed_fact_grounding",
            )

        return ClaimVerificationResult(
            claim_id=claim.claim_id,
            outcome=VerificationOutcome.VERIFIED,
            matched_evidence_ids=matched,
            discrepancy_details=[],
            rule_name="computed_fact_verified",
        )

    # ── Execution Claims ──────────────────────────────────────────────────────

    def _verify_execution_claim(self, claim: ClaimRecord, evidence_list: list) -> ClaimVerificationResult:
        matched = []
        discrepancies = []

        for ev in evidence_list:
            matched.append(ev.evidence_id)
            # Tool execution verification
            if ev.evidence_type == EvidenceType.TOOL_EXECUTION:
                status = ev.payload_summary.get("status") or ev.metadata.get("status")
                if status != "success":
                    discrepancies.append(f"Claimed execution tool '{ev.source_identifier}' failed with status: {status}")

            # Deployment claim verification
            elif ev.evidence_type == EvidenceType.DEPLOYMENT_RECORD:
                dep_status = ev.payload_summary.get("deployment_status")
                if claim.value == "running" and dep_status != "running":
                    discrepancies.append(f"Claimed deployment 'running' but verified status is '{dep_status}'")

            # Self healing recovery claim verification
            elif ev.evidence_type == EvidenceType.REPAIR_RECORD:
                post_val = ev.payload_summary.get("post_repair_validation")
                if claim.value == "recovered" and post_val is False:
                    discrepancies.append("Self-healing recovery claimed but post-repair validation failed.")

        if discrepancies:
            return ClaimVerificationResult(
                claim_id=claim.claim_id,
                outcome=VerificationOutcome.CONTRADICTED,
                matched_evidence_ids=matched,
                discrepancy_details=discrepancies,
                rule_name="execution_claim_verification",
            )

        return ClaimVerificationResult(
            claim_id=claim.claim_id,
            outcome=VerificationOutcome.VERIFIED,
            matched_evidence_ids=matched,
            discrepancy_details=[],
            rule_name="execution_claim_verified",
        )

    # ── ML Metric Claims ──────────────────────────────────────────────────────

    def _verify_ml_metric_claim(self, claim: ClaimRecord, evidence_list: list) -> ClaimVerificationResult:
        matched = []
        discrepancies = []

        metric_name = claim.metadata.get("metric_name")
        claimed_score = claim.value

        for ev in evidence_list:
            matched.append(ev.evidence_id)
            if ev.evidence_type in (EvidenceType.EVALUATION_METRIC, EvidenceType.TRAINING_RUN, EvidenceType.MLFLOW_RUN):
                ev_metrics = ev.payload_summary.get("metrics") or ev.metadata.get("metrics") or {}
                if metric_name and metric_name in ev_metrics:
                    ev_score = ev_metrics[metric_name]
                    if not _is_close_numeric(claimed_score, ev_score):
                        discrepancies.append(
                            f"Metric '{metric_name}' value mismatch: claimed={claimed_score}, evidence={ev_score}"
                        )
                elif metric_name and "primary_metric_value" in ev.payload_summary:
                    ev_score = ev.payload_summary["primary_metric_value"]
                    if not _is_close_numeric(claimed_score, ev_score):
                        discrepancies.append(
                            f"Primary metric '{metric_name}' value mismatch: claimed={claimed_score}, evidence={ev_score}"
                        )

        if discrepancies:
            return ClaimVerificationResult(
                claim_id=claim.claim_id,
                outcome=VerificationOutcome.CONTRADICTED,
                matched_evidence_ids=matched,
                discrepancy_details=discrepancies,
                rule_name="ml_metric_consistency",
            )

        return ClaimVerificationResult(
            claim_id=claim.claim_id,
            outcome=VerificationOutcome.VERIFIED,
            matched_evidence_ids=matched,
            discrepancy_details=[],
            rule_name="ml_metric_verified",
        )
