"""Celery app initialization and tasks."""
import logging
import os

from celery import Celery

# Load configuration via Celery from config module or env
redis_url = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")

celery_app = Celery(
    "ml_orchestrator",
    broker=redis_url,
    backend=redis_url,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="timezone.utc",
    enable_utc=True,
    task_track_started=True,
)

logger = logging.getLogger(__name__)

@celery_app.task(bind=True)
def run_pipeline_task(self, project_id: str, retrain_from_stage: str | None = None):
    """Background task to run the ML pipeline."""
    logger.info(f"Starting async pipeline execution for project: {project_id}")
    
    # We import executor here to avoid circular imports and heavy load in workers on init
    from app.database.session import SessionLocal
    from app.orchestrator.executor import execute_pipeline
    
    db = SessionLocal()
    try:
        # Run synchronous wrapper or run async function via asyncio
        import asyncio
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
        result = loop.run_until_complete(
            execute_pipeline(db, project_id, retrain_from_stage=retrain_from_stage)
        )
        return result.dict()
    except Exception as e:
        logger.exception(f"Pipeline task failed for {project_id}: {e}")
        raise
    finally:
        db.close()
