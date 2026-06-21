"""Pydantic schemas for Project API."""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class ProjectCreate(BaseModel):
    name: str
    objective: str


class ProjectResponse(BaseModel):
    id: str
    name: str
    objective: str
    status: str
    current_stage: Optional[str] = None
    problem_type: Optional[str] = None
    error: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class ProjectListResponse(BaseModel):
    projects: list[ProjectResponse]
    total: int
