"""Pydantic schemas for workflow / pipeline status API."""
from datetime import datetime
from typing import Optional, Any, Dict
from pydantic import BaseModel


class StageStatus(BaseModel):
    agent_name: str
    display_name: str
    status: str   # pending | running | done | failed | skipped
    output: Optional[Dict[str, Any]] = None
    logs: Optional[str] = None
    error: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_seconds: Optional[float] = None


class PipelineStatus(BaseModel):
    project_id: str
    overall_status: str
    current_stage: Optional[str] = None
    stages: list[StageStatus]
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class StartWorkflowRequest(BaseModel):
    project_id: str
    retrain_from_stage: Optional[str] = None   # for feedback loop retraining


class StartWorkflowResponse(BaseModel):
    project_id: str
    status: str
    message: str


class MonitoringReport(BaseModel):
    project_id: str
    drift_detected: bool
    drift_score: float
    drift_threshold: float
    feature_drifts: Dict[str, float]
    performance_baseline: Optional[float] = None
    performance_current: Optional[float] = None
    performance_drop: Optional[float] = None
    retrain_recommended: bool
    retrain_reason: Optional[str] = None
    generated_at: datetime
