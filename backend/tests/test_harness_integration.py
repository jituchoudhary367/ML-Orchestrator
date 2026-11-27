"""
Integration tests for Agent Harness Foundation across all 11 agents,
PipelineExecutor, SelfHealer, Idempotency, Cancellation, and LangGraph workflow.
"""
from __future__ import annotations

import uuid
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.database.models  # noqa: F401 - register all ORM tables

from app.agents.analyst_agent import AnalystAgent
from app.agents.cleaning_agent import CleaningAgent
from app.agents.deployment_agent import DeploymentAgent
from app.agents.evaluation_agent import EvaluationAgent
from app.agents.feature_agent import FeatureAgent
from app.agents.model_agent import ModelAgent
from app.agents.monitoring_agent import MonitoringAgent
from app.agents.planner_agent import PlannerAgent
from app.agents.reviewer_agent import ReviewerAgent
from app.agents.training_agent import TrainingAgent
from app.database.base import Base
from app.database.models.dataset import Dataset
from app.database.models.harness import AgentExecutionRecord
from app.database.models.project import Project
from app.database.models.workflow import AgentTask
from app.events.outbox import EventOutbox
from app.harness import AgentHarness, ExecutionOutcome
from app.orchestrator.executor import PipelineExecutor
from app.orchestrator.state import MLState
from app.orchestrator.workflow import build_graph
from config import settings


def _make_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    return SessionLocal()


def _create_synthetic_csv(path: Path, n_rows: int = 80) -> Path:
    rows = []
    for i in range(n_rows):
        rows.append({
            "tenure": (i % 24) + 1,
            "monthly_charges": 20.0 + (i % 50) * 1.5,
            "total_charges": 100.0 + i * 12.5,
            "contract": "month" if i % 2 == 0 else "year",
            "churn": 1 if (i % 3 == 0 or i % 5 == 0) else 0,
        })
    df = pd.DataFrame(rows)
    df.to_csv(path, index=False)
    return path


@pytest.fixture
def isolated_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "storage" / "uploads"))
    monkeypatch.setattr(settings, "CLEANED_DIR", str(tmp_path / "storage" / "cleaned"))
    monkeypatch.setattr(settings, "FEATURES_DIR", str(tmp_path / "storage" / "features"))
    monkeypatch.setattr(settings, "MODELS_DIR", str(tmp_path / "storage" / "models"))
    monkeypatch.setattr(settings, "DEPLOYMENTS_DIR", str(tmp_path / "storage" / "deployments"))
    settings.ensure_dirs()
    return tmp_path


class TestAllAgentsIntegration:
    def test_end_to_end_pipeline_executor_all_stages_governed(self, isolated_storage):
        db = _make_db()
        project_id = str(uuid.uuid4())
        csv_path = _create_synthetic_csv(isolated_storage / "storage" / "uploads" / "churn.csv", n_rows=80)

        db.add(Project(id=project_id, name="Churn Demo", objective="Predict customer churn", status="pending"))
        db.add(
            Dataset(
                id=str(uuid.uuid4()),
                project_id=project_id,
                filename="churn.csv",
                file_path=str(csv_path),
                version=1,
            )
        )
        db.commit()

        # Patch docker & LLM & MLflow & quality gate threshold so full pipeline passes deterministically offline
        with (
            patch("app.llm.client.LLMClient._try_init", lambda self, uid: None),
            patch("app.ml.training.mlflow_tracker.MLflowTracker._try_init", lambda self: None),
            patch("app.services.knowledge_service.KnowledgeService.embed_run", lambda self, pid, s, db: None),
            patch("app.harness.tool_gateway._handle_docker_build", return_value={"returncode": -1, "stdout": "", "stderr": "Docker not found", "available": False}),
            patch.dict("app.agents.reviewer_agent.QUALITY_GATES", {"min_primary_metric": 0.0}),
        ):
            executor = PipelineExecutor(db)
            final_state = executor.execute(project_id)

        db.refresh(db.query(Project).filter(Project.id == project_id).first())
        project = db.query(Project).filter(Project.id == project_id).first()
        assert project.status == "completed"
        assert final_state.status == "completed"
        assert final_state.problem_type == "classification"
        assert final_state.best_model_name is not None
        assert Path(final_state.best_model_path).exists()

        # Verify harness recorded execution telemetry for every stage + reviewer checkpoints
        exec_records = db.query(AgentExecutionRecord).filter(AgentExecutionRecord.project_id == project_id).all()
        recorded_agents = {r.agent_id for r in exec_records}
        expected_stages = {
            "planner",
            "analyst",
            "cleaner",
            "feature_engineer",
            "model_selector",
            "trainer",
            "evaluator",
            "reviewer_pre",
            "deployer",
            "reviewer_post",
            "monitor",
        }
        assert expected_stages.issubset(recorded_agents)
        assert all(r.workflow_id == executor._workflow_id for r in exec_records)
        assert all(r.trace_id == executor._trace_id for r in exec_records)

        # Verify tool gateway records were captured (e.g., cleaner & deployer wrote artifacts via gateway)
        cleaner_rec = next(r for r in exec_records if r.agent_id == "cleaner")
        assert cleaner_rec.tool_calls_count >= 4

        # Verify outbox events emitted
        outbox_types = {e.event_type for e in db.query(EventOutbox).filter(EventOutbox.project_id == project_id).all()}
        assert "harness.execution_started" in outbox_types
        assert "harness.execution_completed" in outbox_types
        assert "workflow.completed" in outbox_types
        db.close()

    def test_executor_self_healer_recovery_loop(self, isolated_storage):
        db = _make_db()
        project_id = str(uuid.uuid4())
        csv_path = _create_synthetic_csv(isolated_storage / "storage" / "uploads" / "heal.csv", n_rows=60)

        db.add(Project(id=project_id, name="Heal Demo", objective="Predict churn", status="pending"))
        db.add(Dataset(id=str(uuid.uuid4()), project_id=project_id, filename="heal.csv", file_path=str(csv_path), version=1))
        db.commit()

        orig_clean = CleaningAgent.run
        call_counter = {"n": 0}

        def flaky_clean(self, state):
            call_counter["n"] += 1
            if call_counter["n"] == 1:
                raise ValueError("Found nan values in column tenure")
            return orig_clean(self, state)

        with (
            patch.object(CleaningAgent, "run", flaky_clean),
            patch("app.llm.client.LLMClient._try_init", lambda self, uid: None),
            patch("app.ml.training.mlflow_tracker.MLflowTracker._try_init", lambda self: None),
            patch("app.services.knowledge_service.KnowledgeService.embed_run", lambda self, pid, s, db: None),
            patch("app.harness.tool_gateway._handle_docker_build", return_value={"returncode": -1, "stdout": "", "stderr": "Docker not found", "available": False}),
            patch.dict("app.agents.reviewer_agent.QUALITY_GATES", {"min_primary_metric": 0.0}),
        ):
            executor = PipelineExecutor(db)
            executor.execute(project_id)

        project = db.query(Project).filter(Project.id == project_id).first()
        assert project.status == "completed"
        assert call_counter["n"] == 2

        cleaner_records = (
            db.query(AgentExecutionRecord)
            .filter(AgentExecutionRecord.project_id == project_id, AgentExecutionRecord.agent_id == "cleaner")
            .order_by(AgentExecutionRecord.attempt.asc())
            .all()
        )
        assert len(cleaner_records) == 2
        assert cleaner_records[0].status == "failed"
        assert cleaner_records[1].status == "succeeded"

        cleaner_task = (
            db.query(AgentTask)
            .filter(AgentTask.project_id == project_id, AgentTask.agent_name == "cleaner")
            .first()
        )
        assert cleaner_task is not None
        assert "re_impute" in (cleaner_task.self_heal_attempts or "")
        db.close()

    def test_reviewer_pre_block_stops_pipeline(self, isolated_storage):
        db = _make_db()
        project_id = str(uuid.uuid4())
        csv_path = _create_synthetic_csv(isolated_storage / "storage" / "uploads" / "block.csv", n_rows=60)

        db.add(Project(id=project_id, name="Block Demo", objective="Predict churn", status="pending"))
        db.add(Dataset(id=str(uuid.uuid4()), project_id=project_id, filename="block.csv", file_path=str(csv_path), version=1))
        db.commit()

        with (
            patch("app.llm.client.LLMClient._try_init", lambda self, uid: None),
            patch("app.ml.training.mlflow_tracker.MLflowTracker._try_init", lambda self: None),
            patch.dict("app.agents.reviewer_agent.QUALITY_GATES", {"min_primary_metric": 0.9999}),
        ):
            executor = PipelineExecutor(db)
            final_state = executor.execute(project_id)

        project = db.query(Project).filter(Project.id == project_id).first()
        assert project.status == "blocked"
        assert final_state.reviewer_pre_decision == "blocked"
        # Deployer must NOT have run after reviewer block
        deployer_records = (
            db.query(AgentExecutionRecord)
            .filter(AgentExecutionRecord.project_id == project_id, AgentExecutionRecord.agent_id == "deployer")
            .all()
        )
        assert len(deployer_records) == 0
        db.close()

    def test_langgraph_workflow_runs_through_harness(self, isolated_storage):
        csv_path = _create_synthetic_csv(isolated_storage / "storage" / "uploads" / "lg.csv", n_rows=60)
        initial_state = MLState(
            project_id="proj-lg-001",
            dataset_path=str(csv_path),
            objective="Predict customer churn",
            status="running",
            data_execution_context={"engine": "pandas", "mode": "eager", "estimated_memory_mb": 1.0},
        )

        with (
            patch("app.llm.client.LLMClient._try_init", lambda self, uid: None),
            patch("app.ml.training.mlflow_tracker.MLflowTracker._try_init", lambda self: None),
            patch("app.services.knowledge_service.KnowledgeService.embed_run", lambda self, pid, s, db: None),
            patch("app.harness.tool_gateway._handle_docker_build", return_value={"returncode": -1, "stdout": "", "stderr": "Docker not found", "available": False}),
            patch.dict("app.agents.reviewer_agent.QUALITY_GATES", {"min_primary_metric": 0.0}),
        ):
            graph = build_graph()
            out = graph.invoke(initial_state)

        # LangGraph returns dict or MLState depending on version
        out_status = out["status"] if isinstance(out, dict) else out.status
        out_outputs = out["agent_outputs"] if isinstance(out, dict) else out.agent_outputs
        assert out_status != "failed"
        assert "planner" in out_outputs
        assert "monitor" in out_outputs

    def test_executor_cancellation_stops_cleanly(self, isolated_storage):
        db = _make_db()
        project_id = str(uuid.uuid4())
        csv_path = _create_synthetic_csv(isolated_storage / "storage" / "uploads" / "cancel.csv", n_rows=40)

        db.add(Project(id=project_id, name="Cancel Demo", objective="Predict churn", status="cancel_requested"))
        db.add(Dataset(id=str(uuid.uuid4()), project_id=project_id, filename="cancel.csv", file_path=str(csv_path), version=1))
        db.commit()

        executor = PipelineExecutor(db)
        executor.execute(project_id)

        project = db.query(Project).filter(Project.id == project_id).first()
        assert project.status == "cancelled"
        assert db.query(AgentExecutionRecord).filter(AgentExecutionRecord.project_id == project_id).count() == 0
        db.close()

    def test_llm_client_metered_and_budget_enforced_inside_harness(self):
        from types import SimpleNamespace
        from app.llm.client import LLMClient

        mock_openai = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(
                    create=lambda **kw: SimpleNamespace(
                        choices=[SimpleNamespace(message=SimpleNamespace(content='{"problem_type": "classification", "reasoning": "binary"}'))],
                        usage=SimpleNamespace(prompt_tokens=15, completion_tokens=10, total_tokens=25),
                    )
                )
            )
        )

        client = LLMClient()
        client._client = mock_openai
        client._available = True
        client._model = "mock-gpt"

        harness = AgentHarness()
        state = MLState(project_id="proj-llm-1", dataset_path="dummy.csv", objective="Predict churn", status="running")

        with patch("app.agents.planner_agent.get_llm_client", return_value=client):
            res = harness.execute_agent("planner", PlannerAgent().run, state, emit_outbox=False)

        assert res.outcome == ExecutionOutcome.SUCCEEDED
        assert res.telemetry.llm_calls_count == 1
        assert res.telemetry.prompt_tokens == 15
        assert res.telemetry.completion_tokens == 10
        assert res.telemetry.total_tokens == 25
        assert state.problem_type == "classification"

    def test_self_healer_contract_execution_via_harness(self):
        from app.orchestrator.self_healer import SelfHealer

        harness = AgentHarness()
        state = MLState(
            project_id="proj-sh-1",
            dataset_path="dummy.csv",
            objective="Predict churn",
            status="running",
            problem_type="classification",
        )

        def run_healer(s: MLState) -> MLState:
            diag = SelfHealer().diagnose("Found NaN values", "cleaner", s)
            s = SelfHealer().apply_fix(diag, s)
            s.agent_outputs["self_healer"] = diag
            return s

        res = harness.execute_agent(
            "self_healer",
            run_healer,
            state,
            extra_inputs={"stage_name": "cleaner", "error": "Found NaN values"},
            emit_outbox=False,
        )
        assert res.outcome == ExecutionOutcome.SUCCEEDED
        assert state.cleaning_summary.get("force_reimput") is True

    def test_idempotency_replay_skips_reexecution(self, isolated_storage):
        db = _make_db()
        project_id = str(uuid.uuid4())
        csv_path = _create_synthetic_csv(isolated_storage / "storage" / "uploads" / "idem.csv", n_rows=40)

        db.add(Project(id=project_id, name="Idem Demo", objective="Predict churn", status="pending"))
        db.add(Dataset(id=str(uuid.uuid4()), project_id=project_id, filename="idem.csv", file_path=str(csv_path), version=1))
        db.commit()

        executor = PipelineExecutor(db)
        # Pre-seed idempotency record for planner stage on this workflow
        idem_key = f"exec:{project_id}:{executor._workflow_id}:planner:v1:attempt0"
        rec = executor.idempotency.check_or_create(key=idem_key, operation="run_stage_planner")
        executor.idempotency.complete(
            rec.record.id,
            {"objective": "Predict churn", "problem_type": "classification", "execution_plan": ["data_analysis"], "llm_used": False},
        )

        planner_calls = {"n": 0}
        orig_run = PlannerAgent.run

        def spy_run(self, s):
            planner_calls["n"] += 1
            return orig_run(self, s)

        with (
            patch.object(PlannerAgent, "run", spy_run),
            patch("app.llm.client.LLMClient._try_init", lambda self, uid: None),
            patch("app.ml.training.mlflow_tracker.MLflowTracker._try_init", lambda self: None),
            patch.dict("app.agents.reviewer_agent.QUALITY_GATES", {"min_primary_metric": 0.9999}),
        ):
            executor.execute(project_id)

        assert planner_calls["n"] == 0
        db.close()
