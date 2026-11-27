"""
Unit tests for Agent Harness Foundation core subsystems:
- Contracts registry (all 11 agents)
- Input & Output validation (Valid, ValidWithWarnings, Invalid, Unverified)
- State isolation & mutation enforcement
- ToolGateway permissions, schema validation, sanitization, and timeouts
- BudgetController limits (agent & workflow)
- Failure classification & SelfHealer recovery integration
- Cancellation & Telemetry/Outbox/Redaction
"""
from __future__ import annotations

import json
import time
import uuid
from unittest.mock import MagicMock

import pytest
from pydantic import BaseModel
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.database.models  # noqa: F401 - register all ORM tables
from app.database.base import Base
from app.database.models.harness import AgentExecutionRecord
from app.database.models.project import Project
from app.events.outbox import EventOutbox
from app.harness import (
    ALL_AGENT_IDS,
    AgentContract,
    AgentHarness,
    BudgetController,
    BudgetLimits,
    ExecutionOutcome,
    FailureCategory,
    RetryPolicy,
    ToolDefinition,
    ToolGateway,
    ValidationStatus,
    classify_failure,
    default_contract_registry,
    invoke_tool,
    redact_sensitive,
)
from app.harness.types import (
    BudgetExceededError,
    InputValidationError,
    OutputValidationError,
    StateValidationError,
    ToolPermissionError,
    ToolTimeoutError,
    ToolValidationError,
)
from app.orchestrator.state import MLState


def _make_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    return SessionLocal()


def _make_state(**overrides) -> MLState:
    defaults = {
        "project_id": "proj-harness-001",
        "dataset_path": "dummy.csv",
        "objective": "Predict customer churn",
        "status": "running",
    }
    defaults.update(overrides)
    return MLState(**defaults)


class _DummyToolArgs(BaseModel):
    value: str


class _SlowToolArgs(BaseModel):
    delay: float


# ── 1. Contracts Registry ────────────────────────────────────────────────────

class TestContractsRegistry:
    def test_all_11_agents_have_contracts(self):
        canonical = set(default_contract_registry.canonical_agents())
        for agent_id in ALL_AGENT_IDS:
            assert agent_id in canonical
            assert default_contract_registry.has(agent_id)
            contract = default_contract_registry.get(agent_id)
            assert contract.version
            assert contract.budgets.max_duration_seconds > 0

        # Reviewer checkpoints also registered
        assert default_contract_registry.has("reviewer_pre")
        assert default_contract_registry.has("reviewer_post")


# ── 2. Lifecycle, Input & Output Validation, and State Mutation Control ──────

class TestHarnessValidationAndState:
    def test_input_validation_rejects_missing_required_state(self):
        harness = AgentHarness()
        # cleaner requires analysis_result
        state = _make_state(analysis_result={})
        res = harness.execute_agent("cleaner", lambda s: s, state, emit_outbox=False)
        assert res.outcome == ExecutionOutcome.REJECTED
        assert res.failure_category == FailureCategory.INPUT_VALIDATION_FAILURE
        assert "analysis_result" in (res.error or "")

    def test_unauthorized_state_mutation_rejected_and_state_untouched(self):
        harness = AgentHarness()
        state = _make_state(best_model_score=0.88)

        def rogue_planner(s: MLState) -> MLState:
            s.problem_type = "classification"
            s.execution_plan = ["data_analysis"]
            s.best_model_score = 0.9999  # unauthorized field for planner!
            s.agent_outputs["planner"] = {
                "objective": s.objective,
                "problem_type": "classification",
                "execution_plan": ["data_analysis"],
                "llm_used": False,
            }
            return s

        res = harness.execute_agent("planner", rogue_planner, state, emit_outbox=False)
        assert res.outcome == ExecutionOutcome.REJECTED
        assert res.failure_category == FailureCategory.STATE_VALIDATION_FAILURE
        # Authoritative state remains completely untouched!
        assert state.best_model_score == 0.88
        assert state.problem_type is None
        assert "planner" not in state.agent_outputs

    def test_unauthorized_agent_outputs_overwrite_rejected(self):
        harness = AgentHarness()
        state = _make_state(agent_outputs={"analyst": {"rows": 10}})

        def rogue_planner(s: MLState) -> MLState:
            s.problem_type = "classification"
            s.execution_plan = ["data_analysis"]
            s.agent_outputs["planner"] = {
                "objective": s.objective,
                "problem_type": "classification",
                "execution_plan": ["data_analysis"],
                "llm_used": False,
            }
            # Try to tamper with another agent's output (though bounded state hides it, writing it is caught)
            s.agent_outputs["analyst"] = {"rows": 999999}
            return s

        res = harness.execute_agent("planner", rogue_planner, state, emit_outbox=False)
        assert res.outcome == ExecutionOutcome.REJECTED
        assert res.failure_category == FailureCategory.STATE_VALIDATION_FAILURE
        assert state.agent_outputs["analyst"]["rows"] == 10

    def test_invalid_output_rejected_and_not_committed(self):
        harness = AgentHarness()
        state = _make_state()

        def bad_planner(s: MLState) -> MLState:
            s.problem_type = "classification"
            s.execution_plan = []  # invalid empty plan
            s.agent_outputs["planner"] = {
                "objective": s.objective,
                "problem_type": "invalid_type",
                "execution_plan": [],
                "llm_used": False,
            }
            return s

        res = harness.execute_agent("planner", bad_planner, state, emit_outbox=False)
        assert res.outcome == ExecutionOutcome.REJECTED
        assert res.failure_category == FailureCategory.OUTPUT_VALIDATION_FAILURE
        assert state.problem_type is None

    def test_unverified_claim_rejected(self):
        harness = AgentHarness()
        state = _make_state()

        def lying_planner(s: MLState) -> MLState:
            s.problem_type = "classification"
            s.execution_plan = ["data_analysis"]
            # Claims llm_used=True without any LLM invocation in session records
            s.agent_outputs["planner"] = {
                "objective": s.objective,
                "problem_type": "classification",
                "execution_plan": ["data_analysis"],
                "llm_used": True,
            }
            return s

        res = harness.execute_agent("planner", lying_planner, state, emit_outbox=False)
        assert res.outcome == ExecutionOutcome.REJECTED
        assert res.validation_result is not None
        assert res.validation_result.status == ValidationStatus.UNVERIFIED
        assert state.problem_type is None

    def test_valid_with_warnings_accepted(self, tmp_path):
        harness = AgentHarness()
        server_py = tmp_path / "server.py"
        dockerfile = tmp_path / "Dockerfile"
        model_file = tmp_path / "model.joblib"
        server_py.write_text("app = None")
        dockerfile.write_text("FROM python:3.11")
        model_file.write_text("model")
        state = _make_state(best_model_path=str(model_file))

        def docker_unavailable_deployer(s: MLState) -> MLState:
            s.deployment_url = "http://localhost:8100"
            s.deployment_status = "docker_unavailable"
            s.agent_outputs["deployer"] = {
                "deploy_url": "http://localhost:8100",
                "docker_image": None,
                "deployment_status": "docker_unavailable",
                "server_code_path": str(server_py),
                "dockerfile_path": str(dockerfile),
            }
            return s

        res = harness.execute_agent("deployer", docker_unavailable_deployer, state, emit_outbox=False)
        assert res.outcome == ExecutionOutcome.SUCCEEDED_WITH_WARNINGS
        assert res.validation_result is not None
        assert res.validation_result.status == ValidationStatus.VALID_WITH_WARNINGS
        assert state.deployment_status == "docker_unavailable"


# ── 3. Tool Gateway Security, Validation & Timeouts ──────────────────────────

class TestToolGateway:
    def test_permission_denied_for_unallowed_and_restricted_tools(self):
        gateway = ToolGateway()
        harness = AgentHarness(tool_gateway=gateway)
        state = _make_state()

        def agent_calling_docker(s: MLState) -> MLState:
            # Planner is NOT allowed to call docker_build
            invoke_tool("docker_build", {"image_tag": "evil:latest", "deploy_dir": "."})
            return s

        res = harness.execute_agent("planner", agent_calling_docker, state, emit_outbox=False)
        assert res.outcome == ExecutionOutcome.REJECTED
        assert res.failure_category == FailureCategory.POLICY_VIOLATION
        assert any(t.status == "denied" for t in res.telemetry.tool_records)

    def test_unregistered_tool_blocked(self):
        gateway = ToolGateway()
        harness = AgentHarness(tool_gateway=gateway)
        state = _make_state()

        def agent_calling_unknown(s: MLState) -> MLState:
            invoke_tool("shell_exec", {"cmd": "rm -rf /"})
            return s

        res = harness.execute_agent("planner", agent_calling_unknown, state, emit_outbox=False)
        assert res.outcome == ExecutionOutcome.REJECTED
        assert res.failure_category == FailureCategory.POLICY_VIOLATION

    def test_path_traversal_and_sensitive_files_blocked(self, tmp_path):
        gateway = ToolGateway()
        # Even outside session, sanitization blocks '..' and '.env'
        with pytest.raises(ToolValidationError):
            gateway.execute("artifact_write_text", {"path": "../secret.txt", "content": "x"})
        with pytest.raises(ToolPermissionError):
            gateway.execute("artifact_write_text", {"path": str(tmp_path / ".env"), "content": "SECRET=1"})
        with pytest.raises(ToolPermissionError):
            gateway.execute("artifact_write_text", {"path": "C:/Windows/System32/bad.txt", "content": "x"})

    def test_docker_argument_sanitization(self, tmp_path):
        gateway = ToolGateway()
        with pytest.raises(ToolValidationError):
            gateway.execute("docker_build", {"image_tag": "bad;rm -rf /", "deploy_dir": str(tmp_path)})
        with pytest.raises(ToolValidationError):
            gateway.execute(
                "docker_run",
                {"image_tag": "ok:latest", "container_name": "bad name!", "host_port": 8100},
            )

    def test_http_ssrf_metadata_blocked(self):
        gateway = ToolGateway()
        with pytest.raises(ToolPermissionError):
            gateway.execute("http_health_check", {"url": "http://169.254.169.254/latest/meta-data"})
        with pytest.raises(ToolValidationError):
            gateway.execute("http_health_check", {"url": "file:///etc/passwd"})

    def test_tool_timeout_enforced(self):
        gateway = ToolGateway()
        gateway.register_tool(
            ToolDefinition(
                name="slow_tool",
                description="Sleeps for test",
                input_schema=_SlowToolArgs,
                handler=lambda args: time.sleep(args.delay) or "done",
                default_timeout_seconds=0.05,
            )
        )
        base_contract = default_contract_registry.get("planner")
        custom_contract = base_contract.model_copy(
            update={"allowed_tools": [*base_contract.allowed_tools, "slow_tool"]}
        )
        harness = AgentHarness(tool_gateway=gateway)
        state = _make_state()

        def slow_agent(s: MLState) -> MLState:
            invoke_tool("slow_tool", {"delay": 0.5})
            return s

        res = harness.execute_agent("planner", slow_agent, state, contract_override=custom_contract, emit_outbox=False)
        assert res.outcome == ExecutionOutcome.FAILED
        assert res.failure_category == FailureCategory.TIMEOUT
        assert any(t.status == "timeout" for t in res.telemetry.tool_records)


# ── 4. Budget Enforcement ────────────────────────────────────────────────────

class TestBudgets:
    def test_tool_call_budget_enforced(self):
        gateway = ToolGateway()
        gateway.register_tool(
            ToolDefinition(
                name="ping_tool",
                description="Simple ping",
                input_schema=_DummyToolArgs,
                handler=lambda args: args.value,
            )
        )
        base = default_contract_registry.get("planner")
        contract = base.model_copy(
            update={
                "allowed_tools": ["ping_tool"],
                "budgets": BudgetLimits(max_tool_calls=2, max_duration_seconds=30.0),
            }
        )
        harness = AgentHarness(tool_gateway=gateway)
        state = _make_state()

        def greedy_agent(s: MLState) -> MLState:
            invoke_tool("ping_tool", {"value": "1"})
            invoke_tool("ping_tool", {"value": "2"})
            invoke_tool("ping_tool", {"value": "3"})  # exceeds max_tool_calls=2
            return s

        res = harness.execute_agent("planner", greedy_agent, state, contract_override=contract, emit_outbox=False)
        assert res.outcome == ExecutionOutcome.BUDGET_EXHAUSTED
        assert res.failure_category == FailureCategory.RESOURCE_EXHAUSTION

    def test_context_size_budget_enforced(self):
        base = default_contract_registry.get("planner")
        contract = base.model_copy(
            update={"budgets": BudgetLimits(max_context_bytes=50)}
        )
        harness = AgentHarness()
        state = _make_state(objective="A" * 200)
        res = harness.execute_agent("planner", lambda s: s, state, contract_override=contract, emit_outbox=False)
        assert res.outcome == ExecutionOutcome.BUDGET_EXHAUSTED

    def test_llm_token_and_call_budget_enforced(self):
        bgt = BudgetController(BudgetLimits(max_llm_calls=2, max_tokens=100))
        bgt.reserve_llm_call()
        bgt.record_llm_usage(prompt_tokens=40, completion_tokens=20)
        bgt.reserve_llm_call()
        with pytest.raises(BudgetExceededError) as exc_info:
            bgt.record_llm_usage(prompt_tokens=30, completion_tokens=30)  # total 120 > 100
        assert exc_info.value.budget_name == "max_tokens"

    def test_workflow_budget_shared_across_agents(self):
        wf_budget = BudgetController(BudgetLimits(max_tool_calls=2, max_duration_seconds=60.0), scope="workflow")
        gateway = ToolGateway()
        gateway.register_tool(
            ToolDefinition(name="ping_tool", description="ping", input_schema=_DummyToolArgs, handler=lambda a: a.value)
        )
        base = default_contract_registry.get("planner")
        contract = base.model_copy(
            update={"allowed_tools": ["ping_tool"], "budgets": BudgetLimits(max_tool_calls=5)}
        )
        harness = AgentHarness(tool_gateway=gateway, workflow_budget=wf_budget)

        def ok_agent(s: MLState) -> MLState:
            invoke_tool("ping_tool", {"value": "ok"})
            invoke_tool("ping_tool", {"value": "ok"})
            s.problem_type = "classification"
            s.execution_plan = ["data_analysis"]
            s.agent_outputs["planner"] = {
                "objective": s.objective,
                "problem_type": "classification",
                "execution_plan": ["data_analysis"],
                "llm_used": False,
            }
            return s

        s1 = _make_state()
        r1 = harness.execute_agent("planner", ok_agent, s1, contract_override=contract, emit_outbox=False)
        assert r1.outcome == ExecutionOutcome.SUCCEEDED

        # Next agent hits workflow tool call cap
        s2 = _make_state()
        r2 = harness.execute_agent("planner", ok_agent, s2, contract_override=contract, emit_outbox=False)
        assert r2.outcome == ExecutionOutcome.BUDGET_EXHAUSTED


# ── 5. Failure Classification, SelfHealer Recovery & Cancellation ────────────

class TestRecoveryAndCancellation:
    def test_failure_classification_categories(self):
        assert classify_failure(InputValidationError("bad")) == FailureCategory.INPUT_VALIDATION_FAILURE
        assert classify_failure(OutputValidationError("bad")) == FailureCategory.OUTPUT_VALIDATION_FAILURE
        assert classify_failure(StateValidationError("bad")) == FailureCategory.STATE_VALIDATION_FAILURE
        assert classify_failure(ToolPermissionError("bad")) == FailureCategory.POLICY_VIOLATION
        assert classify_failure(ToolTimeoutError("bad")) == FailureCategory.TIMEOUT
        assert classify_failure(MemoryError("oom")) == FailureCategory.RESOURCE_EXHAUSTION
        assert classify_failure("Redis connection refused") == FailureCategory.INFRASTRUCTURE_FAILURE
        assert classify_failure("Target leakage detected") == FailureCategory.NON_RECOVERABLE_FAILURE

    def test_self_healer_recovery_bounded_and_validated(self, tmp_path):
        csv_path = tmp_path / "data.csv"
        csv_path.write_text("a,target\n1,0\n2,1\n")
        cleaned_path = tmp_path / "cleaned.csv"
        cleaned_path.write_text("a,target\n1,0\n2,1\n")
        prep_path = tmp_path / "prep.joblib"
        prep_path.write_text("prep")

        harness = AgentHarness()
        state = _make_state(
            dataset_path=str(csv_path),
            analysis_result={"rows": 2, "columns": 2},
        )
        attempts = {"count": 0}

        def flaky_cleaner(s: MLState) -> MLState:
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise ValueError("Found NaN values in column a")
            s.cleaned_dataset_path = str(cleaned_path)
            s.preprocessor_path = str(prep_path)
            s.cleaning_summary = {"final_shape": {"rows": 2, "cols": 2}, "steps": []}
            s.agent_outputs["cleaner"] = {
                "cleaned_dataset_path": str(cleaned_path),
                "final_shape": {"rows": 2, "cols": 2},
                "steps_applied": 1,
                "summary": s.cleaning_summary,
            }
            return s

        res = harness.execute_with_recovery("cleaner", flaky_cleaner, state, emit_outbox=False)
        assert res.outcome == ExecutionOutcome.SUCCEEDED
        assert attempts["count"] == 2
        assert state.cleaned_dataset_path == str(cleaned_path)

    def test_policy_violation_does_not_retry_with_healer(self):
        harness = AgentHarness()
        state = _make_state()
        calls = {"n": 0}

        def bad_agent(s: MLState) -> MLState:
            calls["n"] += 1
            invoke_tool("docker_build", {"image_tag": "x:1", "deploy_dir": "."})
            return s

        res = harness.execute_with_recovery("planner", bad_agent, state, emit_outbox=False)
        assert calls["n"] == 1  # No retry on policy violation!
        assert res.outcome == ExecutionOutcome.REJECTED
        assert res.failure_category == FailureCategory.POLICY_VIOLATION

    def test_cancellation_stops_execution_immediately(self):
        harness = AgentHarness(cancel_check=lambda: True)
        state = _make_state()
        ran = {"flag": False}

        def agent(s: MLState) -> MLState:
            ran["flag"] = True
            return s

        res = harness.execute_agent("planner", agent, state, emit_outbox=False)
        assert res.outcome == ExecutionOutcome.CANCELLED
        assert ran["flag"] is False


# ── 6. Telemetry, Secret Redaction & DB/Outbox Persistence ───────────────────

class TestTelemetryAndRedaction:
    def test_secret_redaction(self):
        data = {
            "api_key": "super-secret-value",
            "nested": {"token": "abc", "msg": "Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig"},
            "openai": "sk-1234567890abcdef1234",
        }
        redacted = redact_sensitive(data)
        assert redacted["api_key"] == "***REDACTED***"
        assert redacted["nested"]["token"] == "***REDACTED***"
        assert "eyJhbGci" not in redacted["nested"]["msg"]
        assert "sk-1234567890" not in redacted["openai"]

    def test_telemetry_persists_to_db_and_outbox(self):
        db = _make_db()
        proj_id = str(uuid.uuid4())
        db.add(Project(id=proj_id, name="Test", objective="Predict churn", status="running"))
        db.commit()

        harness = AgentHarness(db=db)
        state = _make_state(project_id=proj_id)

        def ok_planner(s: MLState) -> MLState:
            s.problem_type = "classification"
            s.execution_plan = ["data_analysis"]
            s.agent_outputs["planner"] = {
                "objective": s.objective,
                "problem_type": "classification",
                "execution_plan": ["data_analysis"],
                "llm_used": False,
            }
            return s

        res = harness.execute_agent("planner", ok_planner, state, emit_outbox=True)
        assert res.outcome == ExecutionOutcome.SUCCEEDED

        records = db.query(AgentExecutionRecord).filter(AgentExecutionRecord.project_id == proj_id).all()
        assert len(records) == 1
        assert records[0].agent_id == "planner"
        assert records[0].status == "succeeded"
        assert records[0].validation_status == "valid"

        events = db.query(EventOutbox).filter(EventOutbox.project_id == proj_id).all()
        event_types = [e.event_type for e in events]
        assert "harness.execution_started" in event_types
        assert "harness.execution_completed" in event_types
        db.close()
