"""
Pipeline Executor — runs all agents in sequence, persists state to DB after
each stage, handles retries, and updates agent_tasks rows for the live UI.
"""
import json
import logging
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.orchestrator.state import MLState
from app.services.project_service import ProjectService
from app.database.models.workflow import AgentTask
from app.database.models.dataset import Dataset

logger = logging.getLogger(__name__)

MAX_RETRIES = 1   # One automatic retry per stage, then mark failed


class PipelineExecutor:
    def __init__(self, db: Session):
        self.db = db
        self.project_service = ProjectService(db)

    def execute(
        self,
        project_id: str,
        retrain_from_stage: Optional[str] = None,
    ):
        """
        Run the full pipeline (or partial retrain) for a project.
        Each stage:
          1. Creates/updates an AgentTask row → status: running
          2. Runs the agent
          3. Persists output → status: done
          4. On failure: retries once → if still fails, marks failed and stops

        If retrain_from_stage is set, skip stages before that stage.
        """
        project = self.project_service.get(project_id)
        if not project:
            raise ValueError(f"Project {project_id} not found")

        # Build initial MLState from project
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

        # Update project status
        self.project_service.update_status(project_id, "running")

        # Define the ordered stage pipeline
        stages = self._get_stages(retrain_from_stage)

        for agent_name, agent_fn in stages:
            state.current_stage = agent_name
            self.project_service.update_status(
                project_id,
                "running",
                current_stage=agent_name,
            )

            # Create / reset AgentTask row
            task = self._get_or_create_task(project_id, agent_name)
            task.status = "running"
            task.started_at = datetime.utcnow()
            task.error = None
            task.input_json = json.dumps(
                {"objective": state.objective, "stage": agent_name}, default=str
            )
            self.db.commit()

            success = False
            for attempt in range(MAX_RETRIES + 1):
                try:
                    logger.info(f"[{agent_name}] Running (attempt {attempt + 1})...")
                    state = agent_fn(state)
                    task.status = "done"
                    task.completed_at = datetime.utcnow()
                    task.output_json = json.dumps(
                        state.agent_outputs.get(agent_name, {}), default=str
                    )
                    task.logs = f"Stage completed successfully in attempt {attempt + 1}."
                    self.db.commit()
                    logger.info(f"[{agent_name}] Completed.")
                    success = True
                    break
                except Exception as e:
                    logger.error(
                        f"[{agent_name}] Attempt {attempt + 1} failed: {e}",
                        exc_info=True,
                    )
                    state.log_error(agent_name, str(e))
                    if attempt < MAX_RETRIES:
                        task.status = "retrying"
                        task.retry_count = str(attempt + 1)
                        self.db.commit()
                    else:
                        task.status = "failed"
                        task.error = str(e)
                        task.completed_at = datetime.utcnow()
                        self.db.commit()

            if not success:
                self.project_service.update_status(
                    project_id,
                    "failed",
                    current_stage=agent_name,
                    error=f"Stage '{agent_name}' failed after {MAX_RETRIES + 1} attempts.",
                )
                logger.error(f"Pipeline failed at stage: {agent_name}")
                return

        # All stages complete
        state.status = "completed"
        self.project_service.update_status(project_id, "completed", current_stage=None)
        logger.info(f"Pipeline completed successfully for project {project_id}")

    def _get_stages(self, retrain_from_stage: Optional[str]):
        """Return ordered (agent_name, callable) list, optionally sliced for retraining."""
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
                start_idx = stage_names.index(retrain_from_stage)
                return all_stages[start_idx:]
            except ValueError:
                logger.warning(
                    f"retrain_from_stage '{retrain_from_stage}' not found; "
                    "running full pipeline."
                )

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
