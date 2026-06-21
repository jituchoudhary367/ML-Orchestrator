"""Master API router — aggregates all v1 routes."""
from fastapi import APIRouter

from app.api.projects import router as projects_router
from app.api.datasets import router as datasets_router
from app.api.workflows import router as workflows_router
from app.api.experiments import router as experiments_router
from app.api.monitoring import router as monitoring_router

api_router = APIRouter()

api_router.include_router(projects_router, prefix="/projects", tags=["Projects"])
api_router.include_router(datasets_router, prefix="/datasets", tags=["Datasets"])
api_router.include_router(workflows_router, prefix="/agents", tags=["Orchestrator"])
api_router.include_router(experiments_router, prefix="/models", tags=["Models & Experiments"])
api_router.include_router(monitoring_router, prefix="/monitoring", tags=["Monitoring"])
