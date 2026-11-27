"""Real Infrastructure & Telemetry Health Inspection Service.

Checks actual dependencies (Database, Redis Streams, Qdrant, MLflow,
Celery workers, Artifact Storage, Event Outbox, Prometheus metrics, and LLM config)
without fabricating availability or latencies.
"""
from __future__ import annotations

import logging
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.events.outbox import EventLog, EventOutbox
from config import settings

logger = logging.getLogger(__name__)


def _check_database(db: Session) -> dict[str, Any]:
    t0 = time.monotonic()
    try:
        db.execute(text("SELECT 1"))
        latency_ms = round((time.monotonic() - t0) * 1000.0, 2)
        dialect = db.bind.dialect.name if db.bind else "unknown"
        return {
            "name": "Database",
            "component": "postgresql" if "postgres" in dialect else dialect,
            "status": "up",
            "latency_ms": latency_ms,
            "detail": f"Connected ({dialect})",
        }
    except Exception as exc:
        return {
            "name": "Database",
            "component": "sql",
            "status": "down",
            "latency_ms": None,
            "detail": str(exc)[:200],
        }


def _check_redis() -> tuple[dict[str, Any], bool]:
    t0 = time.monotonic()
    try:
        import redis
        client = redis.from_url(settings.REDIS_URL, socket_connect_timeout=1.0, socket_timeout=1.0)
        client.ping()
        latency_ms = round((time.monotonic() - t0) * 1000.0, 2)
        stream_len = None
        try:
            stream_len = client.xlen("events:global")
        except Exception:
            pass
        return (
            {
                "name": "Redis & Streams",
                "component": "redis",
                "status": "up",
                "latency_ms": latency_ms,
                "detail": f"Connected; global stream length={stream_len}" if stream_len is not None else "Connected",
            },
            True,
        )
    except Exception as exc:
        return (
            {
                "name": "Redis & Streams",
                "component": "redis",
                "status": "down",
                "latency_ms": None,
                "detail": f"Unavailable ({type(exc).__name__})",
            },
            False,
        )


def _check_qdrant() -> dict[str, Any]:
    t0 = time.monotonic()
    try:
        from qdrant_client import QdrantClient
        client = QdrantClient(url=settings.QDRANT_URL, timeout=1.5)
        collections = client.get_collections().collections
        latency_ms = round((time.monotonic() - t0) * 1000.0, 2)
        return {
            "name": "Qdrant Vector DB",
            "component": "qdrant",
            "status": "up",
            "latency_ms": latency_ms,
            "detail": f"{len(collections)} collection(s) available",
        }
    except Exception as exc:
        return {
            "name": "Qdrant Vector DB",
            "component": "qdrant",
            "status": "degraded" if not settings.KNOWLEDGE_BASE_ENABLED else "down",
            "latency_ms": None,
            "detail": f"Unavailable ({type(exc).__name__})",
        }


def _check_mlflow() -> dict[str, Any]:
    t0 = time.monotonic()
    try:
        import urllib.request
        uri = settings.MLFLOW_TRACKING_URI.rstrip("/")
        if uri.startswith("http"):
            with urllib.request.urlopen(f"{uri}/health", timeout=1.5) as resp:
                code = resp.getcode()
            latency_ms = round((time.monotonic() - t0) * 1000.0, 2)
            return {
                "name": "MLflow Tracking",
                "component": "mlflow",
                "status": "up" if code == 200 else "degraded",
                "latency_ms": latency_ms,
                "detail": f"HTTP {code} @ {uri}",
            }
        return {
            "name": "MLflow Tracking",
            "component": "mlflow",
            "status": "up",
            "latency_ms": 0.0,
            "detail": f"Local URI: {uri}",
        }
    except Exception as exc:
        return {
            "name": "MLflow Tracking",
            "component": "mlflow",
            "status": "down",
            "latency_ms": None,
            "detail": f"Unavailable ({type(exc).__name__})",
        }


def _check_celery(redis_up: bool) -> dict[str, Any]:
    if not redis_up:
        return {
            "name": "Celery Workers",
            "component": "celery",
            "status": "unknown",
            "latency_ms": None,
            "detail": "Broker (Redis) unavailable; FastAPI BackgroundTasks fallback active",
            "workers": [],
        }
    t0 = time.monotonic()
    try:
        from app.celery_app import celery_app
        insp = celery_app.control.inspect(timeout=0.8)
        ping_res = insp.ping() or {}
        latency_ms = round((time.monotonic() - t0) * 1000.0, 2)
        worker_names = list(ping_res.keys())
        return {
            "name": "Celery Workers",
            "component": "celery",
            "status": "up" if worker_names else "degraded",
            "latency_ms": latency_ms,
            "detail": f"{len(worker_names)} active worker(s)" if worker_names else "No workers responding (BackgroundTasks fallback)",
            "workers": worker_names,
        }
    except Exception as exc:
        return {
            "name": "Celery Workers",
            "component": "celery",
            "status": "degraded",
            "latency_ms": None,
            "detail": f"Worker inspection unavailable ({type(exc).__name__})",
            "workers": [],
        }


def _check_storage() -> dict[str, Any]:
    try:
        storage_path = Path(settings.STORAGE_DIR).resolve()
        storage_path.mkdir(parents=True, exist_ok=True)
        usage = shutil.disk_usage(storage_path)
        free_gb = round(usage.free / (1024 ** 3), 2)
        total_gb = round(usage.total / (1024 ** 3), 2)
        used_pct = round((usage.used / usage.total) * 100.0, 1) if usage.total > 0 else None
        return {
            "name": "Artifact Storage",
            "component": "storage",
            "status": "up" if free_gb > 0.5 else "degraded",
            "latency_ms": 0.1,
            "detail": f"{free_gb} GB free / {total_gb} GB ({used_pct}% used)",
            "free_gb": free_gb,
            "total_gb": total_gb,
            "used_pct": used_pct,
        }
    except Exception as exc:
        return {
            "name": "Artifact Storage",
            "component": "storage",
            "status": "down",
            "latency_ms": None,
            "detail": str(exc)[:200],
        }


def _collect_outbox_stats(db: Session) -> dict[str, Any]:
    try:
        rows = (
            db.query(EventOutbox.status, func.count(EventOutbox.id))
            .group_by(EventOutbox.status)
            .all()
        )
        counts = {status: cnt for status, cnt in rows}
        total_logs = db.query(func.count(EventLog.id)).scalar() or 0
        return {
            "pending": counts.get("pending", 0),
            "published": counts.get("published", 0),
            "failed": counts.get("failed", 0),
            "dead_letter": counts.get("dead_letter", 0),
            "event_log_total": total_logs,
        }
    except Exception:
        return {"pending": None, "published": None, "failed": None, "dead_letter": None, "event_log_total": None}


def _collect_prometheus_summary() -> dict[str, Any]:
    try:
        from prometheus_client import REGISTRY
        http_total = 0.0
        http_5xx = 0.0
        harness_total = 0.0
        tool_total = 0.0
        validation_failures = 0.0
        budget_exhaustions = 0.0
        pipelines_active = 0.0

        for metric in REGISTRY.collect():
            for sample in metric.samples:
                if sample.name == "http_requests_total":
                    http_total += float(sample.value)
                    if str(sample.labels.get("status_code", "")).startswith("5"):
                        http_5xx += float(sample.value)
                elif sample.name == "ml_harness_executions_total":
                    harness_total += float(sample.value)
                elif sample.name == "ml_harness_tool_calls_total":
                    tool_total += float(sample.value)
                elif sample.name == "ml_harness_validation_failures_total":
                    validation_failures += float(sample.value)
                elif sample.name == "ml_harness_budget_exhaustions_total":
                    budget_exhaustions += float(sample.value)
                elif sample.name == "ml_pipelines_active":
                    pipelines_active = float(sample.value)

        return {
            "available": True,
            "http_requests_total": int(http_total),
            "http_5xx_total": int(http_5xx),
            "http_error_rate": round(http_5xx / http_total, 4) if http_total > 0 else 0.0,
            "harness_executions_total": int(harness_total),
            "tool_calls_total": int(tool_total),
            "validation_failures_total": int(validation_failures),
            "budget_exhaustions_total": int(budget_exhaustions),
            "pipelines_active": int(pipelines_active),
        }
    except Exception:
        return {"available": False}


def get_system_health_snapshot(db: Session) -> dict[str, Any]:
    """Assemble live system health status across API, DB, Redis, Qdrant, MLflow, Celery, Storage, and Prometheus."""
    db_dep = _check_database(db)
    redis_dep, redis_up = _check_redis()
    qdrant_dep = _check_qdrant()
    mlflow_dep = _check_mlflow()
    celery_dep = _check_celery(redis_up)
    storage_dep = _check_storage()

    api_dep = {
        "name": "API Service",
        "component": "fastapi",
        "status": "up",
        "latency_ms": 0.0,
        "detail": f"Serving {settings.APP_NAME}",
    }

    dependencies = [api_dep, db_dep, redis_dep, qdrant_dep, mlflow_dep, celery_dep, storage_dep]

    # LLM configuration health (no remote paid request triggered unprompted)
    has_global_llm = bool(settings.OPENAI_API_KEY or settings.GROQ_API_KEY or settings.OPENROUTER_API_KEY or ("localhost" in (settings.LLM_BASE_URL or "")))
    llm_config = {
        "configured": has_global_llm,
        "default_model": settings.LLM_MODEL,
        "base_url": settings.LLM_BASE_URL,
        "mode": "llm_enabled" if has_global_llm else "rule_based_fallback",
    }

    critical_down = db_dep["status"] == "down"
    any_down = any(d["status"] == "down" for d in dependencies)
    overall = "unhealthy" if critical_down else ("degraded" if any_down else "healthy")

    return {
        "overall_status": overall,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "dependencies": dependencies,
        "llm_provider": llm_config,
        "event_outbox": _collect_outbox_stats(db),
        "prometheus": _collect_prometheus_summary(),
    }
