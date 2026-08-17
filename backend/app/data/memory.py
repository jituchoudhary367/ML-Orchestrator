"""
Memory Estimator
================
Provides system memory introspection and safe-limit calculations used by
the execution planner to decide between Polars, Dask, and Pandas.

Key functions:
    get_available_memory_mb()  — available RAM right now
    get_total_memory_mb()      — total installed RAM
    is_safe_to_load()          — True if estimated_mb fits in the safe limit
    safe_limit_mb()            — threshold that must not be crossed
"""
from __future__ import annotations

import logging

from config import settings

logger = logging.getLogger(__name__)

# ── Optional psutil for accurate system memory info ───────────────────────────
try:
    import psutil as _psutil

    _PSUTIL_AVAILABLE = True
except ImportError:
    _psutil = None  # type: ignore[assignment]
    _PSUTIL_AVAILABLE = False
    logger.warning(
        "[MemoryEstimator] psutil not available — using conservative fallback (4 GB)."
    )

_FALLBACK_TOTAL_MB = 4096.0   # fallback when psutil absent


def get_total_memory_mb() -> float:
    """Return total installed RAM in MB."""
    if _PSUTIL_AVAILABLE:
        return _psutil.virtual_memory().total / (1024 ** 2)
    return _FALLBACK_TOTAL_MB


def get_available_memory_mb() -> float:
    """
    Return currently available RAM in MB.
    Uses psutil.virtual_memory().available when psutil is present;
    falls back to 50 % of the fallback total.
    """
    if _PSUTIL_AVAILABLE:
        return _psutil.virtual_memory().available / (1024 ** 2)
    return _FALLBACK_TOTAL_MB * 0.50


def safe_limit_mb(available_mb: float | None = None) -> float:
    """
    Return the safe memory limit in MB.

    Calculated as:
        available_memory × DATA_ENGINE_MEMORY_THRESHOLD

    The threshold is configurable (default 80 %).  This leaves headroom for
    the operating system, other processes, and JVM/Python interpreter overhead.
    """
    avail = available_mb if available_mb is not None else get_available_memory_mb()
    return avail * settings.DATA_ENGINE_MEMORY_THRESHOLD


def is_safe_to_load(estimated_mb: float, available_mb: float | None = None) -> bool:
    """
    Return True if *estimated_mb* fits within the safe memory limit.

    Parameters
    ----------
    estimated_mb:
        Estimated in-memory dataset size (from DatasetProfiler).
    available_mb:
        Optional override for available memory (useful in tests).
    """
    limit = safe_limit_mb(available_mb)
    safe = estimated_mb <= limit
    if not safe:
        logger.warning(
            f"[MemoryEstimator] Estimated {estimated_mb:.0f} MB exceeds "
            f"safe limit {limit:.0f} MB "
            f"(available: {available_mb or get_available_memory_mb():.0f} MB, "
            f"threshold: {settings.DATA_ENGINE_MEMORY_THRESHOLD:.0%})"
        )
    return safe


def log_memory_summary(estimated_mb: float) -> dict:
    """Return a memory summary dict suitable for logging and UI display."""
    avail = get_available_memory_mb()
    total = get_total_memory_mb()
    limit = safe_limit_mb(avail)
    return {
        "estimated_dataset_mb": round(estimated_mb, 1),
        "available_mb": round(avail, 1),
        "total_mb": round(total, 1),
        "safe_limit_mb": round(limit, 1),
        "threshold_pct": settings.DATA_ENGINE_MEMORY_THRESHOLD,
        "fits_in_memory": estimated_mb <= limit,
        "psutil_available": _PSUTIL_AVAILABLE,
    }
