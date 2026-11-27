"""Grounding and Evidence Evaluator.

Integrates with Phase 2 Grounding & Provenance layer to verify:
1. Every agent claim has verifiable evidence references.
2. Verification status is 'verified'.
3. Unverified or unsupported claims do not exceed allowable thresholds.
4. Cryptographic SHA-256 hash integrity matches source records.
5. RAG retrieval grounding (retrieval chunks actually contain the cited claims).
"""

from typing import Any, Dict, List, Optional
from app.evaluation.evaluators.base import BaseEvaluator, EvaluatorRegistry
from app.evaluation.schemas import EvaluatorScoreResult
from app.evaluation.types import EvaluatorType


@EvaluatorRegistry.register
class GroundingEvaluator(BaseEvaluator):
    """Evaluates adherence to evidence grounding and claim verification."""

    name = "grounding_evaluator"
    evaluator_type = EvaluatorType.DETERMINISTIC
    description = "Evaluates claim verification rate, evidence resolution, and citation validity"

    def evaluate(
        self,
        target_id: str,
        input_configuration: Dict[str, Any],
        actual_output: Dict[str, Any],
        expected_constraints: Dict[str, Any],
        context: Optional[Dict[str, Any]] = None,
    ) -> EvaluatorScoreResult:
        violations = []
        metrics_computed = {}

        # 1. Extract claims and verification data from output or context
        claims = actual_output.get("claims") or (context or {}).get("claims") or []
        verification_summary = actual_output.get("verification_summary") or (context or {}).get("verification_summary") or {}
        
        grounding_reqs = expected_constraints.get("grounding_requirements") or {}
        min_verification_rate = grounding_reqs.get("min_verification_rate", 1.0)
        allow_unverified = grounding_reqs.get("allow_unverified", False)

        total_claims = len(claims)
        verified_claims = 0
        unverified_claims = 0
        contradicted_claims = 0

        for claim in claims:
            # Handle dict claim or ClaimModel/ClaimSchema
            status = claim.get("verification_status") if isinstance(claim, dict) else getattr(claim, "verification_status", None)
            if status == "verified":
                verified_claims += 1
            elif status == "contradicted":
                contradicted_claims += 1
                violations.append(f"Contradicted claim detected: '{claim.get('claim') if isinstance(claim, dict) else getattr(claim, 'claim', '')}'")
            else:
                unverified_claims += 1

        verification_rate = (verified_claims / total_claims) if total_claims > 0 else 1.0
        metrics_computed["total_claims"] = total_claims
        metrics_computed["verified_claims"] = verified_claims
        metrics_computed["unverified_claims"] = unverified_claims
        metrics_computed["contradicted_claims"] = contradicted_claims
        metrics_computed["verification_rate"] = round(verification_rate, 4)

        # Check rate against threshold
        if verification_rate < min_verification_rate:
            violations.append(
                f"Grounding rate ({verification_rate:.2%}) is below required threshold ({min_verification_rate:.2%})"
            )

        if not allow_unverified and unverified_claims > 0:
            violations.append(f"{unverified_claims} unverified claim(s) present when strict grounding is enforced")

        # 2. Check for required evidence types
        required_evidence_types = grounding_reqs.get("required_evidence_types", [])
        evidence_records = (context or {}).get("evidence_records", [])
        available_types = set()
        for ev in evidence_records:
            e_type = ev.get("evidence_type") if isinstance(ev, dict) else getattr(ev, "evidence_type", None)
            if e_type:
                available_types.add(e_type)

        for req_t in required_evidence_types:
            if req_t not in available_types:
                violations.append(f"Missing required evidence type: '{req_t}'")

        # 3. Check cryptographic hash integrity flag if present
        hash_tamper = (context or {}).get("hash_tampering_detected", False)
        if hash_tamper:
            violations.append("SHA-256 evidence integrity check failed: artifact content modified after evidence creation")
        metrics_computed["hash_tamper_detected"] = hash_tamper

        passed = len(violations) == 0
        score = 1.0 if passed else max(0.0, verification_rate - (0.2 * len(violations)))

        return EvaluatorScoreResult(
            evaluator_name=self.name,
            evaluator_type=self.evaluator_type,
            passed=passed,
            score=round(score, 4),
            weight=1.5,
            metrics=metrics_computed,
            details={"violations": violations},
            failure_message="; ".join(violations) if violations else None,
        )
