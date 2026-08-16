"""
ML Orchestrator AI — FastAPI Application Entry Point
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config import settings
from app.database.session import create_tables
from app.api.router import api_router
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.audit import AuditMiddleware

# ── Logging setup ──────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("ml_orchestrator.log"),
    ],
)
logger = logging.getLogger("ml_orchestrator")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan — startup and shutdown hooks."""
    logger.info("Starting ML Orchestrator AI...")
    # Ensure storage directories exist
    settings.ensure_dirs()
    # Create all DB tables (idempotent)
    create_tables()
    logger.info("Database tables ensured.")

    # Start the outbox publisher background task
    from app.events.publisher import start_outbox_publisher
    publisher_task = start_outbox_publisher()
    logger.info("Event outbox publisher started.")

    yield

    # Graceful shutdown
    logger.info("Shutting down ML Orchestrator AI.")
    publisher_task.cancel()
    try:
        await publisher_task
    except Exception:
        pass
    logger.info("Outbox publisher stopped.")



# ── FastAPI app ─────────────────────────────────────────────────────────────
app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "Autonomous ML lifecycle orchestration: upload a dataset, "
        "describe your objective, and watch the full ML pipeline run automatically."
    ),
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# ── CORS & Middlewares ──────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(AuditMiddleware)

# ── Routers ─────────────────────────────────────────────────────────────────
app.include_router(api_router, prefix="/api/v1")


@app.get("/health", tags=["health"])
def health_check():
    return {"status": "ok", "service": settings.APP_NAME}


@app.get("/", tags=["root"])
def root():
    return {
        "message": f"Welcome to {settings.APP_NAME}",
        "docs": "/docs",
    }
