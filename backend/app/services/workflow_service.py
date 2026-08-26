"""
Workflow service — dispatches to the pipeline executor, provides status queries,
and surfaces monitoring data.
"""
import json
import logging
from datetime import datetime

from sqlalchemy.orm import Session

from app.database.models.model import MLModel
from app.database.models.project import Project
from app.database.models.workflow import AgentTask
from app.schemas.workflow import MonitoringReport, PipelineStatus, StageStatus
from app.services.project_service import ProjectService

logger = logging.getLogger(__name__)

# Ordered list of stages in the pipeline
PIPELINE_STAGES = [
    ("planner", "Planner Agent"),
    ("analyst", "Data Analyst Agent"),
    ("cleaner", "Data Cleaning Agent"),
    ("feature_engineer", "Feature Engineering Agent"),
    ("model_selector", "Model Selection Agent"),
    ("trainer", "Training Agent"),
    ("evaluator", "Evaluation Agent"),
    ("deployer", "Deployment Agent"),
    ("monitor", "Monitoring Agent"),
]

STAGE_ORDER = {name: i for i, (name, _) in enumerate(PIPELINE_STAGES)}


class WorkflowService:
    def __init__(self, db: Session):
        self.db = db
        self.project_service = ProjectService(db)

    def get_project(self, project_id: str) -> Project | None:
        return self.project_service.get(project_id)

    def run_pipeline(
        self,
        project_id: str,
        retrain_from_stage: str | None = None,
        triggered_by_user_id: str | None = None,
    ):
        """
        Run the full ML pipeline (or partial retraining) in a background thread.
        Called by FastAPI's BackgroundTasks — runs synchronously in a thread pool.
        """
        # Import here to avoid circular imports at module load time
        from app.database.session import SessionLocal
        from app.orchestrator.executor import PipelineExecutor

        # Create a fresh DB session for background thread
        bg_db = SessionLocal()
        try:
            executor = PipelineExecutor(bg_db)
            executor.execute(project_id, retrain_from_stage, triggered_by_user_id)
        except Exception as e:
            logger.error(f"Pipeline failed for project {project_id}: {e}", exc_info=True)
            project_service = ProjectService(bg_db)
            project_service.update_status(
                project_id,
                "failed",
                error=str(e),
            )
        finally:
            bg_db.close()

    def get_status(self, project_id: str) -> PipelineStatus | None:
        project = self.project_service.get(project_id)
        if not project:
            return None

        # Fetch all agent task records for this project
        tasks = (
            self.db.query(AgentTask)
            .filter(AgentTask.project_id == project_id)
            .all()
        )

        task_map = {t.agent_name: t for t in tasks}

        stages = []
        for agent_name, display_name in PIPELINE_STAGES:
            task = task_map.get(agent_name)
            if task:
                output = None
                if task.output_json:
                    try:
                        output = json.loads(task.output_json)
                    except Exception:
                        output = {"raw": task.output_json}

                duration = None
                if task.started_at and task.completed_at:
                    duration = (task.completed_at - task.started_at).total_seconds()

                stage = StageStatus(
                    agent_name=agent_name,
                    display_name=display_name,
                    status=task.status,
                    output=output,
                    logs=task.logs,
                    error=task.error,
                    started_at=task.started_at,
                    completed_at=task.completed_at,
                    duration_seconds=duration,
                )
            else:
                stage = StageStatus(
                    agent_name=agent_name,
                    display_name=display_name,
                    status="pending",
                )
            stages.append(stage)

        # Determine start/end times
        started_at = min(
            (t.started_at for t in tasks if t.started_at), default=None
        )
        completed_at = None
        if project.status in ("completed", "failed"):
            completed_at = max(
                (t.completed_at for t in tasks if t.completed_at), default=None
            )

        return PipelineStatus(
            project_id=project_id,
            overall_status=project.status,
            current_stage=project.current_stage,
            stages=stages,
            started_at=started_at,
            completed_at=completed_at,
        )

    def get_monitoring_report(self, project_id: str) -> MonitoringReport | None:
        """Retrieve the monitoring report stored by the Monitoring Agent."""
        task = (
            self.db.query(AgentTask)
            .filter(
                AgentTask.project_id == project_id,
                AgentTask.agent_name == "monitor",
                AgentTask.status == "done",
            )
            .order_by(AgentTask.completed_at.desc())
            .first()
        )

        if not task or not task.output_json:
            return None

        try:
            data = json.loads(task.output_json)
            return MonitoringReport(
                project_id=project_id,
                drift_detected=data.get("drift_detected", False),
                drift_score=data.get("drift_score", 0.0),
                drift_threshold=data.get("drift_threshold", 0.1),
                feature_drifts=data.get("feature_drifts", {}),
                performance_baseline=data.get("performance_baseline"),
                performance_current=data.get("performance_current"),
                performance_drop=data.get("performance_drop"),
                retrain_recommended=data.get("retrain_recommended", False),
                retrain_reason=data.get("retrain_reason"),
                generated_at=task.completed_at or datetime.utcnow(),
            )
        except Exception as e:
            logger.error(f"Failed to parse monitoring report: {e}")
            return None

    def get_performance_metrics(self, project_id: str) -> dict | None:
        project = self.project_service.get(project_id)
        if not project:
            return None

        best_model = (
            self.db.query(MLModel)
            .filter(MLModel.project_id == project_id)
            .order_by(MLModel.primary_metric_value.desc())
            .first()
        )

        if not best_model:
            return None

        eval_data = {}
        if best_model.evaluation_json:
            try:
                eval_data = json.loads(best_model.evaluation_json)
            except Exception:
                pass

        return {
            "project_id": project_id,
            "model_name": best_model.model_name,
            "model_version": best_model.version,
            "primary_metric_name": best_model.primary_metric_name,
            "primary_metric_value": best_model.primary_metric_value,
            "status": best_model.status,
            "deploy_url": best_model.deploy_url,
            "evaluation": eval_data,
        }
