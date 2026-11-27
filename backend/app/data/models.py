"""
Data Engine Models
==================
Pydantic models representing dataset profiling results, execution plans,
and the unified execution context passed to pipeline agents.
"""
from __future__ import annotations

try:
    from enum import StrEnum
except ImportError:
    from enum import Enum

    class StrEnum(str, Enum):
        pass
from typing import Any

from pydantic import BaseModel, Field

# ── Engine / mode enumerations ───────────────────────────────────────────────

class DataEngine(StrEnum):
    POLARS = "polars"
    DASK = "dask"
    PANDAS = "pandas"


class ExecutionMode(StrEnum):
    EAGER = "eager"         # full materialise (small datasets)
    LAZY = "lazy"           # Polars lazy frame
    PARTITIONED = "partitioned"  # Dask partitions


# ── Dataset Profile ───────────────────────────────────────────────────────────

class ColumnProfile(BaseModel):
    name: str
    dtype: str
    null_count: int = 0
    null_pct: float = 0.0
    unique_count: int | None = None
    is_numeric: bool = False
    is_categorical: bool = False
    is_datetime: bool = False
    sample_values: list[Any] = Field(default_factory=list)


class DatasetProfile(BaseModel):
    """
    Lightweight metadata collected from the dataset without full materialisation.
    Collected via file metadata + optional header/sample read.
    """
    # File-level metadata
    file_path: str
    file_format: str                 # csv | parquet | excel | json
    file_size_bytes: int
    file_size_mb: float

    # Shape estimates (may be approximate for large files)
    estimated_rows: int
    column_count: int
    is_row_count_exact: bool = True  # False when estimated from sample

    # Column-level profiles (collected from sample)
    columns: list[ColumnProfile] = Field(default_factory=list)

    # Aggregate statistics
    numeric_column_count: int = 0
    categorical_column_count: int = 0
    datetime_column_count: int = 0
    total_null_count: int = 0
    duplicate_estimate: int = 0

    # Memory estimates (in MB)
    estimated_memory_mb: float = 0.0   # raw in-memory estimate
    estimated_working_memory_mb: float = 0.0  # with processing overhead

    # Profiling metadata
    sample_size_used: int = 0          # rows used during profiling
    profiling_method: str = "full"     # full | sampled | metadata_only

    # Source hashing for reproducibility
    source_hash: str | None = None
    schema_hash: str | None = None


# ── Execution Plan ────────────────────────────────────────────────────────────

class ExecutionPlan(BaseModel):
    """
    The decided execution strategy for processing a dataset through the pipeline.
    Produced by the execution planner from a DatasetProfile + resource estimates.
    """
    engine: DataEngine
    mode: ExecutionMode

    # Dataset context
    dataset_size_mb: float
    estimated_rows: int

    # Memory context (in MB)
    estimated_memory_mb: float
    available_memory_mb: float
    safe_memory_limit_mb: float

    # Engine-specific
    partition_count: int | None = None      # Dask only
    partition_size_mb: float | None = None  # Dask only
    sampling_required: bool = False
    sample_fraction: float | None = None

    # Decision metadata
    reason: str
    selection_source: str = "adaptive"  # adaptive | override | fallback

    # Versions for reproducibility
    engine_version: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump()


# ── Execution Context ─────────────────────────────────────────────────────────

class DataExecutionContext(BaseModel):
    """
    Unified context passed to pipeline agents.
    Combines profile + plan + engine-specific connection/config.
    """
    profile: DatasetProfile
    plan: ExecutionPlan

    # Runtime data — populated after engine is initialised
    engine_initialised: bool = False
    engine_name: str = ""

    def summary(self) -> dict[str, Any]:
        """Return a concise summary for logging/UI display."""
        return {
            "engine": self.plan.engine.value,
            "mode": self.plan.mode.value,
            "estimated_rows": self.plan.estimated_rows,
            "dataset_size_mb": round(self.plan.dataset_size_mb, 1),
            "estimated_memory_mb": round(self.plan.estimated_memory_mb, 1),
            "available_memory_mb": round(self.plan.available_memory_mb, 1),
            "partition_count": self.plan.partition_count,
            "sampling_required": self.plan.sampling_required,
            "reason": self.plan.reason,
        }
