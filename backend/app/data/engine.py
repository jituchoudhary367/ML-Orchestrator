"""
Data Engines
============
Three concrete data engine implementations exposing a common interface:

    PandasEngine  — compatibility layer, scikit-learn boundary
    PolarsEngine  — preferred high-performance local engine
    DaskEngine    — out-of-core / partitioned processing

All engines expose:
    read(file_path, **kwargs) → the engine's native dataframe type
    to_pandas(df)             → pd.DataFrame (with memory guard)
    name                      → str identifier

Agents receive the DataExecutionContext and call the appropriate engine
helper rather than making their own library decision.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from app.data.memory import get_available_memory_mb, is_safe_to_load
from config import settings

logger = logging.getLogger(__name__)


# ── Pandas Engine ─────────────────────────────────────────────────────────────

class PandasEngine:
    """
    Compatibility engine for small datasets and scikit-learn boundaries.
    Reads the entire file into a pd.DataFrame.
    """

    name = "pandas"

    def read(self, file_path: str, **kwargs: Any) -> pd.DataFrame:
        path = Path(file_path)
        fmt = path.suffix.lower()
        if fmt == ".parquet":
            return pd.read_parquet(file_path, **kwargs)
        elif fmt in (".xlsx", ".xls"):
            return pd.read_excel(file_path, **kwargs)
        elif fmt == ".json":
            return pd.read_json(file_path, **kwargs)
        else:
            return pd.read_csv(file_path, **kwargs)

    def to_pandas(self, df: pd.DataFrame) -> pd.DataFrame:
        return df  # already Pandas


# ── Polars Engine ─────────────────────────────────────────────────────────────

class PolarsEngine:
    """
    High-performance local engine using Polars lazy frames.
    Preferred for small-to-medium tabular workloads where the full dataset
    fits within the safe memory limit.
    """

    name = "polars"

    def __init__(self) -> None:
        try:
            import polars as pl
            self._pl = pl
        except ImportError as exc:
            raise ImportError(
                "polars is not installed.  Add 'polars>=1.0.0' to requirements.txt."
            ) from exc

    def read_lazy(self, file_path: str, **kwargs: Any):
        """Return a Polars LazyFrame without materialising."""
        path = Path(file_path)
        fmt = path.suffix.lower()
        if fmt == ".parquet":
            return self._pl.scan_parquet(file_path, **kwargs)
        else:
            # CSV
            return self._pl.scan_csv(file_path, **kwargs)

    def read(self, file_path: str, **kwargs: Any):
        """Return an eager Polars DataFrame."""
        return self.read_lazy(file_path, **kwargs).collect()

    def to_pandas(self, df, estimated_mb: float = 0.0) -> pd.DataFrame:
        """
        Convert Polars DataFrame/LazyFrame to Pandas.
        Performs a memory check before materialising a LazyFrame.
        """
        import polars as pl
        if isinstance(df, pl.LazyFrame):
            avail = get_available_memory_mb()
            if estimated_mb > 0 and not is_safe_to_load(estimated_mb, avail):
                raise MemoryError(
                    f"Converting LazyFrame to Pandas would require ~{estimated_mb:.0f} MB "
                    f"but only {avail:.0f} MB is available."
                )
            df = df.collect()
        return df.to_pandas()


# ── Dask Engine ───────────────────────────────────────────────────────────────

class DaskEngine:
    """
    Out-of-core engine for large datasets using Dask dataframes.
    Processes data in partitions to stay within memory limits.
    """

    name = "dask"

    def __init__(self, partition_size_mb: Optional[float] = None) -> None:
        try:
            import dask.dataframe as dd
            self._dd = dd
        except ImportError as exc:
            raise ImportError(
                "dask is not installed.  Add 'dask[dataframe]>=2024.1.0' to requirements.txt."
            ) from exc

        self._partition_mb = partition_size_mb or settings.DATA_ENGINE_DASK_PARTITION_MB

    def read(self, file_path: str, **kwargs: Any):
        """Return a Dask DataFrame."""
        path = Path(file_path)
        fmt = path.suffix.lower()
        blocksize = f"{int(self._partition_mb)}MB"

        if fmt == ".parquet":
            return self._dd.read_parquet(file_path, **kwargs)
        else:
            return self._dd.read_csv(file_path, blocksize=blocksize, **kwargs)

    def to_pandas(
        self,
        df,
        estimated_mb: float = 0.0,
        max_partitions: Optional[int] = None,
    ) -> pd.DataFrame:
        """
        Materialise a Dask DataFrame to Pandas.

        Only safe to call when estimated_mb fits within available memory.
        For training, prefer partition-level processing instead.
        """
        avail = get_available_memory_mb()
        if estimated_mb > 0 and not is_safe_to_load(estimated_mb, avail):
            raise MemoryError(
                f"Materialising Dask DataFrame to Pandas would require "
                f"~{estimated_mb:.0f} MB but only {avail:.0f} MB is available. "
                f"Use partition-level processing or enable sampling."
            )

        if max_partitions is not None:
            df = df.get_partition(slice(0, max_partitions))

        return df.compute()

    def head(self, df, n: int = 10_000) -> pd.DataFrame:
        """Safely extract n rows for profiling or inspection."""
        return df.head(n, compute=True)
