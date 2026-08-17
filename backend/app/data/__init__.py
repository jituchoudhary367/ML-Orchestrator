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

from app.data.factory import DataEngineFactory
from app.data.models import DataExecutionContext, DatasetProfile, ExecutionPlan

__all__ = [
    "DataEngineFactory",
    "DataExecutionContext",
    "DatasetProfile",
    "ExecutionPlan",
]
