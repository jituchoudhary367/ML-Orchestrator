"""Master API router — aggregates all v1 routes."""
from fastapi import APIRouter

from app.api.alerts import router as alerts_router
from app.api.auth import router as auth_router
from app.api.datasets import router as datasets_router
from app.api.deployments import router as deployments_router
from app.api.events import router as events_router
from app.api.experiments import router as experiments_router
from app.api.monitoring import router as monitoring_router
from app.api.notifications import router as notifications_router
from app.api.overrides import router as overrides_router
from app.api.projects import router as projects_router
from app.api.reports import router as reports_router
from app.api.workflows import router as workflows_router
from app.api.evaluation import router as evaluation_router
from app.api.observability import router as observability_router
from app.observability.health import router as health_router

api_router = APIRouter()

# ── Auth & Users ───────────────────────────────────────────────────────────
api_router.include_router(auth_router, prefix="/auth", tags=["Auth"])

# ── Core Resources ─────────────────────────────────────────────────────────
api_router.include_router(projects_router, prefix="/projects", tags=["Projects"])
api_router.include_router(datasets_router, prefix="/datasets", tags=["Datasets"])
api_router.include_router(workflows_router, prefix="/agents", tags=["Orchestrator"])
api_router.include_router(experiments_router, prefix="/models", tags=["Models & Experiments"])
api_router.include_router(monitoring_router, prefix="/monitoring", tags=["Monitoring"])

# ── Phase 2 ────────────────────────────────────────────────────────────────
api_router.include_router(notifications_router, prefix="/notifications", tags=["Notifications"])
api_router.include_router(deployments_router, prefix="/deployments", tags=["Deployments"])
api_router.include_router(reports_router, prefix="/reports", tags=["Reports"])
api_router.include_router(alerts_router, prefix="/alerts", tags=["Alert Rules"])
api_router.include_router(overrides_router, prefix="/overrides", tags=["Reviewer Overrides"])

# ── Real-Time Gateway (Phase 3) ────────────────────────────────────────────
api_router.include_router(events_router, prefix="/events", tags=["Real-Time Events"])

# ── Observability (Phase 3 & Phase 4) ────────────────────────────────────
api_router.include_router(health_router, prefix="/observability", tags=["Observability"])
api_router.include_router(observability_router, prefix="/observability", tags=["Observability"])

# ── Evaluation Engine (Phase 3) ──────────────────────────────────────────
api_router.include_router(evaluation_router)


