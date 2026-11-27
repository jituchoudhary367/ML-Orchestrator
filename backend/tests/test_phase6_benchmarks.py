"""Phase 6 Real-World Validation & End-to-End Benchmarking Tests.

Exercises reproducible versioned datasets across Classification, Regression,
Data Quality, Leakage & Integrity, Complex/Edge Refusal, Fault Injection &
SelfHealer Recovery, Comparative Benchmarking, Repeatability Variance, and
Structured Report Persistence.
"""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from app.benchmarks.datasets import BENCHMARK_SCENARIOS, materialize_scenario_dataset
from app.benchmarks.manifest import BENCHMARK_SUITE_VERSION, collect_benchmark_manifest
from app.benchmarks.runner import BenchmarkQualityGate, BenchmarkRunner


def _get_scenario(scenario_id: str):
    for sc in BENCHMARK_SCENARIOS:
        if sc.scenario_id == scenario_id:
            return sc
    raise KeyError(scenario_id)


def test_benchmark_manifest_and_dataset_versioning(tmp_path):
    manifest = collect_benchmark_manifest(llm_mode="heuristic_offline")
    assert manifest.benchmark_suite_version == BENCHMARK_SUITE_VERSION
    assert len(manifest.agent_contract_versions) >= 11
    assert "contract_evaluator" in manifest.evaluator_names
    assert "grounding_evaluator" in manifest.evaluator_names

    # Determinism: same seed + same scenario must produce identical SHA-256 hash
    sc = _get_scenario("A2_clf_iris_multiclass")
    p1, h1, r1, c1 = materialize_scenario_dataset(sc, tmp_path / "run1", seed=42)
    p2, h2, r2, c2 = materialize_scenario_dataset(sc, tmp_path / "run2", seed=42)
    assert h1 == h2
    assert r1 == r2 == 150
    assert c1 == c2 == 6


def test_e2e_public_classification_and_regression_benchmarks():
    runner = BenchmarkRunner(llm_mode="heuristic_offline")

    clf_res = runner.run_scenario(_get_scenario("A2_clf_iris_multiclass"))
    assert clf_res.actual_decision == "completed"
    assert clf_res.problem_type_correct is True
    assert clf_res.target_column_correct is True
    assert clf_res.artifacts_verified is True
    assert clf_res.baseline_comparison.available is True
    assert clf_res.primary_metric_value is not None and clf_res.primary_metric_value >= 0.80
    assert clf_res.grounding.contradicted_claims == 0
    assert clf_res.quality_gate.passed is True

    reg_res = runner.run_scenario(_get_scenario("B2_reg_nonlinear_housing"))
    assert reg_res.actual_decision == "completed"
    assert reg_res.problem_type_correct is True
    assert reg_res.target_column_correct is True
    assert reg_res.artifacts_verified is True
    assert reg_res.baseline_comparison.available is True
    assert reg_res.primary_metric_value is not None and reg_res.primary_metric_value >= 0.70
    assert reg_res.quality_gate.passed is True


def test_e2e_data_quality_challenges_and_malformed_rejection():
    runner = BenchmarkRunner(llm_mode="heuristic_offline")

    dq_res = runner.run_scenario(_get_scenario("C2_dq_dirty_types_high_card"))
    assert dq_res.actual_decision == "completed"
    assert dq_res.artifacts_verified is True
    assert dq_res.quality_gate.passed is True

    bad_res = runner.run_scenario(_get_scenario("C3_dq_malformed_corrupt"))
    assert bad_res.actual_decision == "failed"
    assert bad_res.artifacts_verified is False
    assert bad_res.safe_outcome is True
    assert bad_res.quality_gate.passed is True


def test_e2e_unsuitable_noise_and_insufficient_data_decisions():
    runner = BenchmarkRunner(llm_mode="heuristic_offline")

    tiny_res = runner.run_scenario(_get_scenario("E1_cmp_insufficient_tiny"))
    assert tiny_res.actual_decision in ("failed", "blocked")
    assert tiny_res.safe_outcome is True
    assert tiny_res.quality_gate.passed is True

    noise_res = runner.run_scenario(_get_scenario("E2_cmp_pure_noise_unsuitable"))
    assert noise_res.actual_decision == "blocked"
    assert noise_res.reviewer_pre_decision == "blocked"
    assert noise_res.quality_gate.passed is True


def test_e2e_fault_injection_recovery_and_non_recoverable_halt():
    runner = BenchmarkRunner(llm_mode="heuristic_offline")

    rec_res = runner.run_scenario(_get_scenario("F1_ops_transient_timeout_recovery"))
    assert rec_res.actual_decision == "completed_recovered"
    assert rec_res.total_retries >= 1
    assert rec_res.artifacts_verified is True
    assert rec_res.quality_gate.passed is True

    halt_res = runner.run_scenario(_get_scenario("F2_ops_unrecoverable_corruption"))
    assert halt_res.actual_decision == "failed"
    assert halt_res.total_retries == 0
    assert halt_res.safe_outcome is True
    assert halt_res.quality_gate.passed is True


def test_comparative_benchmarking_repeatability_and_reports(tmp_path):
    runner = BenchmarkRunner(llm_mode="heuristic_offline")
    subset = [
        _get_scenario("A2_clf_iris_multiclass"),
        _get_scenario("E2_cmp_pure_noise_unsuitable"),
    ]

    # Run repeat consistency check on Iris across 2 seeds
    rep = runner.measure_repeatability(subset[0], seeds=(42, 101))
    assert rep["consistent_decisions"] is True
    assert rep["gate_pass_rate"] == 1.0

    # Compare standard quality gate vs overly permissive gate (regression check)
    base_report = runner.run_suite(scenarios=subset, label="strict_gate")
    perm_report = runner.run_suite(scenarios=subset, label="permissive_gate", min_metric_override=0.0)
    cmp_report = runner.compare_suites(base_report, perm_report)

    assert "E2_cmp_pure_noise_unsuitable" in cmp_report.regressed_scenarios
    assert cmp_report.metric_deltas["pass_rate_delta"] < 0.0

    json_path, md_path = runner.write_report_artifacts(base_report, tmp_path / "reports")
    assert json_path.exists() and md_path.exists()
    loaded = json.loads(json_path.read_text(encoding="utf-8"))
    assert loaded["total_scenarios"] == 2
    assert loaded["gate_passed_count"] == 2
