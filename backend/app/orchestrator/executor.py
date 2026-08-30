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
from datetime import datetime

from sqlalchemy.orm import Session

from app.data.factory import DataEngineFactory
from app.data.memory import log_memory_summary
from app.data.profiler import DatasetProfiler
from app.database.models.dataset import Dataset
from app.database.models.workflow import AgentTask
from app.events.idempotency import IdempotencyService
from app.events.outbox import emit_event
from app.events.schemas import DomainEvent
from app.events.types import EventType
from app.middleware.metrics import (
    pipeline_stage_duration_seconds,
    pipeline_stages_completed,
    pipelines_active,
)
from app.orchestrator.self_healer import MAX_SELF_HEAL_RETRIES, SelfHealer
from app.orchestrator.state import MLState
from app.services.project_service import ProjectService

logger = logging.getLogger(__name__)


class PipelineExecutor:
    def __init__(self, db: Session):
        self.db = db
        self.project_service = ProjectService(db)
        self.healer = SelfHealer(db)
        self.idempotency = IdempotencyService(db)
        self._correlation_id: str = str(uuid.uuid4())

    def execute(
        self,
        project_id: str,
        retrain_from_stage: str | None = None,
        triggered_by_user_id: str | None = None,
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
            user_id=triggered_by_user_id,
            dataset_id=dataset.id,
            dataset_path=dataset.file_path,
            objective=project.objective,
            status="running",
            retrain_from_stage=retrain_from_stage,
        )

        # ── Emit workflow.started ─────────────────────────────────────────
        self.project_service.update_status(project_id, "running")
        pipelines_active.inc()
        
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

        # ── Phase 3: Profile dataset + select execution engine ────────────────
        try:
            emit_event(
                self.db,
                DomainEvent.create(
                    event_type=EventType.DATA_PROFILING_STARTED,
                    entity_id=project_id,
                    project_id=project_id,
                    correlation_id=self._correlation_id,
                    payload={"dataset_id": dataset.id, "file_path": dataset.file_path},
                ),
            )
            self.db.commit()

            profile = DatasetProfiler.profile(dataset.file_path)
            mem_summary = log_memory_summary(profile.estimated_working_memory_mb)

            emit_event(
                self.db,
                DomainEvent.create(
                    event_type=EventType.DATA_PROFILING_COMPLETED,
                    entity_id=project_id,
                    project_id=project_id,
                    correlation_id=self._correlation_id,
                    payload={
                        "dataset_id": dataset.id,
                        "file_format": profile.file_format,
                        "estimated_rows": profile.estimated_rows,
                        "column_count": profile.column_count,
                        "file_size_mb": round(profile.file_size_mb, 1),
                        "estimated_memory_mb": round(profile.estimated_memory_mb, 1),
                        "profiling_method": profile.profiling_method,
                        **mem_summary,
                    },
                ),
            )
            self.db.commit()

            exec_plan, _engine = DataEngineFactory.plan_and_build(profile)
            state.data_execution_context = exec_plan.to_dict()

            emit_event(
                self.db,
                DomainEvent.create(
                    event_type=EventType.DATA_ENGINE_SELECTED,
                    entity_id=project_id,
                    project_id=project_id,
                    correlation_id=self._correlation_id,
                    payload=exec_plan.to_dict(),
                ),
            )
            self.db.commit()

            logger.info(
                f"[Executor] Engine selected: {exec_plan.engine.value} | "
                f"{exec_plan.reason}"
            )

            # Warn if memory is tight
            if not mem_summary["fits_in_memory"]:
                emit_event(
                    self.db,
                    DomainEvent.create(
                        event_type=EventType.MEMORY_WARNING,
                        entity_id=project_id,
                        project_id=project_id,
                        correlation_id=self._correlation_id,
                        payload=mem_summary,
                    ),
                )
                self.db.commit()

        except MemoryError as me:
            # Dataset is too large and no safe fallback is available
            self.project_service.update_status(project_id, "failed", error=str(me))
            pipelines_active.dec()
            emit_event(
                self.db,
                DomainEvent.create(
                    event_type=EventType.MEMORY_LIMIT_DETECTED,
                    entity_id=project_id,
                    project_id=project_id,
                    correlation_id=self._correlation_id,
                    payload={"error": str(me)},
                ),
            )
            self.db.commit()
            raise
        except Exception as profile_err:
            # Non-fatal: log and continue without engine context
            logger.warning(
                f"[Executor] Dataset profiling failed (non-fatal): {profile_err}. "
                "Pipeline will continue with Pandas fallback."
            )
            state.data_execution_context = {"engine": "pandas", "mode": "eager",
                                             "reason": "profiling_failed"}

        stages = self._get_stages(retrain_from_stage)

        for agent_name, agent_fn in stages:
            # ── Check for Cancellation ────────────────────────────────────
            self.db.refresh(project)
            if project.status == "cancel_requested" or project.status == "cancelled":
                self.project_service.update_status(project_id, "cancelled")
                emit_event(
                    self.db,
                    DomainEvent.create(
                        event_type=EventType.WORKFLOW_CANCELLED,
                        entity_id=project_id,
                        project_id=project_id,
                        correlation_id=self._correlation_id,
                        payload={
                            "project_id": project_id,
                            "cancelled_at_stage": agent_name,
                        },
                    ),
                )
                self.db.commit()
                pipelines_active.dec()
                logger.info(f"Pipeline cancelled for project {project_id} at stage {agent_name}")
                return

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
                    idem_result = None
                    # ── Idempotency Check ──────────────────────────────────────
                    idem_key = f"exec:{project_id}:{agent_name}:v{dataset.version}:attempt{heal_count}"
                    idem_result = self.idempotency.check_or_create(
                        key=idem_key,
                        operation=f"run_stage_{agent_name}",
                        user_id=triggered_by_user_id,
                    )
                    
                    if idem_result.already_exists and idem_result.record.status == "completed":
                        logger.info(f"[{agent_name}] Skipping execution (idempotent replay).")
                        if idem_result.cached_response:
                            state.agent_outputs[agent_name] = idem_result.cached_response
                            if "state_updates" in idem_result.cached_response:
                                # Apply any persisted state changes if necessary
                                pass
                        success = True
                        break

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
                        if task.started_at else 0
                    )
                    
                    # Prometheus metrics
                    pipeline_stages_completed.labels(stage_name=agent_name, status="done").inc()
                    pipeline_stage_duration_seconds.labels(stage_name=agent_name).observe(duration)
                    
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
                    
                    self.idempotency.complete(idem_result.record.id, state.agent_outputs.get(agent_name, {}))
                    self.db.commit()
                    logger.info(f"[{agent_name}] Completed.")
                    success = True

                except Exception as e:
                    self.db.rollback()
                    err_str = str(e)
                    tb = traceback.format_exc()
                    logger.error(f"[{agent_name}] Failed (heal {heal_count}): {err_str}")
                    state.log_error(agent_name, err_str)
                    
                    if idem_result:
                        self.idempotency.fail(idem_result.record.id, err_str)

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
                            pipelines_active.dec()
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
                        pipelines_active.dec()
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
        pipelines_active.dec()
        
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

    def _get_stages(self, retrain_from_stage: str | None):
        from app.agents.analyst_agent import AnalystAgent
        from app.agents.cleaning_agent import CleaningAgent
        from app.agents.deployment_agent import DeploymentAgent
        from app.agents.evaluation_agent import EvaluationAgent
        from app.agents.feature_agent import FeatureAgent
        from app.agents.model_agent import ModelAgent
        from app.agents.monitoring_agent import MonitoringAgent
        from app.agents.planner_agent import PlannerAgent
        from app.agents.training_agent import TrainingAgent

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


