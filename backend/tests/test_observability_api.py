"""Comprehensive tests for Phase 4 Observability backend instrumentation, APIs, RBAC, and redaction."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.database.models  # noqa: F401
from app.database.base import Base
from app.database.models.evaluation import EvaluationRunModel, QualityGateResultModel
from app.database.models.evidence import ClaimModel, EvidenceModel, ProvenanceEdgeModel
from app.database.models.harness import AgentExecutionRecord
from app.database.models.project import Project
from app.database.models.user import Team, User, UserRole
from app.harness.session import LLMCallRecord
from app.harness.telemetry import ExecutionTelemetry, TelemetryEmitter
from app.harness.tool_gateway import ToolExecutionRecord
from app.harness.types import ExecutionOutcome, FailureCategory, ValidationStatus
from app.harness.validation import ValidationResult
from app.observability.alerts import AlertEvaluationService
from app.observability.pricing import calculate_llm_cost, list_pricing_catalog
from app.observability.service import ObservabilityService
from app.observability.system_health import get_system_health_snapshot


@pytest.fixture
def obs_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def seeded_env(obs_db):
    team_a = Team(id="team_a", name="Team Alpha")
    team_b = Team(id="team_b", name="Team Beta")
    obs_db.add_all([team_a, team_b])

    admin = User(id="u_admin", email="admin@ml.ai", name="Admin", role=UserRole.admin)
    lead_a = User(id="u_lead_a", email="leada@ml.ai", name="Lead A", role=UserRole.team_lead, team_id="team_a")
    viewer_a = User(id="u_view_a", email="viewa@ml.ai", name="View A", role=UserRole.viewer, team_id="team_a")
    user_b = User(id="u_ds_b", email="dsb@ml.ai", name="DS B", role=UserRole.data_scientist, team_id="team_b")
    obs_db.add_all([admin, lead_a, viewer_a, user_b])

    proj_a = Project(
        id="proj_a",
        name="Churn Prediction Alpha",
        objective="Predict customer churn",
        status="completed",
        owner_id="u_lead_a",
        team_id="team_a",
    )
    proj_b = Project(
        id="proj_b",
        name="Secret Beta Model",
        objective="Predict beta revenue",
        status="failed",
        owner_id="u_ds_b",
        team_id="team_b",
    )
    obs_db.add_all([proj_a, proj_b])
    obs_db.flush()

    now = datetime.now(timezone.utc).replace(tzinfo=None)

    # Sequential execution 1: planner
    TelemetryEmitter.emit(
        ExecutionTelemetry(
            workflow_id="wf_alpha_1",
            trace_id="trace_alpha_1",
            execution_id="exec_p1",
            project_id="proj_a",
            agent_id="planner",
            agent_version="1.0.0",
            attempt=0,
            status=ExecutionOutcome.SUCCEEDED,
            started_at=now - timedelta(seconds=30),
            completed_at=now - timedelta(seconds=25),
            duration_seconds=5.0,
            llm_calls_count=1,
            prompt_tokens=1000,
            completion_tokens=500,
            total_tokens=1500,
            estimated_cost_usd=0.00045,
            llm_records=[
                {
                    "call_id": "llm_1",
                    "provider": "openai",
                    "model": "gpt-4o-mini",
                    "prompt_version": "v1",
                    "prompt_tokens": 1000,
                    "completion_tokens": 500,
                    "total_tokens": 1500,
                    "cost_usd": 0.00045,
                    "cost_source": "estimated_pricing_table",
                    "duration_ms": 420.0,
                    "started_at": (now - timedelta(seconds=29)).isoformat(),
                    "status": "success",
                    "prompt_preview": "Use api_key=sk-1234567890abcdef1234",
                    "response_preview": "Plan ready",
                }
            ],
            tool_records=[
                ToolExecutionRecord(
                    tool_call_id="tc_1",
                    tool_name="data_read",
                    agent_id="planner",
                    execution_id="exec_p1",
                    trace_id="trace_alpha_1",
                    status="success",
                    duration_ms=120.0,
                    sanitized_args={"api_key": "sk-secret1234567890123", "rows": 100},
                )
            ],
            validation_result=ValidationResult(
                status=ValidationStatus.VALID,
                checked_rules=["output_schema", "required_output_fields"],
                evidence_verified=True,
            ),
            state_mutation_summary={"changed_fields": ["problem_type", "execution_plan"]},
        ),
        db=obs_db,
        emit_outbox=False,
    )

    # Parallel executions 2a & 2b (overlapping timestamps) + failure & recovery on trainer
    TelemetryEmitter.emit(
        ExecutionTelemetry(
            workflow_id="wf_alpha_1",
            trace_id="trace_alpha_1",
            execution_id="exec_t0",
            project_id="proj_a",
            agent_id="trainer",
            agent_version="1.0.0",
            attempt=0,
            status=ExecutionOutcome.FAILED,
            started_at=now - timedelta(seconds=20),
            completed_at=now - timedelta(seconds=15),
            duration_seconds=5.0,
            failure_category=FailureCategory.RESOURCE_EXHAUSTION,
            error_message="MemoryError with token Bearer eyJhbGciOiJIUzI1NiJ9",
            recovery_outcome={
                "failure_detected": True,
                "repair_attempted": True,
                "repair_accepted": True,
                "repair_rejected": False,
                "fix_id": "switch_to_dask",
                "source": "rule_based",
            },
        ),
        db=obs_db,
        emit_outbox=False,
    )
    TelemetryEmitter.emit(
        ExecutionTelemetry(
            workflow_id="wf_alpha_1",
            trace_id="trace_alpha_1",
            execution_id="exec_t1",
            parent_execution_id="exec_t0",
            project_id="proj_a",
            agent_id="trainer",
            agent_version="1.0.0",
            attempt=1,
            retry_count=1,
            status=ExecutionOutcome.SUCCEEDED,
            started_at=now - timedelta(seconds=14),
            completed_at=now - timedelta(seconds=5),
            duration_seconds=9.0,
            validation_result=ValidationResult(
                status=ValidationStatus.VALID,
                checked_rules=["best_model_artifact_exists"],
                evidence_verified=True,
            ),
        ),
        db=obs_db,
        emit_outbox=False,
    )
    # Genuinely overlapping sibling execution (analyst overlapping trainer)
    TelemetryEmitter.emit(
        ExecutionTelemetry(
            workflow_id="wf_alpha_1",
            trace_id="trace_alpha_1",
            execution_id="exec_a_parallel",
            project_id="proj_a",
            agent_id="analyst",
            agent_version="1.0.0",
            attempt=0,
            status=ExecutionOutcome.SUCCEEDED,
            started_at=now - timedelta(seconds=18),
            completed_at=now - timedelta(seconds=12),
            duration_seconds=6.0,
        ),
        db=obs_db,
        emit_outbox=False,
    )

    # Project B execution (should be invisible to team_a users)
    TelemetryEmitter.emit(
        ExecutionTelemetry(
            workflow_id="wf_beta_1",
            trace_id="trace_beta_1",
            execution_id="exec_b1",
            project_id="proj_b",
            agent_id="evaluator",
            agent_version="1.0.0",
            attempt=0,
            status=ExecutionOutcome.FAILED,
            started_at=now - timedelta(seconds=10),
            completed_at=now - timedelta(seconds=8),
            duration_seconds=2.0,
            failure_category=FailureCategory.POLICY_VIOLATION,
            error_message="Policy violation in beta",
        ),
        db=obs_db,
        emit_outbox=False,
    )

    # Evidence & Claims
    ev = EvidenceModel(
        evidence_id="ev_1",
        evidence_type="dataset_profile",
        source_type="dataset",
        source_identifier="churn.csv",
        workflow_id="wf_alpha_1",
        project_id="proj_a",
        agent_id="analyst",
        execution_id="exec_a_parallel",
        sha256_hash="abc123",
        verification_status="verified",
    )
    cl_ok = ClaimModel(
        claim_id="cl_1",
        statement="Dataset has 1000 rows",
        claim_type="observed_fact",
        workflow_id="wf_alpha_1",
        project_id="proj_a",
        agent_id="analyst",
        execution_id="exec_a_parallel",
        verification_status="verified",
        evidence_refs_json=json.dumps(["ev_1"]),
    )
    cl_bad = ClaimModel(
        claim_id="cl_2",
        statement="Accuracy is 99.9%",
        claim_type="ml_metric_claim",
        workflow_id="wf_alpha_1",
        project_id="proj_a",
        agent_id="trainer",
        execution_id="exec_t1",
        verification_status="contradicted",
        evidence_refs_json=json.dumps(["ev_1"]),
    )
    edge = ProvenanceEdgeModel(
        edge_id="edge_1",
        workflow_id="wf_alpha_1",
        project_id="proj_a",
        source_node_type="dataset",
        source_node_id="ds_1",
        target_node_type="claim",
        target_node_id="cl_1",
        relationship_type="supports",
    )
    obs_db.add_all([ev, cl_ok, cl_bad, edge])

    # Evaluation run & failed gate
    ev_run = EvaluationRunModel(
        id="eval_run_obs_1",
        run_name="Nightly Regression Suite",
        run_type="suite",
        status="completed",
        target_type="multi",
        total_cases=4,
        passed_cases=3,
        failed_cases=1,
        error_cases=0,
        overall_score=0.75,
        aggregated_metrics={"contract_pass_rate": 0.75},
    )
    obs_db.add(ev_run)
    obs_db.flush()

    obs_db.add(
        QualityGateResultModel(
            id="qgr_1",
            gate_id="default_gate",
            run_id="eval_run_obs_1",
            decision="FAIL",
            overall_passed=False,
            rule_results=[],
            violations=["contract_pass_rate < 1.0"],
            warnings=[],
        )
    )
    obs_db.commit()

    return {"admin": admin, "lead_a": lead_a, "viewer_a": viewer_a, "user_b": user_b}


def test_pricing_catalog_never_fabricates_unknown_costs():
    c_paid, src_paid = calculate_llm_cost("openai", "gpt-4o-mini", 1_000_000, 1_000_000)
    assert c_paid == pytest.approx(0.75)
    assert src_paid == "estimated_pricing_table"

    c_free, src_free = calculate_llm_cost("openrouter", "moonshotai/kimi-k2.6:free", 5000, 1000)
    assert c_free == 0.0
    assert src_free == "free_tier"

    c_local, src_local = calculate_llm_cost("ollama", "llama3:latest", 5000, 1000)
    assert c_local == 0.0
    assert src_local == "local_inference"

    c_unk, src_unk = calculate_llm_cost("custom_vendor", "mystery-99b", 1000, 500)
    assert c_unk is None
    assert src_unk == "unavailable"
    assert list_pricing_catalog()["version"] == "2026-11-01"


def test_overview_kpis_rbac_and_unavailable_distinction(obs_db, seeded_env):
    svc = ObservabilityService(obs_db)

    admin_ov = svc.get_overview(seeded_env["admin"], time_range="24h")
    assert admin_ov["workflows"]["total"] == 2  # wf_alpha_1 and wf_beta_1
    assert admin_ov["workflows"]["p95_supported"] is False
    assert admin_ov["workflows"]["p95_duration_seconds"] is None  # < 5 runs -> not fabricated
    assert admin_ov["agents"]["total_executions"] == 5
    assert admin_ov["reliability"]["critical_policy_violations"] == 1
    assert admin_ov["grounding_and_quality"]["verified_claims"] == 1
    assert admin_ov["grounding_and_quality"]["contradicted_claims"] == 1
    assert admin_ov["grounding_and_quality"]["quality_gate_failures"] == 1
    assert admin_ov["llm_and_resources"]["estimated_cost_usd"] == pytest.approx(0.00045)

    # Team A lead should only see Project A (1 workflow, 4 executions, 0 policy violations)
    lead_ov = svc.get_overview(seeded_env["lead_a"], time_range="24h")
    assert lead_ov["workflows"]["total"] == 1
    assert lead_ov["agents"]["total_executions"] == 4
    assert lead_ov["reliability"]["critical_policy_violations"] == 0


def test_trace_explorer_filtering_waterfall_parallel_and_redaction(obs_db, seeded_env):
    svc = ObservabilityService(obs_db)

    # Filter by provider
    res = svc.list_traces(seeded_env["lead_a"], provider="openai")
    assert res["total"] == 1
    assert res["items"][0]["workflow_id"] == "wf_alpha_1"
    assert res["items"][0]["self_healed"] is True

    # Cross-tenant trace access blocked for lead_a
    with pytest.raises(HTTPException) as exc:
        svc.get_trace_detail(seeded_env["lead_a"], "wf_beta_1")
    assert exc.value.status_code == 403

    # Viewer cannot see prompt previews even if include_prompts=True
    viewer_detail = svc.get_trace_detail(seeded_env["viewer_a"], "wf_alpha_1", include_prompts=True)
    assert viewer_detail["prompts_included"] is False
    planner_exec = next(e for e in viewer_detail["executions"] if e["execution_id"] == "exec_p1")
    assert "prompt_preview" not in planner_exec["llm_calls"][0]
    assert planner_exec["tool_calls"][0]["sanitized_args"]["api_key"] == "***REDACTED***"

    # Team Lead can see redacted prompt previews
    lead_detail = svc.get_trace_detail(seeded_env["lead_a"], "wf_alpha_1", include_prompts=True)
    assert lead_detail["prompts_included"] is True
    planner_exec_lead = next(e for e in lead_detail["executions"] if e["execution_id"] == "exec_p1")
    assert "***REDACTED" in planner_exec_lead["llm_calls"][0]["prompt_preview"]

    # Check parallel overlap detection: exec_t0 ([-20,-15]) & exec_a_parallel ([-18,-12]) overlap
    spans_by_id = {s["span_id"]: s for s in lead_detail["spans"]}
    assert spans_by_id["exec_t0"]["is_parallel"] is True
    assert spans_by_id["exec_a_parallel"]["is_parallel"] is True
    assert spans_by_id["exec_p1"]["is_parallel"] is False
    # Retry child should NOT be falsely marked parallel to sibling unless overlapping
    assert spans_by_id["exec_t1"]["parent_span_id"] == "exec_t0"
    assert spans_by_id["exec_t1"]["span_type"] == "retry"


def test_agent_grounding_self_healing_eval_cost_analytics(obs_db, seeded_env):
    svc = ObservabilityService(obs_db)

    # Agent analytics
    perf = svc.get_agent_performance(seeded_env["lead_a"], time_range="7d")
    by_id = {a["agent_id"]: a for a in perf["agents"]}
    assert by_id["trainer"]["execution_volume"] == 2
    assert by_id["trainer"]["retry_frequency"] == 0.5
    assert by_id["planner"]["llm_calls_count"] == 1
    assert by_id["planner"]["p95_duration_seconds"] is None  # insufficient sample

    # Grounding analytics distinguishes coverage (100% cited) vs verification (50% verified)
    ground = svc.get_grounding_analytics(seeded_env["lead_a"], time_range="7d")
    assert ground["summary"]["evidence_coverage_rate"] == 1.0
    assert ground["summary"]["claim_verification_rate"] == 0.5
    assert ground["summary"]["contradicted_claims"] == 1

    # Self-healing distinguishes recovery_verified
    heal = svc.get_self_healing_analytics(seeded_env["lead_a"], time_range="7d")
    assert heal["summary"]["recovery_attempts"] == 1
    assert heal["summary"]["recovery_verified"] == 1
    assert heal["events"]["items"][0]["lifecycle_stage"] == "recovery_verified"

    # Evaluation analytics
    ev_an = svc.get_evaluation_analytics(seeded_env["admin"], time_range="30d")
    assert ev_an["total"] == 1
    assert ev_an["quality_gate_results"][0]["decision"] == "FAIL"

    # Cost analytics
    costs = svc.get_cost_analytics(seeded_env["lead_a"], time_range="7d")
    assert costs["llm_usage"]["requests"] == 1
    assert costs["llm_usage"]["estimated_cost_usd"] == pytest.approx(0.00045)
    assert costs["by_provider"][0]["key"] == "openai"


def test_system_health_and_deduplicated_alerts(obs_db, seeded_env):
    health = get_system_health_snapshot(obs_db)
    dep_map = {d["name"]: d for d in health["dependencies"]}
    assert dep_map["API Service"]["status"] == "up"
    assert dep_map["Database"]["status"] == "up"
    assert health["prometheus"]["available"] is True

    alert_svc = AlertEvaluationService(obs_db)
    res1 = alert_svc.evaluate_rules(system_health=health)
    assert res1["rules_evaluated"] >= 4
    assert res1["incidents_triggered"] >= 2  # contradicted claims + failed quality gate

    # Evaluating again must deduplicate open incidents rather than creating duplicates
    incidents_before = alert_svc.list_incidents()["total"]
    alert_svc.evaluate_rules(system_health=health)
    incidents_after = alert_svc.list_incidents()
    assert incidents_after["total"] == incidents_before
    assert any(i["occurrence_count"] == 2 for i in incidents_after["items"])

    # Acknowledge & resolve lifecycle
    inc_id = incidents_after["items"][0]["id"]
    ack = alert_svc.acknowledge_incident(inc_id, seeded_env["admin"].id)
    assert ack["status"] == "acknowledged"
    resolved = alert_svc.resolve_incident(inc_id, seeded_env["admin"].id, note="Investigated & fixed")
    assert resolved["status"] == "resolved"
    assert resolved["resolution_note"] == "Investigated & fixed"


def test_api_handlers_and_evaluation_persistence(obs_db, seeded_env):
    from app.api.evaluation import _persist_run_to_db
    from app.api.observability import (
        ObservabilityAlertRuleCreate,
        create_observability_alert_rule,
        get_agents_performance,
        get_cost_analytics,
        get_evaluation_analytics,
        get_grounding_analytics,
        get_observability_overview,
        get_self_healing_analytics,
        get_system_health,
        get_workflow_trace_detail,
        list_workflow_traces,
    )
    from app.evaluation.engine import EvaluationEngine
    from app.evaluation.schemas import EvaluationRunCreate
    from app.evaluation.types import CaseCategory

    # Persist an actual evaluation run into obs_db and verify Observability reads it
    run = EvaluationEngine().run_suite(EvaluationRunCreate(run_name="Obs Integrated Run", categories=[CaseCategory.GOLDEN]))
    _persist_run_to_db(obs_db, run)

    eval_out = get_evaluation_analytics(time_range="30d", limit=10, offset=0, current_user=seeded_env["admin"], db=obs_db)
    assert any(r["id"] == run.id for r in eval_out["runs"])

    # Direct API handler checks
    ov = get_observability_overview(time_range="24h", project_id=None, current_user=seeded_env["lead_a"], db=obs_db)
    assert ov["workflows"]["total"] == 1

    traces = list_workflow_traces(
        time_range="all", project_id=None, status_filter=None, agent_id=None,
        model=None, provider=None, failure_category=None, eval_outcome=None,
        search="wf_alpha_1", limit=10, offset=0, current_user=seeded_env["lead_a"], db=obs_db,
    )
    assert traces["total"] == 1

    td = get_workflow_trace_detail(trace_or_workflow_id="wf_alpha_1", include_prompts=False, current_user=seeded_env["lead_a"], db=obs_db)
    assert td["workflow_id"] == "wf_alpha_1"

    perf = get_agents_performance(time_range="7d", project_id=None, current_user=seeded_env["lead_a"], db=obs_db)
    assert len(perf["agents"]) >= 11

    gr = get_grounding_analytics(time_range="7d", project_id=None, agent_id=None, verification_status=None, limit=20, offset=0, current_user=seeded_env["lead_a"], db=obs_db)
    assert gr["summary"]["total_claims"] == 2

    sh = get_self_healing_analytics(time_range="7d", project_id=None, limit=20, offset=0, current_user=seeded_env["lead_a"], db=obs_db)
    assert sh["summary"]["recovery_verified"] == 1

    co = get_cost_analytics(time_range="7d", project_id=None, agent_id=None, provider=None, model=None, current_user=seeded_env["lead_a"], db=obs_db)
    assert co["llm_usage"]["requests"] == 1

    hl = get_system_health(current_user=seeded_env["admin"], db=obs_db)
    assert hl["overall_status"] in ("healthy", "degraded", "unhealthy")

    created_rule = create_observability_alert_rule(
        ObservabilityAlertRuleCreate(
            name="Cost Guard",
            rule_type="cost_threshold",
            severity="medium",
            metric_name="total_cost_usd",
            operator=">",
            threshold=50.0,
            window_minutes=60,
        ),
        current_user=seeded_env["lead_a"],
        db=obs_db,
    )
    assert created_rule["name"] == "Cost Guard"

