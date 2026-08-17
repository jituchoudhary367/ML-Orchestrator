"""
Execution Planner + Engine Factory
====================================
Turns a DatasetProfile into an ExecutionPlan and instantiates the correct
engine (Polars / Dask / Pandas).

Selection logic
---------------
1. If a user-specified engine override is provided AND it is memory-safe →
   honour the override.
2. Working memory estimate > safe limit → Dask.
3. Working memory estimate ≤ safe limit AND Polars is available → Polars.
4. Fallback → Pandas (always available).

"Working memory" = estimated raw memory × overhead factor (encoding,
intermediate copies, etc.).  The factor is configurable in config.py.
"""
from __future__ import annotations

import logging
from typing import Optional

from app.data.engine import DaskEngine, PandasEngine, PolarsEngine
from app.data.memory import get_available_memory_mb, safe_limit_mb
from app.data.models import (
    DataEngine,
    DataExecutionContext,
    DatasetProfile,
    ExecutionMode,
    ExecutionPlan,
)
from config import settings

logger = logging.getLogger(__name__)

# Attempt to read installed engine versions for reproducibility metadata
def _polars_version() -> Optional[str]:
    try:
        import polars as pl
        return pl.__version__
    except ImportError:
        return None


def _dask_version() -> Optional[str]:
    try:
        import dask
        return dask.__version__
    except ImportError:
        return None


class DataEngineFactory:
    """
    Build an ExecutionPlan from a DatasetProfile and instantiate the engine.

    Usage
    -----
    ctx = DataEngineFactory.plan_and_build(profile)
    # ctx.plan.engine == DataEngine.POLARS / DASK / PANDAS
    # ctx.engine_instance — the concrete engine object
    """

    @classmethod
    def plan(
        cls,
        profile: DatasetProfile,
        engine_override: Optional[str] = None,
    ) -> ExecutionPlan:
        """
        Produce an ExecutionPlan without instantiating the engine.

        Parameters
        ----------
        profile:
            Dataset profile from DatasetProfiler.
        engine_override:
            Explicit engine name ("polars" / "dask" / "pandas").
            Will be honoured only if it passes the memory safety check.
        """
        available_mb = get_available_memory_mb()
        limit_mb = safe_limit_mb(available_mb)
        working_mb = profile.estimated_working_memory_mb
        dataset_mb = profile.file_size_mb

        polars_ver = _polars_version()
        dask_ver = _dask_version()

        # ── Handle override ────────────────────────────────────────────────
        if engine_override:
            eng_key = engine_override.lower()
            if eng_key == "pandas":
                return cls._make_plan(
                    engine=DataEngine.PANDAS,
                    mode=ExecutionMode.EAGER,
                    working_mb=working_mb,
                    available_mb=available_mb,
                    limit_mb=limit_mb,
                    profile=profile,
                    reason=f"User-requested engine override: pandas",
                    source="override",
                )
            elif eng_key == "dask" and dask_ver:
                return cls._make_dask_plan(
                    working_mb=working_mb,
                    available_mb=available_mb,
                    limit_mb=limit_mb,
                    dataset_mb=dataset_mb,
                    profile=profile,
                    reason="User-requested engine override: dask",
                    source="override",
                    engine_version=dask_ver,
                )
            elif eng_key == "polars" and polars_ver:
                if working_mb <= limit_mb:
                    return cls._make_plan(
                        engine=DataEngine.POLARS,
                        mode=ExecutionMode.LAZY,
                        working_mb=working_mb,
                        available_mb=available_mb,
                        limit_mb=limit_mb,
                        profile=profile,
                        reason="User-requested engine override: polars",
                        source="override",
                        engine_version=polars_ver,
                    )
                else:
                    logger.warning(
                        "[EngineFactory] Polars override requested but working memory "
                        f"({working_mb:.0f} MB) exceeds safe limit ({limit_mb:.0f} MB). "
                        "Falling back to Dask."
                    )
            else:
                logger.warning(
                    f"[EngineFactory] Override '{engine_override}' not available or unrecognised. "
                    "Using adaptive selection."
                )

        # ── Adaptive selection ─────────────────────────────────────────────
        if working_mb > limit_mb:
            # Out-of-core required
            if dask_ver:
                return cls._make_dask_plan(
                    working_mb=working_mb,
                    available_mb=available_mb,
                    limit_mb=limit_mb,
                    dataset_mb=dataset_mb,
                    profile=profile,
                    reason=(
                        f"Working memory estimate ({working_mb:.0f} MB) exceeds safe limit "
                        f"({limit_mb:.0f} MB). Dask partitioned processing selected."
                    ),
                    source="adaptive",
                    engine_version=dask_ver,
                )
            elif settings.DATA_ENGINE_ALLOW_SAMPLING:
                # Dask not available + dataset too large → warn + sample
                logger.warning(
                    f"[EngineFactory] Dataset requires {working_mb:.0f} MB but only "
                    f"{limit_mb:.0f} MB is safe and Dask is unavailable. "
                    "Sampling will be applied."
                )
                return cls._make_plan(
                    engine=DataEngine.PANDAS,
                    mode=ExecutionMode.EAGER,
                    working_mb=min(working_mb, limit_mb),
                    available_mb=available_mb,
                    limit_mb=limit_mb,
                    profile=profile,
                    reason=(
                        f"Dataset too large ({working_mb:.0f} MB) and Dask is unavailable. "
                        "Pandas with sampling selected."
                    ),
                    source="fallback",
                    sampling_required=True,
                    sample_fraction=limit_mb / max(working_mb, 1),
                )
            else:
                raise MemoryError(
                    f"Dataset requires ~{working_mb:.0f} MB but only {limit_mb:.0f} MB "
                    "is safe. Dask is not available and sampling is disabled. "
                    "Enable DATA_ENGINE_ALLOW_SAMPLING or install dask."
                )

        # Dataset fits in memory
        if polars_ver:
            return cls._make_plan(
                engine=DataEngine.POLARS,
                mode=ExecutionMode.LAZY,
                working_mb=working_mb,
                available_mb=available_mb,
                limit_mb=limit_mb,
                profile=profile,
                reason=(
                    f"Working memory estimate ({working_mb:.0f} MB) fits within safe limit "
                    f"({limit_mb:.0f} MB). Polars lazy selected."
                ),
                source="adaptive",
                engine_version=polars_ver,
            )
        else:
            return cls._make_plan(
                engine=DataEngine.PANDAS,
                mode=ExecutionMode.EAGER,
                working_mb=working_mb,
                available_mb=available_mb,
                limit_mb=limit_mb,
                profile=profile,
                reason=(
                    f"Dataset fits in memory ({working_mb:.0f} MB ≤ {limit_mb:.0f} MB). "
                    "Polars not available; Pandas selected."
                ),
                source="fallback",
            )

    @classmethod
    def build_engine(cls, plan: ExecutionPlan):
        """Instantiate the engine from a plan."""
        if plan.engine == DataEngine.POLARS:
            return PolarsEngine()
        elif plan.engine == DataEngine.DASK:
            return DaskEngine(partition_size_mb=plan.partition_size_mb)
        else:
            return PandasEngine()

    @classmethod
    def plan_and_build(
        cls,
        profile: DatasetProfile,
        engine_override: Optional[str] = None,
    ) -> tuple[ExecutionPlan, object]:
        """
        Convenience method: plan + instantiate engine.

        Returns
        -------
        (ExecutionPlan, engine_instance)
        """
        plan = cls.plan(profile, engine_override=engine_override)
        engine = cls.build_engine(plan)
        logger.info(
            f"[EngineFactory] Selected engine={plan.engine.value} "
            f"mode={plan.mode.value} | {plan.reason}"
        )
        return plan, engine

    # ── Internal builders ─────────────────────────────────────────────────────

    @staticmethod
    def _make_plan(
        engine: DataEngine,
        mode: ExecutionMode,
        working_mb: float,
        available_mb: float,
        limit_mb: float,
        profile: DatasetProfile,
        reason: str,
        source: str = "adaptive",
        engine_version: Optional[str] = None,
        sampling_required: bool = False,
        sample_fraction: Optional[float] = None,
    ) -> ExecutionPlan:
        return ExecutionPlan(
            engine=engine,
            mode=mode,
            dataset_size_mb=profile.file_size_mb,
            estimated_rows=profile.estimated_rows,
            estimated_memory_mb=working_mb,
            available_memory_mb=available_mb,
            safe_memory_limit_mb=limit_mb,
            sampling_required=sampling_required,
            sample_fraction=sample_fraction,
            reason=reason,
            selection_source=source,
            engine_version=engine_version,
        )

    @staticmethod
    def _make_dask_plan(
        working_mb: float,
        available_mb: float,
        limit_mb: float,
        dataset_mb: float,
        profile: DatasetProfile,
        reason: str,
        source: str = "adaptive",
        engine_version: Optional[str] = None,
    ) -> ExecutionPlan:
        target_partition_mb = settings.DATA_ENGINE_DASK_PARTITION_MB
        partition_count = max(1, int(dataset_mb / target_partition_mb))

        return ExecutionPlan(
            engine=DataEngine.DASK,
            mode=ExecutionMode.PARTITIONED,
            dataset_size_mb=dataset_mb,
            estimated_rows=profile.estimated_rows,
            estimated_memory_mb=working_mb,
            available_memory_mb=available_mb,
            safe_memory_limit_mb=limit_mb,
            partition_count=partition_count,
            partition_size_mb=target_partition_mb,
            reason=reason,
            selection_source=source,
            engine_version=engine_version,
        )
