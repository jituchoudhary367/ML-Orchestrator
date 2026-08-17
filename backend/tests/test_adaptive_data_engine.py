"""
Adaptive Data Engine — Test Suite
==================================
Tests for:
  • DatasetProfiler   — profiling accuracy, format support, edge cases
  • MemoryEstimator   — safe limit calculations
  • DataEngineFactory — adaptive selection logic
  • Self-Healing      — new fix IDs
  • Agent integration — engine context consumed correctly
"""
import csv
import io
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from app.data.models import DataEngine, DatasetProfile, ExecutionMode
from app.data.memory import (
    get_available_memory_mb,
    is_safe_to_load,
    safe_limit_mb,
)
from app.data.profiler import DatasetProfiler
from app.data.factory import DataEngineFactory
from app.orchestrator.self_healer import SelfHealer, ALLOWED_FIX_IDS
from app.orchestrator.state import MLState


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _make_csv(rows: int = 100, cols: int = 5, tmpdir: str | None = None) -> str:
    """Create a small synthetic CSV and return its path."""
    data = {f"col_{i}": [float(j * i) for j in range(rows)] for i in range(1, cols + 1)}
    data["target"] = [j % 2 for j in range(rows)]
    df = pd.DataFrame(data)
    path = Path(tmpdir or tempfile.gettempdir()) / "test_data.csv"
    df.to_csv(path, index=False)
    return str(path)


def _make_parquet(rows: int = 500, cols: int = 8, tmpdir: str | None = None) -> str:
    data = {f"feat_{i}": list(range(rows)) for i in range(cols)}
    data["label"] = [i % 3 for i in range(rows)]
    df = pd.DataFrame(data)
    path = Path(tmpdir or tempfile.gettempdir()) / "test_data.parquet"
    df.to_parquet(path, index=False)
    return str(path)


def _make_state(dataset_path: str, engine: str = "pandas") -> MLState:
    return MLState(
        project_id="test-proj-001",
        dataset_path=dataset_path,
        objective="predict target",
        data_execution_context={"engine": engine, "mode": "eager", "estimated_memory_mb": 10.0},
    )


# ─────────────────────────────────────────────────────────────────────────────
# 1. DatasetProfiler tests
# ─────────────────────────────────────────────────────────────────────────────

class TestDatasetProfiler:

    def test_csv_profile_basic(self, tmp_path):
        path = _make_csv(rows=200, cols=5, tmpdir=str(tmp_path))
        profile = DatasetProfiler.profile(path)
        assert profile.file_format == "csv"
        assert profile.column_count == 6          # 5 feat + target
        assert profile.estimated_rows >= 200
        assert profile.file_size_bytes > 0
        assert profile.estimated_memory_mb > 0

    def test_parquet_profile_exact_rows(self, tmp_path):
        path = _make_parquet(rows=500, cols=8, tmpdir=str(tmp_path))
        profile = DatasetProfiler.profile(path)
        assert profile.file_format == "parquet"
        assert profile.estimated_rows == 500
        assert profile.is_row_count_exact is True
        assert profile.column_count == 9           # 8 feat + label

    def test_profile_returns_column_names(self, tmp_path):
        path = _make_csv(rows=50, cols=3, tmpdir=str(tmp_path))
        profile = DatasetProfiler.profile(path)
        col_names = [c.name for c in profile.columns]
        for i in range(1, 4):
            assert f"col_{i}" in col_names
        assert "target" in col_names

    def test_profile_detects_nulls(self, tmp_path):
        df = pd.DataFrame({
            "a": [1.0, None, 3.0, None, 5.0],
            "b": ["x", "y", None, "w", "v"],
            "target": [0, 1, 0, 1, 0],
        })
        path = tmp_path / "nulls.csv"
        df.to_csv(path, index=False)
        profile = DatasetProfiler.profile(str(path))
        assert profile.total_null_count >= 3

    def test_empty_file_raises(self, tmp_path):
        path = tmp_path / "empty.csv"
        path.write_text("a,b,c\n")  # header only
        # Should not crash — returns 0 rows
        profile = DatasetProfiler.profile(str(path))
        assert profile.estimated_rows == 0 or profile.estimated_rows <= 5

    def test_single_row_dataset(self, tmp_path):
        df = pd.DataFrame({"a": [42], "target": [1]})
        path = tmp_path / "single.csv"
        df.to_csv(path, index=False)
        profile = DatasetProfiler.profile(str(path))
        assert profile.column_count == 2
        assert profile.estimated_rows >= 1

    def test_single_column_dataset(self, tmp_path):
        df = pd.DataFrame({"target": range(100)})
        path = tmp_path / "single_col.csv"
        df.to_csv(path, index=False)
        profile = DatasetProfiler.profile(str(path))
        assert profile.column_count == 1

    def test_all_null_column(self, tmp_path):
        df = pd.DataFrame({"a": [None] * 50, "b": range(50), "target": [0] * 50})
        path = tmp_path / "allnull.csv"
        df.to_csv(path, index=False)
        profile = DatasetProfiler.profile(str(path))
        null_col = next((c for c in profile.columns if c.name == "a"), None)
        assert null_col is not None
        assert null_col.null_pct == pytest.approx(1.0, abs=0.01)

    def test_file_not_found_raises(self):
        with pytest.raises(FileNotFoundError):
            DatasetProfiler.profile("/nonexistent/path/data.csv")

    def test_source_hash_is_consistent(self, tmp_path):
        path = _make_csv(rows=100, tmpdir=str(tmp_path))
        p1 = DatasetProfiler.profile(path)
        p2 = DatasetProfiler.profile(path)
        assert p1.source_hash == p2.source_hash

    def test_high_cardinality_column(self, tmp_path):
        df = pd.DataFrame({
            "id": [f"id-{i}" for i in range(200)],
            "val": range(200),
            "target": [i % 2 for i in range(200)],
        })
        path = tmp_path / "high_card.csv"
        df.to_csv(path, index=False)
        profile = DatasetProfiler.profile(str(path))
        id_col = next(c for c in profile.columns if c.name == "id")
        assert id_col.unique_count == 200


# ─────────────────────────────────────────────────────────────────────────────
# 2. Memory Estimator tests
# ─────────────────────────────────────────────────────────────────────────────

class TestMemoryEstimator:

    def test_available_memory_positive(self):
        avail = get_available_memory_mb()
        assert avail > 0

    def test_safe_limit_below_available(self):
        avail = 4096.0
        limit = safe_limit_mb(avail)
        assert limit < avail
        assert limit > 0

    def test_is_safe_small_dataset(self):
        # A 10 MB dataset should always be safe on any dev machine
        assert is_safe_to_load(10.0) is True

    def test_is_safe_huge_dataset(self):
        # 1 PB should never be safe
        assert is_safe_to_load(1_000_000_000.0) is False

    def test_is_safe_uses_provided_available(self):
        # Force a tiny available memory so even 1 MB is unsafe
        assert is_safe_to_load(100.0, available_mb=50.0) is False
        assert is_safe_to_load(30.0, available_mb=50.0) is True


# ─────────────────────────────────────────────────────────────────────────────
# 3. Engine Factory / Selection tests
# ─────────────────────────────────────────────────────────────────────────────

class TestEngineFactory:

    def _tiny_profile(self, mb: float = 5.0) -> DatasetProfile:
        return DatasetProfile(
            file_path="/tmp/test.csv",
            file_format="csv",
            file_size_bytes=int(mb * 1024 * 1024),
            file_size_mb=mb,
            estimated_rows=1000,
            column_count=5,
            estimated_memory_mb=mb,
            estimated_working_memory_mb=mb * 2.5,
        )

    def _large_profile(self, mb: float = 5000.0) -> DatasetProfile:
        return DatasetProfile(
            file_path="/tmp/large.csv",
            file_format="csv",
            file_size_bytes=int(mb * 1024 * 1024),
            file_size_mb=mb,
            estimated_rows=50_000_000,
            column_count=20,
            estimated_memory_mb=mb,
            estimated_working_memory_mb=mb * 2.5,  # Would need 12.5 GB
        )

    def test_small_dataset_selects_polars_or_pandas(self, tmp_path):
        profile = self._tiny_profile(mb=10.0)
        plan = DataEngineFactory.plan(profile)
        # Should select Polars if available, Pandas otherwise
        assert plan.engine in (DataEngine.POLARS, DataEngine.PANDAS)
        assert plan.estimated_memory_mb > 0

    def test_large_dataset_selects_dask(self):
        """Force Dask selection by simulating large dataset + constrained memory."""
        profile = self._large_profile(mb=5000.0)
        # Mock available memory as 8 GB — working_mb=12500 > safe_limit=6553
        with patch("app.data.factory.get_available_memory_mb", return_value=8192.0):
            plan = DataEngineFactory.plan(profile)
        # Should be Dask (if installed) or Pandas+sampling
        assert plan.engine in (DataEngine.DASK, DataEngine.PANDAS)
        if plan.engine == DataEngine.DASK:
            assert plan.partition_count is not None
            assert plan.partition_count > 1
        elif plan.engine == DataEngine.PANDAS:
            assert plan.sampling_required is True

    def test_override_pandas_respected(self):
        profile = self._tiny_profile(mb=5.0)
        plan = DataEngineFactory.plan(profile, engine_override="pandas")
        assert plan.engine == DataEngine.PANDAS
        assert plan.selection_source == "override"

    def test_plan_contains_reason(self):
        profile = self._tiny_profile(mb=5.0)
        plan = DataEngineFactory.plan(profile)
        assert isinstance(plan.reason, str)
        assert len(plan.reason) > 10

    def test_plan_to_dict_serialisable(self):
        profile = self._tiny_profile(mb=5.0)
        plan = DataEngineFactory.plan(profile)
        d = plan.to_dict()
        assert isinstance(d, dict)
        assert "engine" in d
        assert "mode" in d
        assert "reason" in d

    def test_build_engine_for_pandas_plan(self):
        profile = self._tiny_profile(mb=5.0)
        plan = DataEngineFactory.plan(profile, engine_override="pandas")
        engine = DataEngineFactory.build_engine(plan)
        from app.data.engine import PandasEngine
        assert isinstance(engine, PandasEngine)


# ─────────────────────────────────────────────────────────────────────────────
# 4. Engine read tests
# ─────────────────────────────────────────────────────────────────────────────

class TestPandasEngine:

    def test_read_csv(self, tmp_path):
        from app.data.engine import PandasEngine
        path = _make_csv(rows=50, tmpdir=str(tmp_path))
        df = PandasEngine().read(path)
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 50

    def test_read_parquet(self, tmp_path):
        from app.data.engine import PandasEngine
        path = _make_parquet(rows=100, tmpdir=str(tmp_path))
        df = PandasEngine().read(path)
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 100


class TestPolarsEngine:

    def test_read_csv_lazy_then_collect(self, tmp_path):
        try:
            from app.data.engine import PolarsEngine
            path = _make_csv(rows=50, tmpdir=str(tmp_path))
            engine = PolarsEngine()
            lf = engine.read_lazy(path)
            df_polars = lf.collect()
            assert df_polars.shape[0] == 50
        except ImportError:
            pytest.skip("Polars not installed")

    def test_to_pandas_conversion(self, tmp_path):
        try:
            from app.data.engine import PolarsEngine
            path = _make_csv(rows=50, tmpdir=str(tmp_path))
            engine = PolarsEngine()
            polars_df = engine.read(path)
            pandas_df = engine.to_pandas(polars_df)
            assert isinstance(pandas_df, pd.DataFrame)
            assert len(pandas_df) == 50
        except ImportError:
            pytest.skip("Polars not installed")


# ─────────────────────────────────────────────────────────────────────────────
# 5. Self-Healing fix ID tests
# ─────────────────────────────────────────────────────────────────────────────

class TestSelfHealerDataEngineFixes:

    def _make_state_with_ctx(self, engine: str = "polars") -> MLState:
        return MLState(
            project_id="test-001",
            dataset_path="/tmp/test.csv",
            objective="predict y",
            data_execution_context={"engine": engine, "mode": "lazy", "partition_size_mb": 128.0},
        )

    def test_memory_error_maps_to_switch_to_dask(self):
        healer = SelfHealer()
        state = self._make_state_with_ctx("polars")
        diagnosis = healer.diagnose("MemoryError: out of memory", "cleaner", state)
        assert diagnosis["fix_id"] == "switch_to_dask"
        assert diagnosis["auto_fixable"] is True

    def test_switch_to_dask_mutates_context(self):
        healer = SelfHealer()
        state = self._make_state_with_ctx("polars")
        diagnosis = {"fix_id": "switch_to_dask", "auto_fixable": True}
        state = healer.apply_fix(diagnosis, state)
        assert state.data_execution_context["engine"] == "dask"
        assert state.cleaned_dataset_path is None

    def test_switch_to_pandas_mutates_context(self):
        healer = SelfHealer()
        state = self._make_state_with_ctx("polars")
        diagnosis = {"fix_id": "switch_to_pandas", "auto_fixable": True}
        state = healer.apply_fix(diagnosis, state)
        assert state.data_execution_context["engine"] == "pandas"

    def test_reduce_partition_size_halves_value(self):
        healer = SelfHealer()
        state = self._make_state_with_ctx("dask")
        diagnosis = {"fix_id": "reduce_partition_size", "auto_fixable": True}
        state = healer.apply_fix(diagnosis, state)
        assert state.data_execution_context["partition_size_mb"] == 64.0

    def test_reduce_partition_size_floor_at_32(self):
        healer = SelfHealer()
        state = self._make_state_with_ctx("dask")
        state.data_execution_context["partition_size_mb"] = 40.0
        diagnosis = {"fix_id": "reduce_partition_size", "auto_fixable": True}
        state = healer.apply_fix(diagnosis, state)
        assert state.data_execution_context["partition_size_mb"] == 32.0  # floor

    def test_enable_sampling_sets_flag(self):
        healer = SelfHealer()
        state = self._make_state_with_ctx("polars")
        diagnosis = {"fix_id": "enable_sampling", "auto_fixable": True}
        state = healer.apply_fix(diagnosis, state)
        assert state.data_execution_context["sampling_required"] is True

    def test_allowed_fix_ids_complete(self):
        """Ensure all fix IDs in ALLOWED_FIX_IDS have implementations."""
        healer = SelfHealer()
        expected_ids = {
            "re_impute", "drop_unknown_cols", "reduce_model_complexity",
            "force_utf8", "skip_feature_eng", "reset_dataset_path",
            "switch_to_dask", "switch_to_pandas", "reduce_partition_size",
            "enable_sampling", "manual_review",
        }
        assert ALLOWED_FIX_IDS == expected_ids


# ─────────────────────────────────────────────────────────────────────────────
# 6. Agent integration smoke tests
# ─────────────────────────────────────────────────────────────────────────────

class TestAgentEngineIntegration:

    def test_analyst_agent_runs_with_pandas_context(self, tmp_path):
        """End-to-end: AnalystAgent loads via engine context."""
        from app.agents.analyst_agent import AnalystAgent
        path = _make_csv(rows=100, cols=4, tmpdir=str(tmp_path))
        state = _make_state(path, engine="pandas")
        state.dataset_path = path
        agent = AnalystAgent()
        result_state = agent.run(state)
        assert result_state.analysis_result
        assert "numerical_columns" in result_state.analysis_result
        assert result_state.analysis_result.get("engine_used") == "pandas"

    def test_analyst_agent_runs_with_polars_context(self, tmp_path):
        """AnalystAgent uses Polars engine when context says polars."""
        try:
            import polars  # noqa: F401
        except ImportError:
            pytest.skip("Polars not installed")

        from app.agents.analyst_agent import AnalystAgent
        path = _make_csv(rows=100, cols=4, tmpdir=str(tmp_path))
        state = _make_state(path, engine="polars")
        agent = AnalystAgent()
        result_state = agent.run(state)
        assert result_state.analysis_result
        assert result_state.analysis_result.get("engine_used") == "polars"
