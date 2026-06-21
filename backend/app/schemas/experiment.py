"""Pydantic schemas for Experiment/Model API."""
from datetime import datetime
from typing import Optional, Any, Dict
from pydantic import BaseModel


class ExperimentResponse(BaseModel):
    id: str
    project_id: str
    model_name: str
    mlflow_run_id: Optional[str] = None
    metrics: Optional[Dict[str, Any]] = None
    parameters: Optional[Dict[str, Any]] = None
    primary_metric: Optional[float] = None
    status: str
    created_at: datetime
    completed_at: Optional[datetime] = None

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
    winner: Optional[LeaderboardEntry] = None


class ModelResponse(BaseModel):
    id: str
    project_id: str
    model_name: str
    version: int
    accuracy: Optional[float] = None
    primary_metric_name: Optional[str] = None
    primary_metric_value: Optional[float] = None
    deploy_url: Optional[str] = None
    docker_image: Optional[str] = None
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class DeployRequest(BaseModel):
    model_id: str


class DeployResponse(BaseModel):
    model_id: str
    deploy_url: Optional[str] = None
    docker_image: Optional[str] = None
    status: str
    message: str
