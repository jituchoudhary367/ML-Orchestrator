"""Comprehensive unit and integration test suite for the Phase 3 Evaluation Engine.

Tests:
1. Evaluator Registry and discovery.
2. Contract Evaluator (valid vs missing fields vs illegal mutations).
3. ML Quality Evaluator (classification, regression, leakage detection).
4. Grounding Evaluator (verified vs unverified vs contradicted claims).
5. Reliability Evaluator (SelfHealer recovery, retry exhaustion, budget limits).
6. Workflow Evaluator (stage completion, reviewer approvals, artifacts).
7. Evaluation Engine (single case execution, suite execution, filters).
8. Baseline Management and Regression Detector (tolerances, regressions).
9. Quality Gates Engine (PASS, WARN, FAIL decisions, blocking rules).
10. FastAPI Evaluation Endpoints via TestClient.
"""

import pytest
from fastapi.testclient import TestClient

from app.api.router import api_router
from app.evaluation.baselines import BaselineManager, RegressionDetector
from app.evaluation.cases.curated_suite import CURATED_CASES
from app.evaluation.engine import EvaluationEngine
from app.evaluation.evaluators.base import EvaluatorRegistry
from app.evaluation.evaluators.contract_evaluator import ContractEvaluator
from app.evaluation.evaluators.grounding_evaluator import GroundingEvaluator
from app.evaluation.evaluators.ml_quality_evaluator import MLQualityEvaluator
from app.evaluation.evaluators.reliability_evaluator import ReliabilityEvaluator
from app.evaluation.evaluators.workflow_evaluator import WorkflowEvaluator
from app.evaluation.quality_gates import QualityGateEngine
from app.evaluation.schemas import (
    BaselineCreate,
    EvaluationRunCreate,
    QualityGateCreate,
)
from app.evaluation.types import (
    CaseCategory,
    CaseResultStatus,
    GateDecision,
    RegressionStatus,
)
from fastapi import FastAPI


@pytest.fixture
def eval_client():
    from fastapi import FastAPI
    from app.api.evaluation import router as eval_router
    app = FastAPI()
    app.include_router(eval_router, prefix="/api/v1")
    return TestClient(app)


# ── 1. Evaluator Registry Tests ───────────────────────────────────────────────

def test_evaluator_registry():
    evaluators = EvaluatorRegistry.list_evaluators()
    names = [e["name"] for e in evaluators]
    assert "contract_evaluator" in names
    assert "ml_quality_evaluator" in names
    assert "grounding_evaluator" in names
    assert "reliability_evaluator" in names
    assert "workflow_evaluator" in names


# ── 2. Contract Evaluator Tests ───────────────────────────────────────────────

def test_contract_evaluator_analyst_valid():
    evaluator = ContractEvaluator()
    output = {
        "rows": 100,
        "columns": 2,
        "overall_missing_percentage": 0.0,
        "numerical_columns": ["f1"],
        "categorical_columns": ["f2"],
        "recommendations": ["Scale features"],
        "target_column": "target",
    }
    res = evaluator.evaluate(
        target_id="analyst",
        input_configuration={},
        actual_output=output,
        expected_constraints={},
    )
    assert res.passed is True
    assert res.score == 1.0


def test_contract_evaluator_analyst_missing_required_fields():
    evaluator = ContractEvaluator()
    output = {
        "rows": 100,
        "columns": 2,
    }
    res = evaluator.evaluate(
        target_id="analyst",
        input_configuration={},
        actual_output=output,
        expected_constraints={},
    )
    assert res.passed is False
    assert res.score < 1.0
    assert "missing required field" in res.failure_message


def test_contract_evaluator_unauthorized_state_mutation():
    evaluator = ContractEvaluator()
    output = {
        "rows": 100,
        "columns": 2,
        "overall_missing_percentage": 0.0,
        "numerical_columns": ["f1"],
        "categorical_columns": ["f2"],
        "recommendations": ["Scale features"],
    }
    context = {"mutated_state_keys": ["target_column", "unauthorized_admin_key"]}
    res = evaluator.evaluate(
        target_id="analyst",
        input_configuration={},
        actual_output=output,
        expected_constraints={},
        context=context,
    )
    assert res.passed is False
    assert "Unauthorized state mutation" in res.failure_message


# ── 3. ML Quality Evaluator Tests ─────────────────────────────────────────────

def test_ml_quality_evaluator_passing_thresholds():
    evaluator = MLQualityEvaluator()
    output = {
        "metrics": {"accuracy": 0.88, "f1": 0.85, "precision": 0.86},
        "model_path": "models/best.joblib",
    }
    constraints = {
        "min_metrics": {"accuracy": 0.80, "f1": 0.75},
        "require_model_artifact": True,
        "check_leakage": True,
    }
    res = evaluator.evaluate(
        target_id="trainer",
        input_configuration={},
        actual_output=output,
        expected_constraints=constraints,
    )
    assert res.passed is True
    assert res.score == 1.0


def test_ml_quality_evaluator_failing_threshold():
    evaluator = MLQualityEvaluator()
    output = {
        "metrics": {"accuracy": 0.65, "f1": 0.60},
    }
    constraints = {
        "min_metrics": {"accuracy": 0.80, "f1": 0.75},
    }
    res = evaluator.evaluate(
        target_id="trainer",
        input_configuration={},
        actual_output=output,
        expected_constraints=constraints,
    )
    assert res.passed is False
    assert "below minimum required" in res.failure_message


def test_ml_quality_evaluator_leakage_and_perfect_score():
    evaluator = MLQualityEvaluator()
    output = {
        "metrics": {"accuracy": 1.0, "f1": 1.0},
        "data_leakage_detected": True,
    }
    constraints = {
        "check_leakage": True,
        "disallow_perfect_score": True,
    }
    res = evaluator.evaluate(
        target_id="trainer",
        input_configuration={},
        actual_output=output,
        expected_constraints=constraints,
    )
    assert res.passed is False
    assert "Data leakage was detected" in res.failure_message


# ── 4. Grounding Evaluator Tests ──────────────────────────────────────────────

def test_grounding_evaluator_verified():
    evaluator = GroundingEvaluator()
    output = {
        "claims": [
            {"claim_id": "c1", "verification_status": "verified"},
            {"claim_id": "c2", "verification_status": "verified"},
        ]
    }
    constraints = {
        "grounding_requirements": {
            "min_verification_rate": 1.0,
            "allow_unverified": False,
        }
    }
    res = evaluator.evaluate(
        target_id="analyst",
        input_configuration={},
        actual_output=output,
        expected_constraints=constraints,
    )
    assert res.passed is True
    assert res.score == 1.0
    assert res.metrics["verification_rate"] == 1.0


def test_grounding_evaluator_unverified_rejection():
    evaluator = GroundingEvaluator()
    output = {
        "claims": [
            {"claim_id": "c1", "verification_status": "verified"},
            {"claim_id": "c2", "verification_status": "unverified"},
        ]
    }
    constraints = {
        "grounding_requirements": {
            "min_verification_rate": 1.0,
            "allow_unverified": False,
        }
    }
    res = evaluator.evaluate(
        target_id="analyst",
        input_configuration={},
        actual_output=output,
        expected_constraints=constraints,
    )
    assert res.passed is False
    assert "unverified claim(s) present" in res.failure_message


# ── 5. Reliability Evaluator Tests ────────────────────────────────────────────

def test_reliability_evaluator_self_healer_recovery():
    evaluator = ReliabilityEvaluator()
    output = {
        "healed": True,
        "retries_attempted": 1,
        "duration_ms": 1200,
    }
    constraints = {
        "max_retries": 3,
        "expected_self_healer_recovery": True,
        "max_duration_ms": 5000,
    }
    res = evaluator.evaluate(
        target_id="trainer",
        input_configuration={},
        actual_output=output,
        expected_constraints=constraints,
    )
    assert res.passed is True
    assert res.score == 1.0


def test_reliability_evaluator_retry_limit_exceeded():
    evaluator = ReliabilityEvaluator()
    output = {
        "retries_attempted": 5,
    }
    constraints = {
        "max_retries": 3,
    }
    res = evaluator.evaluate(
        target_id="trainer",
        input_configuration={},
        actual_output=output,
        expected_constraints=constraints,
    )
    assert res.passed is False
    assert "Retry limit exceeded" in res.failure_message


# ── 6. Workflow Evaluator Tests ───────────────────────────────────────────────

def test_workflow_evaluator_successful_pipeline():
    evaluator = WorkflowEvaluator()
    output = {
        "status": "completed",
        "completed_stages": ["analyst", "planner", "engineer", "trainer", "evaluator", "reviewer"],
        "reviewer_pre_approved": True,
        "reviewer_final_approved": True,
        "artifacts": {"model_artifact": "path/model.pkl"},
    }
    constraints = {
        "expected_workflow_status": "completed",
        "required_stages": ["analyst", "trainer", "reviewer"],
        "expected_reviewer_final_approved": True,
        "required_artifacts": ["model_artifact"],
    }
    res = evaluator.evaluate(
        target_id="full_workflow",
        input_configuration={},
        actual_output=output,
        expected_constraints=constraints,
    )
    assert res.passed is True
    assert res.score == 1.0


# ── 7. Evaluation Engine Execution Tests ──────────────────────────────────────

def test_evaluation_engine_run_curated_suite():
    engine = EvaluationEngine()
    req = EvaluationRunCreate(
        run_name="Test Curated Suite",
        categories=[CaseCategory.GOLDEN],
    )
    run_res = engine.run_suite(req)
    assert run_res.total_cases > 0
    assert run_res.passed_cases > 0
    assert run_res.overall_score > 0.80
    assert "contract_pass_rate" in run_res.aggregated_metrics
    assert run_res.aggregated_metrics["contract_pass_rate"] == 1.0


def test_evaluation_engine_run_single_case():
    engine = EvaluationEngine()
    case = engine.get_case("case_golden_clean_classification")
    assert case is not None
    summary = engine.run_case(case)
    assert summary.status == CaseResultStatus.PASSED
    assert summary.overall_score >= 0.90


# ── 8. Baseline & Regression Detection Tests ──────────────────────────────────

def test_baseline_creation_and_regression_detection():
    engine = EvaluationEngine()
    req = EvaluationRunCreate(run_name="Baseline Candidate Run", categories=[CaseCategory.GOLDEN])
    run_1 = engine.run_suite(req)

    manager = BaselineManager()
    bl_create = BaselineCreate(name="v1.0-release-baseline", run_id=run_1.id)
    baseline = manager.create_baseline(bl_create, run_1)

    assert baseline.name == "v1.0-release-baseline"
    assert "contract_pass_rate" in baseline.baseline_metrics

    # Compare identical run -> NO_REGRESSION
    rep_1 = RegressionDetector.compare(current_run=run_1, baseline=baseline)
    assert rep_1.overall_status == RegressionStatus.NO_REGRESSION

    # Simulate regressed run
    regressed_run = run_1.copy(deep=True)
    regressed_run.aggregated_metrics["contract_pass_rate"] = 0.80  # Broken contract
    rep_2 = RegressionDetector.compare(current_run=regressed_run, baseline=baseline)
    assert rep_2.overall_status == RegressionStatus.CRITICAL_REGRESSION


# ── 9. Quality Gates Engine Tests ─────────────────────────────────────────────

def test_quality_gate_evaluation():
    engine = EvaluationEngine()
    req = EvaluationRunCreate(run_name="Gate Test Run", categories=[CaseCategory.GOLDEN])
    run = engine.run_suite(req)

    gate_engine = QualityGateEngine()
    gate_res = gate_engine.evaluate_gate(gate_id="default_gate", current_run=run)

    assert gate_res.decision in [GateDecision.PASS, GateDecision.WARN]
    assert gate_res.overall_passed is True

    # Test broken gate
    broken_run = run.copy(deep=True)
    broken_run.aggregated_metrics["contract_pass_rate"] = 0.50
    broken_res = gate_engine.evaluate_gate(gate_id="default_gate", current_run=broken_run)
    assert broken_res.decision == GateDecision.FAIL
    assert broken_res.overall_passed is False
    assert len(broken_res.violations) > 0


# ── 10. FastAPI API Endpoints Tests ───────────────────────────────────────────

def test_api_list_evaluators():
    from app.api.evaluation import list_evaluators
    evaluators = list_evaluators()
    assert len(evaluators) >= 5
    names = [e["name"] for e in evaluators]
    assert "contract_evaluator" in names


def test_api_list_cases():
    from app.api.evaluation import list_cases
    cases = list_cases(category=None, target_id=None)
    assert len(cases) >= len(CURATED_CASES)


def test_api_run_single_case():
    from app.api.evaluation import execute_single_case
    res = execute_single_case("case_golden_clean_classification")
    assert res.case_id == "case_golden_clean_classification"
    assert res.status == CaseResultStatus.PASSED


def test_api_execute_suite():
    from app.api.evaluation import execute_evaluation_run
    req = EvaluationRunCreate(
        run_name="Direct API Suite Run",
        categories=[CaseCategory.GOLDEN],
    )
    res = execute_evaluation_run(req)
    assert res.total_cases > 0
    assert res.status == "completed"


def test_api_quality_gates():
    from app.api.evaluation import list_quality_gates
    gates = list_quality_gates()
    assert len(gates) >= 1
    assert gates[0].id == "default_gate"
