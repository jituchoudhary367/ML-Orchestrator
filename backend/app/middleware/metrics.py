"""
Prometheus Metrics Middleware for ML Orchestrator.

Exports HTTP request metrics and ML pipeline metrics to /metrics.
"""
import time

from fastapi import Request
from prometheus_client import Counter, Gauge, Histogram
from starlette.middleware.base import BaseHTTPMiddleware

# ── HTTP Metrics ───────────────────────────────────────────────────────────
http_requests_total = Counter(
    "http_requests_total",
    "Total HTTP Requests",
    ["method", "endpoint", "status_code"]
)
http_request_duration_seconds = Histogram(
    "http_request_duration_seconds",
    "HTTP Request Duration",
    ["method", "endpoint"]
)

# ── ML Pipeline Metrics ────────────────────────────────────────────────────
pipelines_active = Gauge(
    "ml_pipelines_active",
    "Number of active running ML pipelines"
)
pipeline_stages_completed = Counter(
    "ml_pipeline_stages_completed_total",
    "Total completed ML pipeline stages",
    ["stage_name", "status"]
)
pipeline_stage_duration_seconds = Histogram(
    "ml_pipeline_stage_duration_seconds",
    "Duration of ML pipeline stages in seconds",
    ["stage_name"]
)

# ── Agent Harness Metrics ──────────────────────────────────────────────────
harness_executions_total = Counter(
    "ml_harness_executions_total",
    "Total harness-managed agent executions",
    ["agent_id", "outcome"]
)
harness_execution_duration_seconds = Histogram(
    "ml_harness_execution_duration_seconds",
    "Duration of harness-managed agent executions in seconds",
    ["agent_id"]
)
harness_tool_calls_total = Counter(
    "ml_harness_tool_calls_total",
    "Total tool calls routed through the Tool Gateway",
    ["agent_id", "tool_name", "status"]
)
harness_validation_failures_total = Counter(
    "ml_harness_validation_failures_total",
    "Total harness input/output/state validation failures",
    ["agent_id", "validation_stage"]
)
harness_budget_exhaustions_total = Counter(
    "ml_harness_budget_exhaustions_total",
    "Total harness execution budget exhaustions",
    ["agent_id", "budget_name"]
)

class PrometheusMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        method = request.method
        # Simplify endpoint path to avoid cardinality explosion on IDs
        path = request.url.path
        if "/api/v1/projects/" in path and len(path.split("/")) > 4:
            endpoint = "/api/v1/projects/{id}/..."
        elif "/api/v1/agents/" in path:
            endpoint = "/api/v1/agents/..."
        elif "/api/v1/models/" in path:
            endpoint = "/api/v1/models/..."
        else:
            endpoint = path

        start_time = time.time()
        
        try:
            response = await call_next(request)
            status_code = response.status_code
        except Exception:
            status_code = 500
            http_requests_total.labels(method=method, endpoint=endpoint, status_code=status_code).inc()
            raise
            
        duration = time.time() - start_time
        
        http_requests_total.labels(method=method, endpoint=endpoint, status_code=status_code).inc()
        http_request_duration_seconds.labels(method=method, endpoint=endpoint).observe(duration)
        
        return response
