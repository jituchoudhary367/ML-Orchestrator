"""Pydantic schemas for Dataset API."""
from datetime import datetime
from typing import Optional, Any, Dict
from pydantic import BaseModel


class DatasetUploadResponse(BaseModel):
    id: str
    project_id: str
    file_name: str
    file_size_bytes: Optional[int] = None
    row_count: Optional[int] = None
    col_count: Optional[int] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class DatasetAnalysisResponse(BaseModel):
    dataset_id: str
    rows: int
    columns: int
    overall_missing_percentage: float
    duplicates: int
    target_column: Optional[str] = None
    numerical_columns: list[str]
    categorical_columns: list[str]
    datetime_columns: list[str]
    boolean_columns: list[str]
    outliers: Dict[str, Any]
    missing_values: Dict[str, Any]
    class_imbalance: Optional[bool] = None
    recommendations: Any = None
