"""
Grounding Enforcement Policies for the Agent Harness.

Enforces configurable grounding levels:
- Advisory: logs issues without failing
- Warning: attaches warnings to validation results
- Strict: rejects invalid/unsupported claims by failing output validation
- Critical: blocks workflow state transitions until human review or explicit verification
"""
from __future__ import annotations

import logging
from typing import Any

from app.evidence.schemas import (
    ClaimRecord,
    ClaimVerificationResult,
    GroundingEvaluationReport,
)
from app.evidence.types import (
    ClaimCategory,
    GroundingPolicyLevel,
    VerificationOutcome,
)

logger = logging.getLogger("ml_orchestrator.evidence.policies")

# Default policy level assignments per agent
DEFAULT_AGENT_POLICY_LEVELS: dict[str, GroundingPolicyLevel] = {
    "planner": GroundingPolicyLevel.WARNING,
    "analyst": GroundingPolicyLevel.STRICT,
    "cleaner": GroundingPolicyLevel.STRICT,
    "feature_engineer": GroundingPolicyLevel.STRICT,
    "model_selector": GroundingPolicyLevel.WARNING,
    "trainer": GroundingPolicyLevel.CRITICAL,
    "evaluator": GroundingPolicyLevel.CRITICAL,
    "reviewer": GroundingPolicyLevel.CRITICAL,
    "reviewer_pre": GroundingPolicyLevel.CRITICAL,
    "reviewer_post": GroundingPolicyLevel.CRITICAL,
    "deployer": GroundingPolicyLevel.CRITICAL,
    "monitor": GroundingPolicyLevel.WARNING,
    "self_healer": GroundingPolicyLevel.CRITICAL,
}

# Critical claim types where failure is never acceptable under Strict/Critical
CRITICAL_CLAIM_CATEGORIES = {
    ClaimCategory.OBSERVED_FACT,
    ClaimCategory.COMPUTED_FACT,
    ClaimCategory.EXECUTION_CLAIM,
    ClaimCategory.ML_METRIC_CLAIM,
}


class GroundingPolicyEngine:
    """
    Evaluates verification outcomes against agent-specific policies and enforces governance.
    """

    def __init__(self, policy_overrides: dict[str, GroundingPolicyLevel] | None = None):
        self.policy_levels = {**DEFAULT_AGENT_POLICY_LEVELS, **(policy_overrides or {})}

    def get_policy_level(self, agent_id: str) -> GroundingPolicyLevel:
        canonical = agent_id.replace("_pre", "").replace("_post", "")
        return self.policy_levels.get(agent_id) or self.policy_levels.get(canonical, GroundingPolicyLevel.WARNING)

    def evaluate(
        self,
        *,
        workflow_id: str,
        project_id: str,
        agent_id: str,
        execution_id: str,
        claims: list[ClaimRecord],
        verification_results: list[ClaimVerificationResult],
    ) -> GroundingEvaluationReport:
        """Aggregate verification results and assess pass/fail according to policy level."""
        policy_level = self.get_policy_level(agent_id)
        results_by_id = {r.claim_id: r for r in verification_results}

        total = len(claims)
        verified = 0
        partially = 0
        unverified = 0
        contradicted = 0
        invalid_ev = 0
        blocking_reasons: list[str] = []

        for claim in claims:
            v_res = results_by_id.get(claim.claim_id)
            if not v_res:
                unverified += 1
                if policy_level in (GroundingPolicyLevel.STRICT, GroundingPolicyLevel.CRITICAL):
                    blocking_reasons.append(f"Claim '{claim.statement}' has no verification result.")
                continue

            outcome = v_res.outcome
            if outcome == VerificationOutcome.VERIFIED:
                verified += 1
            elif outcome == VerificationOutcome.PARTIALLY_VERIFIED:
                partially += 1
                if policy_level == GroundingPolicyLevel.CRITICAL and claim.claim_type in CRITICAL_CLAIM_CATEGORIES:
                    blocking_reasons.append(
                        f"Critical claim '{claim.statement}' only partially verified: {'; '.join(v_res.discrepancy_details)}"
                    )
            elif outcome == VerificationOutcome.UNVERIFIED:
                unverified += 1
                if policy_level in (GroundingPolicyLevel.STRICT, GroundingPolicyLevel.CRITICAL):
                    blocking_reasons.append(
                        f"Unverified claim '{claim.statement}': {'; '.join(v_res.discrepancy_details)}"
                    )
            elif outcome == VerificationOutcome.CONTRADICTED:
                contradicted += 1
                blocking_reasons.append(
                    f"Contradicted claim '{claim.statement}': {'; '.join(v_res.discrepancy_details)}"
                )
            elif outcome == VerificationOutcome.INVALID_EVIDENCE:
                invalid_ev += 1
                blocking_reasons.append(
                    f"Invalid evidence for claim '{claim.statement}': {'; '.join(v_res.discrepancy_details)}"
                )

        # In Advisory mode, we record discrepancies but never block
        if policy_level == GroundingPolicyLevel.ADVISORY:
            passed = True
        elif policy_level == GroundingPolicyLevel.WARNING:
            passed = (contradicted == 0 and invalid_ev == 0)
        else:
            passed = len(blocking_reasons) == 0

        return GroundingEvaluationReport(
            workflow_id=workflow_id,
            project_id=project_id,
            agent_id=agent_id,
            execution_id=execution_id,
            policy_level=policy_level,
            total_claims=total,
            verified_claims=verified,
            partially_verified_claims=partially,
            unverified_claims=unverified,
            contradicted_claims=contradicted,
            invalid_evidence_claims=invalid_ev,
            passed=passed,
            blocking_reasons=blocking_reasons,
            claims=claims,
            verification_results=verification_results,
        )

    def enforce(self, report: GroundingEvaluationReport) -> None:
        """Raise OutputValidationError if policy check failed on strict/critical level."""
        if not report.passed:
            from app.harness.types import OutputValidationError

            msg = (
                f"Grounding policy violation [{report.policy_level.value.upper()}] for agent '{report.agent_id}': "
                + "; ".join(report.blocking_reasons)
            )
            logger.error(msg)
            raise OutputValidationError(
                message=msg,
                details={"grounding_report": report.model_dump()},
            )


default_grounding_policy_engine = GroundingPolicyEngine()
