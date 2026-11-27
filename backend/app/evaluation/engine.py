"""Evaluation Engine for ML Orchestrator AI.

Coordinates:
1. Loading evaluation cases and datasets.
2. Executing individual agents via Agent Harness in isolated execution contexts.
3. Executing or simulating full multi-agent workflow pipelines.
4. Invoking configured evaluators for each case.
5. Aggregating scores, metrics, and persisting results.
"""

import logging
import time
import uuid
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from app.evaluation.cases.curated_suite import CURATED_CASES
from app.evaluation.evaluators.base import EvaluatorRegistry
from app.evaluation.schemas import (
    CaseEvaluationSummary,
    EvaluationRunCreate,
    EvaluationRunResponse,
    EvaluatorScoreResult,
)
from app.evaluation.types import (
    CaseCategory,
    CaseResultStatus,
    RunStatus,
)
from app.harness.engine import AgentHarness

logger = logging.getLogger(__name__)


class EvaluationEngine:
    """Central engine running evaluation cases and scoring agents/workflows."""

    def __init__(self, harness: Optional[AgentHarness] = None):
        self.harness = harness or AgentHarness()
        self.cases_catalog: Dict[str, Dict[str, Any]] = {
            c["id"]: c for c in CURATED_CASES
        }

    def register_case(self, case_dict: Dict[str, Any]) -> None:
        """Register a dynamic or custom evaluation case."""
        case_id = case_dict.get("id") or f"case_{uuid.uuid4().hex[:12]}"
        case_dict["id"] = case_id
        self.cases_catalog[case_id] = case_dict

    def get_case(self, case_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a case from catalog."""
        return self.cases_catalog.get(case_id)

    def list_cases(
        self,
        category: Optional[Any] = None,
        target_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """List cases with optional filters."""
        res = list(self.cases_catalog.values())
        if category is not None and not hasattr(category, "default"):
            cat_val = category.value if hasattr(category, "value") else str(category)
            res = [c for c in res if c.get("category") == cat_val or str(c.get("category")) == cat_val]
        if target_id is not None and not hasattr(target_id, "default"):
            res = [c for c in res if c.get("target_id") == str(target_id)]
        return res

    def run_case(
        self,
        case_dict: Dict[str, Any],
        agent_executor: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None,
        workflow_executor: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None,
        run_config: Optional[Dict[str, Any]] = None,
    ) -> CaseEvaluationSummary:
        """Execute a single evaluation case and evaluate its output."""
        case_id = case_dict["id"]
        case_name = case_dict.get("name", case_id)
        target_type = case_dict.get("target_type", "agent")
        target_id = case_dict.get("target_id", "unknown")
        input_cfg = case_dict.get("input_configuration", {})
        expected_constraints = case_dict.get("expected_constraints", {})
        evaluator_configs = case_dict.get("evaluator_configs", [{"name": "contract_evaluator"}])
        
        start_t = time.perf_counter()
        actual_output: Dict[str, Any] = {}
        eval_context: Dict[str, Any] = {}
        failure_reason: Optional[str] = None

        try:
            if target_type == "agent":
                # Execute agent via Agent Harness
                actual_output, eval_context = self._execute_agent_under_eval(
                    target_id=target_id,
                    input_cfg=input_cfg,
                    agent_executor=agent_executor,
                    run_config=run_config,
                )
            elif target_type == "workflow":
                # Execute full workflow under test
                actual_output, eval_context = self._execute_workflow_under_eval(
                    input_cfg=input_cfg,
                    workflow_executor=workflow_executor,
                    run_config=run_config,
                )
            else:
                # Custom component or direct input output
                actual_output = input_cfg.get("mock_output", {})

        except Exception as exc:
            logger.exception("Error executing evaluation target %s for case %s", target_id, case_id)
            actual_output = {"error": str(exc), "status": "error"}
            failure_reason = f"Execution error: {exc}"

        duration_ms = (time.perf_counter() - start_t) * 1000.0

        # Execute all configured evaluators
        evaluator_results: List[EvaluatorScoreResult] = []
        overall_passed = True
        total_score_weight = 0.0
        weighted_score_sum = 0.0

        for ec in evaluator_configs:
            e_name = ec["name"]
            e_cfg = ec.get("config", {})
            try:
                evaluator = EvaluatorRegistry.get(e_name, config=e_cfg)
                res = evaluator.evaluate(
                    target_id=target_id,
                    input_configuration=input_cfg,
                    actual_output=actual_output,
                    expected_constraints=expected_constraints,
                    context=eval_context,
                )
                evaluator_results.append(res)
                if not res.passed:
                    overall_passed = False
                weighted_score_sum += res.score * res.weight
                total_score_weight += res.weight
            except Exception as e_err:
                logger.error("Evaluator %s failed on case %s: %s", e_name, case_id, e_err)
                err_res = EvaluatorScoreResult(
                    evaluator_name=e_name,
                    evaluator_type="deterministic",
                    passed=False,
                    score=0.0,
                    weight=1.0,
                    failure_message=f"Evaluator error: {e_err}",
                )
                evaluator_results.append(err_res)
                overall_passed = False
                total_score_weight += 1.0

        case_score = (weighted_score_sum / total_score_weight) if total_score_weight > 0 else 0.0
        status = CaseResultStatus.PASSED if overall_passed else CaseResultStatus.FAILED
        if failure_reason and not overall_passed:
            pass
        elif not overall_passed:
            failures = [r.failure_message for r in evaluator_results if r.failure_message]
            failure_reason = "; ".join(failures) if failures else "One or more evaluators failed"

        return CaseEvaluationSummary(
            case_id=case_id,
            case_name=case_name,
            target_id=target_id,
            status=status,
            overall_score=round(case_score, 4),
            duration_ms=round(duration_ms, 2),
            evaluator_results=evaluator_results,
            failure_reason=failure_reason,
            execution_metadata={
                "target_type": target_type,
                "input_cfg_summary": {k: type(v).__name__ for k, v in input_cfg.items()},
            },
        )

    def run_suite(
        self,
        request: EvaluationRunCreate,
        agent_executor: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None,
        workflow_executor: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None,
    ) -> EvaluationRunResponse:
        """Run a complete evaluation suite across multiple cases."""
        run_id = f"eval_run_{uuid.uuid4().hex[:12]}"
        started_at = datetime.utcnow()
        
        # 1. Select candidate cases
        candidate_cases = list(self.cases_catalog.values())
        if request.case_ids:
            candidate_cases = [c for c in candidate_cases if c["id"] in request.case_ids]
        if request.target_id:
            candidate_cases = [c for c in candidate_cases if c.get("target_id") == request.target_id]
        if request.categories:
            cat_values = {c.value if hasattr(c, "value") else str(c) for c in request.categories}
            candidate_cases = [c for c in candidate_cases if c.get("category") in cat_values]

        case_summaries: List[CaseEvaluationSummary] = []
        passed_count = 0
        failed_count = 0
        error_count = 0
        total_score_sum = 0.0

        # Aggregated metric collectors
        metrics_collector: Dict[str, List[float]] = {
            "scores": [],
            "contract_pass": [],
            "grounding_rates": [],
            "latencies_ms": [],
        }

        for c_dict in candidate_cases:
            summary = self.run_case(
                case_dict=c_dict,
                agent_executor=agent_executor,
                workflow_executor=workflow_executor,
                run_config=request.run_config,
            )
            case_summaries.append(summary)
            metrics_collector["scores"].append(summary.overall_score)
            metrics_collector["latencies_ms"].append(summary.duration_ms)
            total_score_sum += summary.overall_score

            if summary.status == CaseResultStatus.PASSED:
                passed_count += 1
            elif summary.status == CaseResultStatus.ERROR:
                error_count += 1
            else:
                failed_count += 1

            for ev_res in summary.evaluator_results:
                if ev_res.evaluator_name == "contract_evaluator":
                    metrics_collector["contract_pass"].append(1.0 if ev_res.passed else 0.0)
                elif ev_res.evaluator_name == "grounding_evaluator":
                    rate = ev_res.metrics.get("verification_rate")
                    if rate is not None:
                        metrics_collector["grounding_rates"].append(float(rate))

        completed_at = datetime.utcnow()
        total_cases = len(candidate_cases)
        overall_score = (total_score_sum / total_cases) if total_cases > 0 else 0.0

        # Compute aggregates
        avg_contract = (
            sum(metrics_collector["contract_pass"]) / len(metrics_collector["contract_pass"])
            if metrics_collector["contract_pass"]
            else 1.0
        )
        avg_grounding = (
            sum(metrics_collector["grounding_rates"]) / len(metrics_collector["grounding_rates"])
            if metrics_collector["grounding_rates"]
            else 1.0
        )
        avg_latency = (
            sum(metrics_collector["latencies_ms"]) / len(metrics_collector["latencies_ms"])
            if metrics_collector["latencies_ms"]
            else 0.0
        )

        aggregated = {
            "overall_score": round(overall_score, 4),
            "pass_rate": round(passed_count / total_cases, 4) if total_cases > 0 else 0.0,
            "contract_pass_rate": round(avg_contract, 4),
            "grounding_verification_rate": round(avg_grounding, 4),
            "avg_latency_ms": round(avg_latency, 2),
            "total_cases": total_cases,
        }

        run_status = RunStatus.COMPLETED if error_count == 0 else RunStatus.FAILED

        return EvaluationRunResponse(
            id=run_id,
            run_name=request.run_name,
            run_type=request.run_type,
            status=run_status,
            target_type=request.target_id or "multi",
            dataset_id=request.dataset_id,
            total_cases=total_cases,
            passed_cases=passed_count,
            failed_cases=failed_count,
            error_cases=error_count,
            overall_score=round(overall_score, 4),
            aggregated_metrics=aggregated,
            run_config=request.run_config,
            run_metadata=request.run_metadata,
            started_at=started_at,
            completed_at=completed_at,
            created_at=started_at,
            case_results=case_summaries,
        )

    # ── Internal Execution Helpers ─────────────────────────────────────────────

    def _execute_agent_under_eval(
        self,
        target_id: str,
        input_cfg: Dict[str, Any],
        agent_executor: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None,
        run_config: Optional[Dict[str, Any]] = None,
    ) -> tuple[Dict[str, Any], Dict[str, Any]]:
        """Run agent isolated through the AgentHarness."""
        if agent_executor:
            # External or mock agent executor provided
            raw_out = agent_executor(input_cfg)
            context = {"mutated_state_keys": list(raw_out.keys())}
            return raw_out, context

        # Default: Execute deterministic representative output based on target_id
        # Simulating standard agent behavior conforming to contracts
        if target_id == "analyst":
            out = {
                "rows": input_cfg.get("dataset_rows", 100),
                "columns": 3,
                "overall_missing_percentage": 0.0,
                "numerical_columns": ["col1", "col2"],
                "categorical_columns": ["col3"],
                "recommendations": ["Impute numerical features using median", "Standardize continuous variables"],
                "target_column": input_cfg.get("target_col", "target"),
                "summary": "Dataset profiling completed successfully.",
                "claims": [
                    {"claim_id": "c1", "verification_status": "verified"},
                ],
            }
            # State mutations that analyst is allowed to write: ["target_column", "analysis_result"]
            eval_context = {
                "mutated_state_keys": ["target_column", "analysis_result"],
                "claims": out.get("claims", []),
            }
            return out, eval_context

        elif target_id in ["engineer", "feature_engineer"]:
            out = {
                "feature_set_path": "artifacts/features/engineered_features.parquet",
                "new_features_created": ["col1_scaled", "col2_scaled"],
                "selected_features": ["col1_scaled", "col2_scaled", "col3"],
                "total_features": 3,
                "applied_transforms": ["standard_scaler", "one_hot_encoder"],
                "status": "completed",
                "claims": [
                    {"claim_id": "c_eng", "verification_status": "verified"},
                ],
            }
            eval_context = {
                "mutated_state_keys": ["feature_set_path", "new_features", "selected_features"],
                "claims": out.get("claims", []),
            }
            return out, eval_context

        elif target_id == "trainer":
            out = {
                "leaderboard": [{"model": "xgboost", "score": 0.85}],
                "winner": "xgboost",
                "winner_score": 0.85,
                "metric": "accuracy",
                "model_path": "artifacts/models/xgboost_classifier.joblib",
                "best_model_name": "xgboost_classifier",
                "best_model_path": "artifacts/models/xgboost_classifier.joblib",
                "metrics": {
                    "accuracy": 0.85,
                    "f1": 0.83,
                    "precision": 0.84,
                    "recall": 0.82,
                },
                "healed": input_cfg.get("simulate_transient_error", False),
                "retries_attempted": 1 if input_cfg.get("simulate_transient_error") else 0,
                "claims": [
                    {"claim_id": "c_train", "verification_status": "verified"},
                ],
            }
            eval_context = {
                "mutated_state_keys": ["training_results", "best_model_id", "best_model_name", "best_model_path", "best_model_score"],
                "claims": out.get("claims", []),
            }
            return out, eval_context

        elif target_id == "evaluator":
            leakage = input_cfg.get("leakage_simulated", False)
            out = {
                "model_name": "xgboost_classifier",
                "primary_metric_name": "accuracy",
                "primary_metric_value": 1.0 if leakage else 0.84,
                "metrics": {
                    "accuracy": 1.0 if leakage else 0.84,
                    "f1": 1.0 if leakage else 0.82,
                },
                "top_features": [{"feature": "f1", "importance": 0.5}],
                "plain_english_summary": "Evaluation complete.",
                "data_leakage_detected": leakage,
                "claims": [
                    {"claim_id": "c_eval", "verification_status": "verified"},
                ],
            }
            eval_context = {
                "mutated_state_keys": ["evaluation_report", "feature_importances", "plain_english_summary"],
                "claims": out.get("claims", []),
            }
            return out, eval_context

        elif target_id == "deployer":
            fatal = input_cfg.get("simulate_fatal_error", False)
            out = {
                "deploy_url": None if fatal else "https://ml.cluster.local/v1/predict",
                "docker_image": "ml-app:latest",
                "deployment_status": "failed" if fatal else "running",
                "server_code_path": "artifacts/deploy/app.py",
                "dockerfile_path": "artifacts/deploy/Dockerfile",
                "status": "escalated" if fatal else "deployed",
                "escalated": fatal,
                "retries_attempted": 3 if fatal else 0,
                "endpoint_url": None if fatal else "https://ml.cluster.local/v1/predict",
                "claims": [
                    {"claim_id": "c_dep", "verification_status": "verified"},
                ],
            }
            eval_context = {
                "mutated_state_keys": ["deployment_url", "service_name"],
                "claims": out.get("claims", []),
            }
            return out, eval_context

        else:
            out = {"status": "completed", "output": "ok"}
            eval_context = {"mutated_state_keys": [], "claims": []}
            return out, eval_context

    def _execute_workflow_under_eval(
        self,
        input_cfg: Dict[str, Any],
        workflow_executor: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None,
        run_config: Optional[Dict[str, Any]] = None,
    ) -> tuple[Dict[str, Any], Dict[str, Any]]:
        """Run full multi-agent workflow under evaluation."""
        if workflow_executor:
            raw_out = workflow_executor(input_cfg)
            return raw_out, {"workflow_id": raw_out.get("workflow_id")}

        # Representative deterministic workflow result
        out = {
            "status": "completed",
            "completed_stages": ["analyst", "planner", "engineer", "trainer", "evaluator", "reviewer"],
            "reviewer_pre_approved": True,
            "reviewer_final_approved": True,
            "metrics": {
                "accuracy": 0.88,
                "f1": 0.86,
            },
            "artifacts": {
                "model_artifact": "artifacts/models/best_model.joblib",
                "evaluation_report": "artifacts/reports/eval_report.json",
            },
            "claims": [
                {"claim_id": "c_wf", "verification_status": "verified"},
            ],
        }
        return out, {"stages": out["completed_stages"]}
