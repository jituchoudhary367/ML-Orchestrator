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
    current_stage: str | None = None
    problem_type: str | None = None
    error: str | None = None
    created_at: datetime
    updated_at: datetime | None = None

    model_config = {"from_attributes": True}


class ProjectListResponse(BaseModel):
    projects: list[ProjectResponse]
    total: int
