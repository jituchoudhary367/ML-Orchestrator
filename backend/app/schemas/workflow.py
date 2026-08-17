"""Pydantic schemas for workflow / pipeline status API."""
from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel


class StageStatus(BaseModel):
    agent_name: str
    display_name: str
    status: str   # pending | running | done | failed | skipped
    output: dict[str, Any] | None = None
    logs: str | None = None
    error: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    duration_seconds: float | None = None


class PipelineStatus(BaseModel):
    project_id: str
    overall_status: str
    current_stage: str | None = None
    stages: list[StageStatus]
    started_at: datetime | None = None
    completed_at: datetime | None = None


class StartWorkflowRequest(BaseModel):
    project_id: str
    retrain_from_stage: str | None = None   # for feedback loop retraining


class StartWorkflowResponse(BaseModel):
    project_id: str
    status: str
    message: str


class MonitoringReport(BaseModel):
    project_id: str
    drift_detected: bool
    drift_score: float
    drift_threshold: float
    feature_drifts: dict[str, float]
    performance_baseline: float | None = None
    performance_current: float | None = None
    performance_drop: float | None = None
    retrain_recommended: bool
    retrain_reason: str | None = None
    generated_at: datetime
