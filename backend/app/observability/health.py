import logging

import redis
from config import settings
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database.session import get_db

logger = logging.getLogger(__name__)

router = APIRouter()

@router.get("/health")
def health_check():
    """Basic health check for the API."""
    return {"status": "ok"}

@router.get("/liveness")
def liveness_check():
    """Liveness check (is the process running?)."""
    return {"status": "alive"}

@router.get("/readiness")
def readiness_check(db: Session = Depends(get_db)):
    """Readiness check (are dependencies available?)."""
    dependencies = {
        "database": "down",
        "redis": "down"
    }
    
    ready = True

    # Check Database
    try:
        db.execute(text("SELECT 1"))
        dependencies["database"] = "up"
    except Exception as e:
        logger.error(f"Database readiness check failed: {e}")
        ready = False

    # Check Redis
    try:
        r = redis.from_url(settings.REDIS_URL, socket_timeout=1.0)
        r.ping()
        dependencies["redis"] = "up"
    except Exception as e:
        logger.error(f"Redis readiness check failed: {e}")
        ready = False

    if not ready:
        raise HTTPException(
            status_code=503,
            detail={"status": "not ready", "dependencies": dependencies}
        )

    return {"status": "ready", "dependencies": dependencies}
