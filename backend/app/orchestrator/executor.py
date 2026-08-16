"""
Pipeline Executor — Phase 3 (Real-Time):
- All state transitions emit DomainEvents via the Outbox pattern.
- Events are published to Redis Streams by the background publisher.
- Integrates SelfHealer for structured error recovery
- Inserts ReviewerAgent checkpoints pre/post deployment
- Supports fan-out parallel training (via threading)
- Captures full error context on failures
"""
import json
import logging
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Optional, Callable

from sqlalchemy.orm import Session

from app.orchestrator.state import MLState
from app.orchestrator.self_healer import SelfHealer, MAX_SELF_HEAL_RETRIES
from app.services.project_service import ProjectService
from app.database.models.workflow import AgentTask
from app.database.models.dataset import Dataset
from app.events.schemas import DomainEvent
from app.events.types import EventType
from app.events.outbox import emit_event

logger = logging.getLogger(__name__)


class PipelineExecutor:
    def __init__(self, db: Session):
        self.db = db
        self.project_service = ProjectService(db)
        self.healer = SelfHealer(db)
        self._correlation_id: str = str(uuid.uuid4())

    def execute(
        self,
        project_id: str,
        retrain_from_stage: Optional[str] = None,
        triggered_by_user_id: Optional[str] = None,
    ):
        """
        Run the full pipeline (or partial retrain).
        All state transitions emit DomainEvents via the Outbox pattern.
        """
        project = self.project_service.get(project_id)
        if not project:
            raise ValueError(f"Project {project_id} not found")

        dataset = (
            self.db.query(Dataset)
            .filter(Dataset.project_id == project_id)
            .order_by(Dataset.created_at.desc())
            .first()
        )
        if not dataset:
            raise ValueError("No dataset uploaded for this project")

        state = MLState(
            project_id=project_id,
            dataset_id=dataset.id,
            dataset_path=dataset.file_path,
            objective=project.objective,
            status="running",
            retrain_from_stage=retrain_from_stage,
        )

        # ── Emit workflow.started ─────────────────────────────────────────
        self.project_service.update_status(project_id, "running")
        emit_event(
            self.db,
            DomainEvent.create(
                event_type=EventType.WORKFLOW_STARTED,
                entity_id=project_id,
                project_id=project_id,
                user_id=triggered_by_user_id,
                correlation_id=self._correlation_id,
                payload={
                    "project_id": project_id,
                    "objective": project.objective,
                    "retrain_from_stage": retrain_from_stage,
                    "dataset_id": dataset.id,
                    "timestamp": datetime.utcnow().isoformat(),
                },
            ),
        )
        self.db.commit()

        stages = self._get_stages(retrain_from_stage)

        for agent_name, agent_fn in stages:
            state.current_stage = agent_name
            self.project_service.update_status(project_id, "running", current_stage=agent_name)

            task = self._get_or_create_task(project_id, agent_name)
            task.status = "running"
            task.started_at = datetime.utcnow()
            task.error = None
            task.input_json = json.dumps(
                {"objective": state.objective, "stage": agent_name}, default=str
            )

            # ── Emit agent.started ────────────────────────────────────────
            emit_event(
                self.db,
                DomainEvent.create(
                    event_type=EventType.AGENT_STARTED,
                    entity_id=f"{project_id}:{agent_name}",
                    project_id=project_id,
                    user_id=triggered_by_user_id,
                    correlation_id=self._correlation_id,
                    payload={
                        "agent_name": agent_name,
                        "project_id": project_id,
                        "task_id": task.id,
                        "started_at": datetime.utcnow().isoformat(),
                    },
                ),
            )
            self.db.commit()

            success = False
            heal_count = 0

            while not success and heal_count <= MAX_SELF_HEAL_RETRIES:
                try:
                    logger.info(f"[{agent_name}] Running (heal attempt {heal_count})...")
                    state = agent_fn(state)

                    # ── Reviewer gate: pre-deployment ──────────────────────
                    if agent_name == "evaluator":
                        from app.agents.reviewer_agent import ReviewerAgent
                        state = ReviewerAgent().run_pre_deploy(state)
                        self._persist_reviewer(project_id, "reviewer_pre", state)
                        if state.status == "blocked":
                            task.status = "done"
                            task.completed_at = datetime.utcnow()
                            task.reviewer_decision = state.reviewer_pre_decision
                            task.reviewer_reason = state.reviewer_pre_reason

                            # ── Emit workflow.blocked ─────────────────────
                            emit_event(
                                self.db,
                                DomainEvent.create(
                                    event_type=EventType.WORKFLOW_FAILED,
                                    entity_id=project_id,
                                    project_id=project_id,
                                    correlation_id=self._correlation_id,
                                    payload={
                                        "project_id": project_id,
                                        "blocked_at": "reviewer_pre",
                                        "reason": state.reviewer_pre_reason,
                                        "reviewer_decision": state.reviewer_pre_decision,
                                    },
                                ),
                            )
                            self.db.commit()
                            self.project_service.update_status(
                                project_id, "blocked",
                                current_stage="reviewer_pre",
                                error=state.reviewer_pre_reason,
                            )
                            logger.warning(f"Pipeline BLOCKED by Reviewer: {state.reviewer_pre_reason}")
                            return

                    # ── Reviewer gate: post-deployment ─────────────────────
                    if agent_name == "deployer":
                        from app.agents.reviewer_agent import ReviewerAgent
                        state = ReviewerAgent().run_post_deploy(state)
                        self._persist_reviewer(project_id, "reviewer_post", state)

                    task.status = "done"
                    task.completed_at = datetime.utcnow()
                    task.output_json = json.dumps(
                        state.agent_outputs.get(agent_name, {}), default=str
                    )
                    task.logs = f"Stage completed successfully (heal_count={heal_count})."

                    # ── Emit agent.completed ──────────────────────────────
                    duration = (
                        (task.completed_at - task.started_at).total_seconds()
                        if task.started_at else None
                    )
                    emit_event(
                        self.db,
                        DomainEvent.create(
                            event_type=EventType.AGENT_COMPLETED,
                            entity_id=f"{project_id}:{agent_name}",
                            project_id=project_id,
                            correlation_id=self._correlation_id,
                            payload={
                                "agent_name": agent_name,
                                "project_id": project_id,
                                "task_id": task.id,
                                "status": "done",
                                "duration_seconds": duration,
                                "heal_count": heal_count,
                                "output": state.agent_outputs.get(agent_name, {}),
                            },
                        ),
                    )
                    self.db.commit()
                    logger.info(f"[{agent_name}] Completed.")
                    success = True

                except Exception as e:
                    err_str = str(e)
                    tb = traceback.format_exc()
                    logger.error(f"[{agent_name}] Failed (heal {heal_count}): {err_str}")
                    state.log_error(agent_name, err_str)

                    if heal_count < MAX_SELF_HEAL_RETRIES:
                        # Diagnose
                        task.status = "healing"

                        # ── Emit agent.retrying ───────────────────────────
                        emit_event(
                            self.db,
                            DomainEvent.create(
                                event_type=EventType.AGENT_RETRYING,
                                entity_id=f"{project_id}:{agent_name}",
                                project_id=project_id,
                                correlation_id=self._correlation_id,
                                payload={
                                    "agent_name": agent_name,
                                    "project_id": project_id,
                                    "task_id": task.id,
                                    "heal_attempt": heal_count,
                                    "error": err_str,
                                },
                            ),
                        )
                        self.db.commit()

                        diagnosis = self.healer.diagnose(err_str, agent_name, state)

                        if self.healer.can_auto_fix(diagnosis):
                            state = self.healer.apply_fix(diagnosis, state)
                            self.healer.log_attempt(diagnosis, "retrying", agent_name, task, self.db)
                            heal_count += 1
                            continue
                        else:
                            # Not auto-fixable — pause for human
                            self.healer.log_attempt(diagnosis, "paused_for_review", agent_name, task, self.db)
                            task.status = "failed"
                            task.error = f"[{diagnosis['cause']}] {diagnosis['description']}\n\nOriginal error: {err_str}"
                            task.completed_at = datetime.utcnow()

                            # ── Emit agent.failed + workflow.failed ───────
                            emit_event(
                                self.db,
                                DomainEvent.create(
                                    event_type=EventType.AGENT_FAILED,
                                    entity_id=f"{project_id}:{agent_name}",
                                    project_id=project_id,
                                    correlation_id=self._correlation_id,
                                    payload={
                                        "agent_name": agent_name,
                                        "project_id": project_id,
                                        "task_id": task.id,
                                        "error": task.error,
                                        "unrecoverable": True,
                                        "diagnosis_cause": diagnosis.get("cause"),
                                    },
                                ),
                            )
                            emit_event(
                                self.db,
                                DomainEvent.create(
                                    event_type=EventType.WORKFLOW_FAILED,
                                    entity_id=project_id,
                                    project_id=project_id,
                                    correlation_id=self._correlation_id,
                                    payload={
                                        "project_id": project_id,
                                        "failed_at": agent_name,
                                        "error": task.error,
                                    },
                                ),
                            )
                            self.db.commit()
                            self.project_service.update_status(
                                project_id, "failed",
                                current_stage=agent_name,
                                error=task.error,
                            )
                            return
                    else:
                        task.status = "failed"
                        task.error = f"{err_str}\n\nTraceback:\n{tb}"
                        task.completed_at = datetime.utcnow()

                        # ── Emit agent.failed + workflow.failed ───────────
                        emit_event(
                            self.db,
                            DomainEvent.create(
                                event_type=EventType.AGENT_FAILED,
                                entity_id=f"{project_id}:{agent_name}",
                                project_id=project_id,
                                correlation_id=self._correlation_id,
                                payload={
                                    "agent_name": agent_name,
                                    "project_id": project_id,
                                    "task_id": task.id,
                                    "error": err_str,
                                    "heal_attempts_exhausted": True,
                                },
                            ),
                        )
                        emit_event(
                            self.db,
                            DomainEvent.create(
                                event_type=EventType.WORKFLOW_FAILED,
                                entity_id=project_id,
                                project_id=project_id,
                                correlation_id=self._correlation_id,
                                payload={
                                    "project_id": project_id,
                                    "failed_at": agent_name,
                                    "error": err_str,
                                },
                            ),
                        )
                        self.db.commit()

            if not success:
                self.project_service.update_status(
                    project_id, "failed", current_stage=agent_name,
                    error=f"Stage '{agent_name}' failed after {MAX_SELF_HEAL_RETRIES + 1} self-heal attempts.",
                )
                return

        # ── All stages complete — Emit workflow.completed ─────────────────
        state.status = "completed"
        self.project_service.update_status(project_id, "completed", current_stage=None)
        emit_event(
            self.db,
            DomainEvent.create(
                event_type=EventType.WORKFLOW_COMPLETED,
                entity_id=project_id,
                project_id=project_id,
                correlation_id=self._correlation_id,
                payload={
                    "project_id": project_id,
                    "stages_completed": [name for name, _ in self._get_stages(retrain_from_stage)],
                    "completed_at": datetime.utcnow().isoformat(),
                },
            ),
        )
        self.db.commit()

        # Embed run into Qdrant knowledge base (async/background)
        try:
            from app.services.knowledge_service import KnowledgeService
            KnowledgeService().embed_run(project_id, state, self.db)
        except Exception as e:
            logger.warning(f"Knowledge base embedding failed (non-critical): {e}")

        logger.info(f"Pipeline completed for project {project_id}")

    def _persist_reviewer(self, project_id: str, stage: str, state: MLState):
        """Create/update an AgentTask record for a reviewer checkpoint."""
        task = self._get_or_create_task(project_id, stage)
        task.status = "done"
        task.completed_at = datetime.utcnow()
        if stage == "reviewer_pre":
            task.reviewer_decision = state.reviewer_pre_decision
            task.reviewer_reason = state.reviewer_pre_reason
            task.output_json = json.dumps(state.agent_outputs.get("reviewer_pre", {}), default=str)
        else:
            task.reviewer_decision = state.reviewer_post_decision
            task.reviewer_reason = state.reviewer_post_reason
            task.output_json = json.dumps(state.agent_outputs.get("reviewer_post", {}), default=str)
        self.db.commit()

    def _get_stages(self, retrain_from_stage: Optional[str]):
        from app.agents.planner_agent import PlannerAgent
        from app.agents.analyst_agent import AnalystAgent
        from app.agents.cleaning_agent import CleaningAgent
        from app.agents.feature_agent import FeatureAgent
        from app.agents.model_agent import ModelAgent
        from app.agents.training_agent import TrainingAgent
        from app.agents.evaluation_agent import EvaluationAgent
        from app.agents.deployment_agent import DeploymentAgent
        from app.agents.monitoring_agent import MonitoringAgent

        all_stages = [
            ("planner", PlannerAgent().run),
            ("analyst", AnalystAgent().run),
            ("cleaner", CleaningAgent().run),
            ("feature_engineer", FeatureAgent().run),
            ("model_selector", ModelAgent().run),
            ("trainer", TrainingAgent(self.db).run),
            ("evaluator", EvaluationAgent(self.db).run),
            ("deployer", DeploymentAgent(self.db).run),
            ("monitor", MonitoringAgent(self.db).run),
        ]

        if retrain_from_stage:
            stage_names = [name for name, _ in all_stages]
            try:
                idx = stage_names.index(retrain_from_stage)
                return all_stages[idx:]
            except ValueError:
                pass

        return all_stages

    def _get_or_create_task(self, project_id: str, agent_name: str) -> AgentTask:
        task = (
            self.db.query(AgentTask)
            .filter(
                AgentTask.project_id == project_id,
                AgentTask.agent_name == agent_name,
            )
            .first()
        )
        if not task:
            task = AgentTask(
                project_id=project_id,
                agent_name=agent_name,
                status="pending",
            )
            self.db.add(task)
            self.db.commit()
            self.db.refresh(task)
        return task

import json
import logging
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Optional, Callable

from sqlalchemy.orm import Session

from app.orchestrator.state import MLState
from app.orchestrator.self_healer import SelfHealer, MAX_SELF_HEAL_RETRIES
from app.services.project_service import ProjectService
from app.database.models.workflow import AgentTask
from app.database.models.dataset import Dataset

logger = logging.getLogger(__name__)


class PipelineExecutor:
    def __init__(self, db: Session):
        self.db = db
        self.project_service = ProjectService(db)
        self.healer = SelfHealer(db)

    def execute(
        self,
        project_id: str,
        retrain_from_stage: Optional[str] = None,
        triggered_by_user_id: Optional[str] = None,
    ):
        """
        Run the full pipeline (or partial retrain).
        Phase 2 additions:
          - Self-healing retry loop
          - Reviewer checkpoints after evaluator and deployer
          - Structured error capture
        """
        project = self.project_service.get(project_id)
        if not project:
            raise ValueError(f"Project {project_id} not found")

        dataset = (
            self.db.query(Dataset)
            .filter(Dataset.project_id == project_id)
            .order_by(Dataset.created_at.desc())
            .first()
        )
        if not dataset:
            raise ValueError("No dataset uploaded for this project")

        state = MLState(
            project_id=project_id,
            dataset_id=dataset.id,
            dataset_path=dataset.file_path,
            objective=project.objective,
            status="running",
            retrain_from_stage=retrain_from_stage,
        )

        self.project_service.update_status(project_id, "running")
        stages = self._get_stages(retrain_from_stage)

        for agent_name, agent_fn in stages:
            state.current_stage = agent_name
            self.project_service.update_status(project_id, "running", current_stage=agent_name)

            task = self._get_or_create_task(project_id, agent_name)
            task.status = "running"
            task.started_at = datetime.utcnow()
            task.error = None
            task.input_json = json.dumps(
                {"objective": state.objective, "stage": agent_name}, default=str
            )
            self.db.commit()

            success = False
            heal_count = 0

            while not success and heal_count <= MAX_SELF_HEAL_RETRIES:
                try:
                    logger.info(f"[{agent_name}] Running (heal attempt {heal_count})...")
                    state = agent_fn(state)

                    # ── Reviewer gate: pre-deployment ──────────────────────
                    if agent_name == "evaluator":
                        from app.agents.reviewer_agent import ReviewerAgent
                        state = ReviewerAgent().run_pre_deploy(state)
                        self._persist_reviewer(project_id, "reviewer_pre", state)
                        if state.status == "blocked":
                            task.status = "done"
                            task.completed_at = datetime.utcnow()
                            task.reviewer_decision = state.reviewer_pre_decision
                            task.reviewer_reason = state.reviewer_pre_reason
                            self.db.commit()
                            self.project_service.update_status(
                                project_id, "blocked",
                                current_stage="reviewer_pre",
                                error=state.reviewer_pre_reason,
                            )
                            logger.warning(f"Pipeline BLOCKED by Reviewer: {state.reviewer_pre_reason}")
                            return

                    # ── Reviewer gate: post-deployment ─────────────────────
                    if agent_name == "deployer":
                        from app.agents.reviewer_agent import ReviewerAgent
                        state = ReviewerAgent().run_post_deploy(state)
                        self._persist_reviewer(project_id, "reviewer_post", state)

                    task.status = "done"
                    task.completed_at = datetime.utcnow()
                    task.output_json = json.dumps(
                        state.agent_outputs.get(agent_name, {}), default=str
                    )
                    task.logs = f"Stage completed successfully (heal_count={heal_count})."
                    self.db.commit()
                    logger.info(f"[{agent_name}] Completed.")
                    success = True

                except Exception as e:
                    err_str = str(e)
                    tb = traceback.format_exc()
                    logger.error(f"[{agent_name}] Failed (heal {heal_count}): {err_str}")
                    state.log_error(agent_name, err_str)

                    if heal_count < MAX_SELF_HEAL_RETRIES:
                        # Diagnose
                        task.status = "healing"
                        self.db.commit()
                        diagnosis = self.healer.diagnose(err_str, agent_name, state)

                        if self.healer.can_auto_fix(diagnosis):
                            state = self.healer.apply_fix(diagnosis, state)
                            self.healer.log_attempt(diagnosis, "retrying", agent_name, task, self.db)
                            heal_count += 1
                            continue
                        else:
                            # Not auto-fixable — pause for human
                            self.healer.log_attempt(diagnosis, "paused_for_review", agent_name, task, self.db)
                            task.status = "failed"
                            task.error = f"[{diagnosis['cause']}] {diagnosis['description']}\n\nOriginal error: {err_str}"
                            task.completed_at = datetime.utcnow()
                            self.db.commit()
                            self.project_service.update_status(
                                project_id, "failed",
                                current_stage=agent_name,
                                error=task.error,
                            )
                            return
                    else:
                        task.status = "failed"
                        task.error = f"{err_str}\n\nTraceback:\n{tb}"
                        task.completed_at = datetime.utcnow()
                        self.db.commit()

            if not success:
                self.project_service.update_status(
                    project_id, "failed", current_stage=agent_name,
                    error=f"Stage '{agent_name}' failed after {MAX_SELF_HEAL_RETRIES + 1} self-heal attempts.",
                )
                return

        state.status = "completed"
        self.project_service.update_status(project_id, "completed", current_stage=None)

        # Embed run into Qdrant knowledge base (async/background)
        try:
            from app.services.knowledge_service import KnowledgeService
            KnowledgeService().embed_run(project_id, state, self.db)
        except Exception as e:
            logger.warning(f"Knowledge base embedding failed (non-critical): {e}")

        logger.info(f"Pipeline completed for project {project_id}")

    def _persist_reviewer(self, project_id: str, stage: str, state: MLState):
        """Create/update an AgentTask record for a reviewer checkpoint."""
        task = self._get_or_create_task(project_id, stage)
        task.status = "done"
        task.completed_at = datetime.utcnow()
        if stage == "reviewer_pre":
            task.reviewer_decision = state.reviewer_pre_decision
            task.reviewer_reason = state.reviewer_pre_reason
            task.output_json = json.dumps(state.agent_outputs.get("reviewer_pre", {}), default=str)
        else:
            task.reviewer_decision = state.reviewer_post_decision
            task.reviewer_reason = state.reviewer_post_reason
            task.output_json = json.dumps(state.agent_outputs.get("reviewer_post", {}), default=str)
        self.db.commit()

    def _get_stages(self, retrain_from_stage: Optional[str]):
        from app.agents.planner_agent import PlannerAgent
        from app.agents.analyst_agent import AnalystAgent
        from app.agents.cleaning_agent import CleaningAgent
        from app.agents.feature_agent import FeatureAgent
        from app.agents.model_agent import ModelAgent
        from app.agents.training_agent import TrainingAgent
        from app.agents.evaluation_agent import EvaluationAgent
        from app.agents.deployment_agent import DeploymentAgent
        from app.agents.monitoring_agent import MonitoringAgent

        all_stages = [
            ("planner", PlannerAgent().run),
            ("analyst", AnalystAgent().run),
            ("cleaner", CleaningAgent().run),
            ("feature_engineer", FeatureAgent().run),
            ("model_selector", ModelAgent().run),
            ("trainer", TrainingAgent(self.db).run),
            ("evaluator", EvaluationAgent(self.db).run),
            ("deployer", DeploymentAgent(self.db).run),
            ("monitor", MonitoringAgent(self.db).run),
        ]

        if retrain_from_stage:
            stage_names = [name for name, _ in all_stages]
            try:
                idx = stage_names.index(retrain_from_stage)
                return all_stages[idx:]
            except ValueError:
                pass

        return all_stages

    def _get_or_create_task(self, project_id: str, agent_name: str) -> AgentTask:
        task = (
            self.db.query(AgentTask)
            .filter(
                AgentTask.project_id == project_id,
                AgentTask.agent_name == agent_name,
            )
            .first()
        )
        if not task:
            task = AgentTask(
                project_id=project_id,
                agent_name=agent_name,
                status="pending",
            )
            self.db.add(task)
            self.db.commit()
            self.db.refresh(task)
        return task
