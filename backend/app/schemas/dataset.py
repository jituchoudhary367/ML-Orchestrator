"""Pydantic schemas for Dataset API."""
from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel


class DatasetUploadResponse(BaseModel):
    id: str
    project_id: str
    file_name: str
    file_size_bytes: int | None = None
    row_count: int | None = None
    col_count: int | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class DatasetAnalysisResponse(BaseModel):
    dataset_id: str
    rows: int
    columns: int
    overall_missing_percentage: float
    duplicates: int
    target_column: str | None = None
    numerical_columns: list[str]
    categorical_columns: list[str]
    datetime_columns: list[str]
    boolean_columns: list[str]
    outliers: dict[str, Any]
    missing_values: dict[str, Any]
    class_imbalance: bool | None = None
    recommendations: Any = None
