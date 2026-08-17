"""Pydantic schemas for Experiment/Model API."""
from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel


class ExperimentResponse(BaseModel):
    id: str
    project_id: str
    model_name: str
    mlflow_run_id: str | None = None
    metrics: dict[str, Any] | None = None
    parameters: dict[str, Any] | None = None
    primary_metric: float | None = None
    status: str
    created_at: datetime
    completed_at: datetime | None = None

    model_config = {"from_attributes": True}


class LeaderboardEntry(BaseModel):
    rank: int
    model_name: str
    primary_metric: float
    metric_name: str
    experiment_id: str
    is_winner: bool = False


class LeaderboardResponse(BaseModel):
    project_id: str
    problem_type: str
    metric_name: str
    leaderboard: list[LeaderboardEntry]
    winner: LeaderboardEntry | None = None


class ModelResponse(BaseModel):
    id: str
    project_id: str
    model_name: str
    version: int
    accuracy: float | None = None
    primary_metric_name: str | None = None
    primary_metric_value: float | None = None
    deploy_url: str | None = None
    docker_image: str | None = None
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class DeployRequest(BaseModel):
    model_id: str


class DeployResponse(BaseModel):
    model_id: str
    deploy_url: str | None = None
    docker_image: str | None = None
    status: str
    message: str
