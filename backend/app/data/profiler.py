"""
Dataset Profiler
================
Collects lightweight metadata about a dataset file *without* fully loading
a large file into memory.

Strategy per format:
  • Parquet   — use pyarrow metadata to get exact row/col counts and schema
                with zero data read.
  • CSV        — read a configurable sample (default 10 000 rows), estimate
                row count from file-size ÷ avg-bytes-per-row.
  • Excel/JSON — full read (these formats have no cheap metadata API).

The profiler emits a DatasetProfile.  Downstream callers use it to build
an ExecutionPlan via the memory estimator + engine factory.
"""
from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path
from typing import List, Optional

import pandas as pd

from app.data.models import ColumnProfile, DatasetProfile
from config import settings

logger = logging.getLogger(__name__)

# ── Overhead factor applied on top of raw per-row estimate ────────────────────
# Accounts for Pandas object overhead, index, intermediate copies.
_DTYPE_OVERHEAD_FACTOR = settings.DATA_ENGINE_OVERHEAD_FACTOR

# Bytes per element for common dtypes (rough)
_DTYPE_BYTES: dict = {
    "int8": 1,
    "int16": 2,
    "int32": 4,
    "int64": 8,
    "uint8": 1,
    "uint16": 2,
    "uint32": 4,
    "uint64": 8,
    "float16": 2,
    "float32": 4,
    "float64": 8,
    "bool": 1,
    "object": 50,      # conservative average string/object size
    "datetime64[ns]": 8,
    "category": 2,
}


class DatasetProfiler:
    """Collect lightweight metadata about a dataset file."""

    @classmethod
    def profile(
        cls,
        file_path: str,
        sample_rows: Optional[int] = None,
    ) -> DatasetProfile:
        """
        Profile *file_path* and return a DatasetProfile.

        Parameters
        ----------
        file_path:
            Absolute or relative path to the dataset file.
        sample_rows:
            Rows to sample for CSV profiling. Defaults to
            settings.DATA_ENGINE_SAMPLE_ROWS.
        """
        if sample_rows is None:
            sample_rows = settings.DATA_ENGINE_SAMPLE_ROWS

        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Dataset not found: {file_path}")

        fmt = cls._detect_format(path)
        file_size_bytes = os.path.getsize(path)
        file_size_mb = file_size_bytes / (1024 ** 2)
        source_hash = cls._file_hash(path, max_bytes=65_536)

        if fmt == "parquet":
            profile = cls._profile_parquet(path, file_size_bytes, source_hash)
        elif fmt == "csv":
            profile = cls._profile_csv(path, file_size_bytes, sample_rows, source_hash)
        elif fmt == "excel":
            profile = cls._profile_excel(path, file_size_bytes, source_hash)
        elif fmt == "json":
            profile = cls._profile_json(path, file_size_bytes, source_hash)
        else:
            # Fallback: treat as CSV
            logger.warning(f"Unknown format for {path.suffix!r}, attempting CSV profile.")
            profile = cls._profile_csv(path, file_size_bytes, sample_rows, source_hash)

        logger.info(
            f"[Profiler] {path.name}: {fmt} | "
            f"~{profile.estimated_rows:,} rows × {profile.column_count} cols | "
            f"{file_size_mb:.1f} MB on disk | "
            f"~{profile.estimated_memory_mb:.0f} MB in memory | "
            f"method={profile.profiling_method}"
        )
        return profile

    # ── Format detection ─────────────────────────────────────────────────────

    @staticmethod
    def _detect_format(path: Path) -> str:
        suffix = path.suffix.lower()
        if suffix == ".parquet":
            return "parquet"
        elif suffix in (".csv", ".tsv", ".txt"):
            return "csv"
        elif suffix in (".xlsx", ".xls"):
            return "excel"
        elif suffix == ".json":
            return "json"
        return "csv"

    # ── Parquet profiling ────────────────────────────────────────────────────

    @classmethod
    def _profile_parquet(
        cls, path: Path, file_size_bytes: int, source_hash: str
    ) -> DatasetProfile:
        try:
            import pyarrow.parquet as pq
            meta = pq.read_metadata(path)
            schema = pq.read_schema(path)

            row_count = meta.num_rows
            col_count = meta.num_columns
            col_profiles = []
            num_count = cat_count = dt_count = 0

            for i, field in enumerate(schema):
                dtype_str = str(field.type)
                is_num = "int" in dtype_str or "float" in dtype_str or "double" in dtype_str
                is_dt = "timestamp" in dtype_str or "date" in dtype_str
                is_cat = not is_num and not is_dt

                if is_num:
                    num_count += 1
                elif is_dt:
                    dt_count += 1
                else:
                    cat_count += 1

                col_profiles.append(ColumnProfile(
                    name=field.name,
                    dtype=dtype_str,
                    is_numeric=is_num,
                    is_categorical=is_cat,
                    is_datetime=is_dt,
                ))

            mem_mb = cls._estimate_memory(col_profiles, row_count)
            schema_hash = hashlib.md5(str(schema).encode()).hexdigest()

            return DatasetProfile(
                file_path=str(path),
                file_format="parquet",
                file_size_bytes=file_size_bytes,
                file_size_mb=file_size_bytes / (1024 ** 2),
                estimated_rows=row_count,
                column_count=col_count,
                is_row_count_exact=True,
                columns=col_profiles,
                numeric_column_count=num_count,
                categorical_column_count=cat_count,
                datetime_column_count=dt_count,
                estimated_memory_mb=mem_mb,
                estimated_working_memory_mb=mem_mb * _DTYPE_OVERHEAD_FACTOR,
                sample_size_used=0,
                profiling_method="metadata_only",
                source_hash=source_hash,
                schema_hash=schema_hash,
            )
        except Exception as e:
            logger.warning(f"Parquet metadata read failed ({e}), falling back to sample.")
            return cls._profile_csv(path, file_size_bytes, 10_000, source_hash)

    # ── CSV profiling ────────────────────────────────────────────────────────

    @classmethod
    def _profile_csv(
        cls,
        path: Path,
        file_size_bytes: int,
        sample_rows: int,
        source_hash: str,
    ) -> DatasetProfile:
        file_size_mb = file_size_bytes / (1024 ** 2)

        # Read sample
        try:
            sample_df = pd.read_csv(path, nrows=sample_rows, low_memory=False)
        except Exception as e:
            raise RuntimeError(f"Cannot read dataset sample: {e}") from e

        actual_sample_rows = len(sample_df)
        col_count = len(sample_df.columns)

        # Estimate total row count from avg bytes per row
        sample_bytes = sum(
            (sample_df[c].astype(str).str.len().mean() + 2)  # +2 for comma/newline
            for c in sample_df.columns
        )
        if sample_bytes > 0 and actual_sample_rows > 0:
            avg_row_bytes = sample_bytes / actual_sample_rows
            estimated_rows = max(actual_sample_rows, int(file_size_bytes / avg_row_bytes))
        else:
            estimated_rows = actual_sample_rows

        is_exact = actual_sample_rows < sample_rows  # sample exhausted file

        # Build column profiles from sample
        col_profiles, num_count, cat_count, dt_count, total_nulls = (
            cls._build_column_profiles(sample_df)
        )

        # Estimate full-dataset memory from sample dtypes × estimated rows
        mem_mb = cls._estimate_memory(col_profiles, estimated_rows)
        schema_hash = hashlib.md5(str(list(sample_df.dtypes)).encode()).hexdigest()

        # Estimate duplicates from sample
        dup_estimate = int(
            (sample_df.duplicated().sum() / max(actual_sample_rows, 1)) * estimated_rows
        )

        return DatasetProfile(
            file_path=str(path),
            file_format="csv",
            file_size_bytes=file_size_bytes,
            file_size_mb=file_size_mb,
            estimated_rows=estimated_rows,
            column_count=col_count,
            is_row_count_exact=is_exact,
            columns=col_profiles,
            numeric_column_count=num_count,
            categorical_column_count=cat_count,
            datetime_column_count=dt_count,
            total_null_count=total_nulls,
            duplicate_estimate=dup_estimate,
            estimated_memory_mb=mem_mb,
            estimated_working_memory_mb=mem_mb * _DTYPE_OVERHEAD_FACTOR,
            sample_size_used=actual_sample_rows,
            profiling_method="full" if is_exact else "sampled",
            source_hash=source_hash,
            schema_hash=schema_hash,
        )

    # ── Excel profiling ──────────────────────────────────────────────────────

    @classmethod
    def _profile_excel(
        cls, path: Path, file_size_bytes: int, source_hash: str
    ) -> DatasetProfile:
        try:
            df = pd.read_excel(path)
        except Exception as e:
            raise RuntimeError(f"Cannot read Excel file: {e}") from e

        col_profiles, num_count, cat_count, dt_count, total_nulls = (
            cls._build_column_profiles(df)
        )
        rows = len(df)
        mem_mb = cls._estimate_memory(col_profiles, rows)
        schema_hash = hashlib.md5(str(list(df.dtypes)).encode()).hexdigest()

        return DatasetProfile(
            file_path=str(path),
            file_format="excel",
            file_size_bytes=file_size_bytes,
            file_size_mb=file_size_bytes / (1024 ** 2),
            estimated_rows=rows,
            column_count=len(df.columns),
            is_row_count_exact=True,
            columns=col_profiles,
            numeric_column_count=num_count,
            categorical_column_count=cat_count,
            datetime_column_count=dt_count,
            total_null_count=total_nulls,
            estimated_memory_mb=mem_mb,
            estimated_working_memory_mb=mem_mb * _DTYPE_OVERHEAD_FACTOR,
            sample_size_used=rows,
            profiling_method="full",
            source_hash=source_hash,
            schema_hash=schema_hash,
        )

    # ── JSON profiling ───────────────────────────────────────────────────────

    @classmethod
    def _profile_json(
        cls, path: Path, file_size_bytes: int, source_hash: str
    ) -> DatasetProfile:
        try:
            df = pd.read_json(path)
        except Exception as e:
            raise RuntimeError(f"Cannot read JSON file: {e}") from e

        return cls._profile_from_df(df, path, file_size_bytes, "json", source_hash)

    @classmethod
    def _profile_from_df(
        cls, df: pd.DataFrame, path: Path, file_size_bytes: int,
        fmt: str, source_hash: str
    ) -> DatasetProfile:
        col_profiles, num_count, cat_count, dt_count, total_nulls = (
            cls._build_column_profiles(df)
        )
        rows = len(df)
        mem_mb = cls._estimate_memory(col_profiles, rows)
        schema_hash = hashlib.md5(str(list(df.dtypes)).encode()).hexdigest()
        return DatasetProfile(
            file_path=str(path),
            file_format=fmt,
            file_size_bytes=file_size_bytes,
            file_size_mb=file_size_bytes / (1024 ** 2),
            estimated_rows=rows,
            column_count=len(df.columns),
            is_row_count_exact=True,
            columns=col_profiles,
            numeric_column_count=num_count,
            categorical_column_count=cat_count,
            datetime_column_count=dt_count,
            total_null_count=total_nulls,
            estimated_memory_mb=mem_mb,
            estimated_working_memory_mb=mem_mb * _DTYPE_OVERHEAD_FACTOR,
            sample_size_used=rows,
            profiling_method="full",
            source_hash=source_hash,
            schema_hash=schema_hash,
        )

    # ── Helpers ──────────────────────────────────────────────────────────────

    @staticmethod
    def _build_column_profiles(
        df: pd.DataFrame,
    ) -> tuple[List[ColumnProfile], int, int, int, int]:
        col_profiles: List[ColumnProfile] = []
        num_count = cat_count = dt_count = 0
        total_nulls = 0
        sample_size = len(df)

        for col in df.columns:
            series = df[col]
            null_count = int(series.isna().sum())
            null_pct = null_count / max(sample_size, 1)
            dtype_str = str(series.dtype)

            is_numeric = pd.api.types.is_numeric_dtype(series)
            is_datetime = pd.api.types.is_datetime64_any_dtype(series)
            is_cat = not is_numeric and not is_datetime

            if is_numeric:
                num_count += 1
            elif is_datetime:
                dt_count += 1
            else:
                cat_count += 1

            # Cardinality estimate (only for non-high-cardinality cols)
            try:
                unique_count = int(series.nunique())
            except Exception:
                unique_count = None

            sample_vals = []
            try:
                sample_vals = series.dropna().head(3).tolist()
            except Exception:
                pass

            total_nulls += null_count
            col_profiles.append(ColumnProfile(
                name=col,
                dtype=dtype_str,
                null_count=null_count,
                null_pct=round(null_pct, 4),
                unique_count=unique_count,
                is_numeric=is_numeric,
                is_categorical=is_cat,
                is_datetime=is_datetime,
                sample_values=[str(v) for v in sample_vals],
            ))

        return col_profiles, num_count, cat_count, dt_count, total_nulls

    @staticmethod
    def _estimate_memory(col_profiles: List[ColumnProfile], row_count: int) -> float:
        """Estimate in-memory size in MB based on column dtypes and row count."""
        total_bytes = 0
        for col in col_profiles:
            dtype_key = col.dtype.split("[")[0]  # strip e.g. datetime64[ns]
            bytes_per_el = _DTYPE_BYTES.get(dtype_key, 50)
            total_bytes += bytes_per_el * row_count

        return total_bytes / (1024 ** 2)

    @staticmethod
    def _file_hash(path: Path, max_bytes: int = 65_536) -> str:
        """Quick partial MD5 for file identity/reproducibility tracking."""
        h = hashlib.md5()
        with open(path, "rb") as f:
            chunk = f.read(max_bytes)
            h.update(chunk)
        return h.hexdigest()
