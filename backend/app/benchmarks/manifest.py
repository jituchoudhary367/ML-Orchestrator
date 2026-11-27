"""Reproducible Benchmark Environment & Version Manifest."""
from __future__ import annotations

import importlib.metadata
import os
import platform
import subprocess
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from app.evaluation.evaluators.base import EvaluatorRegistry
from app.harness.contracts import default_contract_registry
from app.orchestrator.self_healer import MAX_SELF_HEAL_RETRIES
from config import settings

BENCHMARK_SUITE_VERSION = "1.0.0"
PLATFORM_SYSTEM_VERSION = "0.5.0-phase5"


def _pkg_version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except Exception:
        return "not-installed"


def _git_commit_short() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            timeout=2,
        )
        return out.decode().strip()
    except Exception:
        return "unknown"


class BenchmarkEnvironmentManifest(BaseModel):
    """Pinned reproducibility manifest captured before every benchmark run."""

    benchmark_suite_version: str = BENCHMARK_SUITE_VERSION
    system_version: str = PLATFORM_SYSTEM_VERSION
    git_commit: str = "unknown"
    harness_version: str = "1.0.0"
    timestamp_utc: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    python_version: str = platform.python_version()
    platform_os: str = platform.platform()
    cpu_count: int = os.cpu_count() or 1
    llm_mode: str = "heuristic_offline"
    llm_model_config: dict[str, str] = Field(default_factory=dict)
    agent_contract_versions: dict[str, str] = Field(default_factory=dict)
    evaluator_names: list[str] = Field(default_factory=list)
    dependency_versions: dict[str, str] = Field(default_factory=dict)
    execution_policies: dict[str, Any] = Field(default_factory=dict)


def collect_benchmark_manifest(llm_mode: str = "heuristic_offline") -> BenchmarkEnvironmentManifest:
    """Capture actual runtime versions, active contracts, evaluators, and policies."""
    contracts = {
        agent_id: contract.version
        for agent_id, contract in default_contract_registry.list_contracts().items()
    }
    evaluators = [
        e["name"] if isinstance(e, dict) else str(e)
        for e in EvaluatorRegistry.list_evaluators()
    ]
    deps = {
        pkg: _pkg_version(pkg)
        for pkg in (
            "fastapi",
            "langgraph",
            "scikit-learn",
            "xgboost",
            "lightgbm",
            "pandas",
            "polars",
            "dask",
            "mlflow",
            "shap",
            "sqlalchemy",
        )
    }
    return BenchmarkEnvironmentManifest(
        git_commit=_git_commit_short(),
        llm_mode=llm_mode,
        llm_model_config={
            "llm_model": settings.LLM_MODEL,
            "llm_base_url": settings.LLM_BASE_URL,
        },
        agent_contract_versions=contracts,
        evaluator_names=evaluators,
        dependency_versions=deps,
        execution_policies={
            "max_self_heal_retries": MAX_SELF_HEAL_RETRIES,
            "data_engine_dask_min_mb": settings.DATA_ENGINE_DASK_MIN_MB,
            "data_engine_sample_rows": settings.DATA_ENGINE_SAMPLE_ROWS,
            "data_engine_memory_threshold": settings.DATA_ENGINE_MEMORY_THRESHOLD,
            "drift_threshold": settings.DRIFT_THRESHOLD,
            "performance_drop_threshold": settings.PERFORMANCE_DROP_THRESHOLD,
        },
    )
