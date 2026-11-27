"""
ML Orchestrator AI — FastAPI Application Entry Point
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import make_asgi_app
from pythonjsonlogger import jsonlogger

from app.api.router import api_router
from app.database.session import create_tables
from app.middleware.audit import AuditMiddleware
from app.middleware.metrics import PrometheusMiddleware
from app.middleware.rate_limit import RateLimitMiddleware
from config import settings

# ── Logging setup ──────────────────────────────────────────────────────────
logger = logging.getLogger("ml_orchestrator")
logger.setLevel(logging.DEBUG if settings.DEBUG else logging.INFO)

logHandler = logging.StreamHandler()
formatter = jsonlogger.JsonFormatter(
    "%(asctime)s %(levelname)s %(name)s %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%SZ"
)
logHandler.setFormatter(formatter)
logger.addHandler(logHandler)

# Also write JSON logs to file
fileHandler = logging.FileHandler("ml_orchestrator.json.log")
fileHandler.setFormatter(formatter)
logger.addHandler(fileHandler)

# Suppress overly verbose loggers
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan — startup and shutdown hooks."""
    logger.info("Starting ML Orchestrator AI...")
    for w in settings.validate_security_config():
        logger.warning(f"[SecurityConfig] {w}")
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
    import asyncio
    publisher_task.cancel()
    try:
        await publisher_task
    except asyncio.CancelledError:
        pass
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

# ── Metrics ─────────────────────────────────────────────────────────────────

app.add_middleware(PrometheusMiddleware)
metrics_app = make_asgi_app()
app.mount("/metrics", metrics_app)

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


@app.middleware("http")
async def security_hardening_middleware(request, call_next):
    """Enforce JSON body size caps on non-multipart requests and add security response headers."""
    from fastapi.responses import JSONResponse

    content_type = request.headers.get("content-type", "")
    content_length = request.headers.get("content-length")
    if content_length and "multipart/form-data" not in content_type:
        try:
            if int(content_length) > settings.MAX_JSON_BODY_BYTES:
                return JSONResponse(
                    status_code=413,
                    content={"detail": "Request payload exceeds maximum allowed size."},
                )
        except ValueError:
            return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header."})

    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.exception_handler(Exception)
async def safe_unhandled_exception_handler(request, exc: Exception):
    """Prevent leaking tracebacks, credentials, or internal paths in unhandled 500 responses."""
    from fastapi.responses import JSONResponse
    from app.harness.telemetry import redact_sensitive

    logger.error("Unhandled exception on %s: %s", request.url.path, redact_sensitive(str(exc)), exc_info=True)
    detail = redact_sensitive(str(exc)) if settings.DEBUG else "Internal server error"
    return JSONResponse(status_code=500, content={"detail": detail})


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
