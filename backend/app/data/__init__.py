"""
Adaptive Tabular Data Engine
=============================
Provides dataset profiling, memory estimation, execution plan selection,
and multi-engine (Polars / Dask / Pandas) data loading.

Public surface:
    DatasetProfile     — lightweight dataset metadata
    ExecutionPlan      — selected engine + mode + resource estimates
    DataExecutionContext — combined profile + plan passed to agents
    DataEngineFactory  — builds the correct engine from a plan
"""

from app.data.models import DatasetProfile, ExecutionPlan, DataExecutionContext
from app.data.factory import DataEngineFactory

__all__ = [
    "DatasetProfile",
    "ExecutionPlan",
    "DataExecutionContext",
    "DataEngineFactory",
]
