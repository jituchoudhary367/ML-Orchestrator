"""Experiment service — leaderboard queries, model registry."""
import json
import logging

from sqlalchemy.orm import Session

from app.database.models.experiment import Experiment
from app.database.models.model import MLModel
from app.database.models.project import Project
from app.schemas.experiment import (
    DeployResponse,
    LeaderboardEntry,
    LeaderboardResponse,
)

logger = logging.getLogger(__name__)


class ExperimentService:
    def __init__(self, db: Session):
        self.db = db

    def get_leaderboard(self, project_id: str) -> LeaderboardResponse | None:
        project = self.db.query(Project).filter(Project.id == project_id).first()
        if not project:
            return None

        experiments = (
            self.db.query(Experiment)
            .filter(Experiment.project_id == project_id, Experiment.status == "done")
            .order_by(Experiment.primary_metric.desc())
            .all()
        )

        if not experiments:
            return None

        problem_type = project.problem_type or "classification"
        metric_name = "accuracy" if problem_type == "classification" else "r2"

        entries = []
        for i, exp in enumerate(experiments):
            entries.append(
                LeaderboardEntry(
                    rank=i + 1,
                    model_name=exp.model_name,
                    primary_metric=exp.primary_metric or 0.0,
                    metric_name=metric_name,
                    experiment_id=exp.id,
                    is_winner=(i == 0),
                )
            )

        return LeaderboardResponse(
            project_id=project_id,
            problem_type=problem_type,
            metric_name=metric_name,
            leaderboard=entries,
            winner=entries[0] if entries else None,
        )

    def get_best_model(self, project_id: str) -> MLModel | None:
        return (
            self.db.query(MLModel)
            .filter(MLModel.project_id == project_id, MLModel.status == "production")
            .order_by(MLModel.primary_metric_value.desc())
            .first()
        )

    def list_models(self, skip: int = 0, limit: int = 10) -> tuple[list[MLModel], int]:
        query = self.db.query(MLModel)
        total = query.count()
        models = query.order_by(MLModel.created_at.desc()).offset(skip).limit(limit).all()
        return models, total

    def deploy_model(self, model_id: str) -> DeployResponse | None:
        model = self.db.query(MLModel).filter(MLModel.id == model_id).first()
        if not model:
            return None

        # Mark as production
        model.status = "production"
        self.db.commit()

        return DeployResponse(
            model_id=model_id,
            deploy_url=model.deploy_url,
            docker_image=model.docker_image,
            status="production",
            message="Model promoted to production.",
        )

    def save_experiment(
        self,
        project_id: str,
        model_name: str,
        parameters: dict,
        metrics: dict,
        primary_metric: float,
        mlflow_run_id: str | None = None,
    ) -> Experiment:
        exp = Experiment(
            project_id=project_id,
            model_name=model_name,
            parameters_json=json.dumps(parameters, default=str),
            metrics_json=json.dumps(metrics, default=str),
            primary_metric=primary_metric,
            mlflow_run_id=mlflow_run_id,
            status="done",
        )
        self.db.add(exp)
        self.db.commit()
        self.db.refresh(exp)
        return exp

    def save_model(
        self,
        project_id: str,
        experiment_id: str,
        model_name: str,
        file_path: str,
        primary_metric_name: str,
        primary_metric_value: float,
        evaluation_json: dict,
        version: int = 1,
    ) -> MLModel:
        # Archive previous production model
        prev = (
            self.db.query(MLModel)
            .filter(MLModel.project_id == project_id, MLModel.status == "production")
            .all()
        )
        for m in prev:
            m.status = "archived"

        ml_model = MLModel(
            project_id=project_id,
            experiment_id=experiment_id,
            model_name=model_name,
            version=version,
            file_path=file_path,
            primary_metric_name=primary_metric_name,
            primary_metric_value=primary_metric_value,
            accuracy=primary_metric_value,
            evaluation_json=json.dumps(evaluation_json, default=str),
            status="staging",
        )
        self.db.add(ml_model)
        self.db.commit()
        self.db.refresh(ml_model)
        return ml_model
