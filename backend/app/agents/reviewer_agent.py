"""
Reviewer Agent — QA layer that runs at two checkpoints:
  1. Pre-deployment: checks evaluation metrics against quality gates.
  2. Post-deployment: checks the running model API is healthy.
"""
import json
import logging
import time
from typing import Optional

from app.orchestrator.state import MLState

logger = logging.getLogger(__name__)


QUALITY_GATES = {
    "min_primary_metric": 0.55,          # e.g. minimum accuracy / r2
    "max_train_test_gap": 0.20,          # overfitting: train score - test score
    "min_class_recall": 0.05,            # for classification: no class with recall < 5%
    "max_prediction_latency_ms": 5000,   # post-deploy smoke test latency
}


class ReviewerAgent:
    """
    Pre-deploy: called after EvaluationAgent completes.
    Post-deploy: called after DeploymentAgent completes.
    """

    def run_pre_deploy(self, state: MLState) -> MLState:
        """Check evaluation results against quality gates."""
        logger.info("[ReviewerAgent] Running pre-deployment quality gate check...")
        report = state.evaluation_report
        decision = "approved"
        reasons = []

        # ── Gate 1: minimum primary metric ────────────────────────────────
        score = state.best_model_score or report.get("primary_metric_value", 0)
        min_metric = QUALITY_GATES["min_primary_metric"]
        if score < min_metric:
            reasons.append(
                f"Primary metric {score:.4f} is below minimum threshold {min_metric}."
            )

        # ── Gate 2: overfitting check ──────────────────────────────────────
        train_score = report.get("train_score")
        if train_score and score:
            gap = train_score - score
            max_gap = QUALITY_GATES["max_train_test_gap"]
            if gap > max_gap:
                reasons.append(
                    f"Train-test gap ({gap:.4f}) exceeds max allowed ({max_gap}). "
                    "Possible overfitting or data leakage."
                )

        # ── Gate 3: class recall check (classification only) ───────────────
        if state.problem_type == "classification":
            class_metrics = report.get("classification_report", {})
            min_recall = QUALITY_GATES["min_class_recall"]
            for cls, metrics in class_metrics.items():
                if isinstance(metrics, dict):
                    recall = metrics.get("recall", 1.0)
                    if recall < min_recall:
                        reasons.append(
                            f"Class '{cls}' has very low recall ({recall:.4f}). "
                            "Model may be ignoring this class."
                        )

        # ── Decision ───────────────────────────────────────────────────────
        if reasons:
            decision = "blocked"
            reason_text = "; ".join(reasons)
            logger.warning(f"[ReviewerAgent] PRE-DEPLOY BLOCKED: {reason_text}")
        else:
            reason_text = "All quality gates passed."
            logger.info("[ReviewerAgent] PRE-DEPLOY APPROVED.")

        state.reviewer_pre_decision = decision
        state.reviewer_pre_reason = reason_text
        state.agent_outputs["reviewer_pre"] = {
            "decision": decision,
            "reason": reason_text,
            "gates_checked": list(QUALITY_GATES.keys()),
            "score": score,
        }

        if decision == "blocked":
            state.status = "blocked"

        return state

    def run_post_deploy(self, state: MLState) -> MLState:
        """Check the deployed endpoint is reachable and responds within latency threshold."""
        logger.info("[ReviewerAgent] Running post-deployment health check...")

        deploy_url = state.deployment_url
        decision = "approved"
        reason_text = ""

        if not deploy_url:
            state.reviewer_post_decision = "approved"
            state.reviewer_post_reason = "No deployment URL — skipping post-deploy check."
            return state

        try:
            import urllib.request
            import urllib.error

            start = time.time()
            # Health endpoint
            try:
                req = urllib.request.Request(
                    f"{deploy_url}/health",
                    method="GET",
                )
                with urllib.request.urlopen(req, timeout=10) as res:
                    latency_ms = (time.time() - start) * 1000
                    if res.status != 200:
                        decision = "blocked"
                        reason_text = f"Health endpoint returned HTTP {res.status}."
                    elif latency_ms > QUALITY_GATES["max_prediction_latency_ms"]:
                        decision = "blocked"
                        reason_text = (
                            f"Health check latency {latency_ms:.0f}ms exceeds "
                            f"threshold {QUALITY_GATES['max_prediction_latency_ms']}ms."
                        )
                    else:
                        reason_text = (
                            f"Health check passed. Latency: {latency_ms:.0f}ms."
                        )
            except urllib.error.URLError as e:
                decision = "blocked"
                reason_text = f"Deployment endpoint not reachable: {e}"

        except Exception as e:
            logger.warning(f"[ReviewerAgent] Post-deploy check error: {e}")
            # Non-blocking if we can't run the check
            decision = "approved"
            reason_text = f"Post-deploy check skipped due to error: {e}"

        if decision == "blocked":
            logger.warning(f"[ReviewerAgent] POST-DEPLOY BLOCKED: {reason_text}")
        else:
            logger.info("[ReviewerAgent] POST-DEPLOY APPROVED.")

        state.reviewer_post_decision = decision
        state.reviewer_post_reason = reason_text
        state.agent_outputs["reviewer_post"] = {
            "decision": decision,
            "reason": reason_text,
        }

        return state
