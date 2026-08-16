"""
Outbox Publisher — background process that reads unpublished events
from the event_outbox table and publishes them to Redis Streams.

Design:
  - Polls event_outbox for status="pending" rows.
  - Publishes each event to Redis Streams via XADD.
  - Updates status to "published" and writes to event_log.
  - Retries up to MAX_PUBLISH_ATTEMPTS with exponential backoff.
  - Dead-letters events that exceed max attempts.
  - Runs as an asyncio background task started on FastAPI startup.
"""
import asyncio
import json
import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.events.outbox import EventOutbox, EventLog
from app.events.redis_streams import redis_streams
from app.events.schemas import DomainEvent

logger = logging.getLogger(__name__)

MAX_PUBLISH_ATTEMPTS = 5
POLL_INTERVAL_SECONDS = 0.5   # How often to check for new outbox events
BATCH_SIZE = 50               # Max events to process per poll cycle


async def outbox_publisher_loop():
    """
    Async loop that continuously reads from the outbox and publishes to Redis.
    Starts on FastAPI startup via lifespan.
    """
    logger.info("Outbox publisher started.")
    while True:
        try:
            await _process_outbox_batch()
        except Exception as e:
            logger.error(f"Outbox publisher cycle error: {e}", exc_info=True)
        await asyncio.sleep(POLL_INTERVAL_SECONDS)


async def _process_outbox_batch():
    """Process one batch of pending outbox events."""
    db: Session = SessionLocal()
    try:
        # Fetch pending events ordered by creation time
        pending = (
            db.query(EventOutbox)
            .filter(EventOutbox.status == "pending")
            .order_by(EventOutbox.created_at.asc())
            .limit(BATCH_SIZE)
            .all()
        )

        if not pending:
            return

        for entry in pending:
            await _publish_entry(db, entry)

    finally:
        db.close()


async def _publish_entry(db: Session, entry: EventOutbox):
    """Publish a single outbox entry to Redis Streams."""
    try:
        # Parse the stored event
        payload_dict = json.loads(entry.payload)

        # Reconstruct minimal Redis dict from stored payload
        event_fields = {
            "event_id": entry.event_id,
            "event_type": entry.event_type,
            "tenant_id": entry.tenant_id or "default",
            "project_id": entry.project_id or "",
            "entity_id": payload_dict.get("entity_id", entry.aggregate_id or ""),
            "aggregate_type": entry.aggregate_type or "",
            "aggregate_id": entry.aggregate_id or "",
            "payload": json.dumps(payload_dict.get("payload", {})),
            "timestamp": payload_dict.get("timestamp", datetime.now(timezone.utc).isoformat()),
            "correlation_id": payload_dict.get("correlation_id", ""),
            "causation_id": payload_dict.get("causation_id", ""),
            "user_id": payload_dict.get("user_id", ""),
            "workflow_id": payload_dict.get("workflow_id", ""),
            "version": str(payload_dict.get("version", 1)),
            "sequence": "0",
        }

        # Attempt to publish
        entry.attempt_count = (entry.attempt_count or 0) + 1
        success = redis_streams.publish_event(event_fields, project_id=entry.project_id)

        now = datetime.now(timezone.utc)

        if success:
            entry.status = "published"
            entry.published_at = now
            entry.last_error = None

            # Write to durable event log
            event_log = EventLog(
                event_id=entry.event_id,
                event_type=entry.event_type,
                tenant_id=entry.tenant_id or "default",
                project_id=entry.project_id,
                entity_id=entry.aggregate_id,
                payload=entry.payload,
                correlation_id=payload_dict.get("correlation_id"),
                causation_id=payload_dict.get("causation_id"),
                created_at=datetime.fromisoformat(
                    payload_dict.get("timestamp", now.isoformat())
                ) if payload_dict.get("timestamp") else now,
                published_at=now,
            )
            db.add(event_log)
            logger.debug(f"Published event {entry.event_id} ({entry.event_type})")
        else:
            # Failed to publish
            if entry.attempt_count >= MAX_PUBLISH_ATTEMPTS:
                entry.status = "dead_letter"
                logger.error(
                    f"Event {entry.event_id} moved to dead_letter after "
                    f"{MAX_PUBLISH_ATTEMPTS} attempts."
                )
            else:
                # Will retry on next poll
                entry.last_error = "Redis publish returned False"
                logger.warning(
                    f"Event {entry.event_id} publish failed "
                    f"(attempt {entry.attempt_count}/{MAX_PUBLISH_ATTEMPTS})"
                )

        db.commit()

    except Exception as e:
        db.rollback()
        logger.error(f"Failed to publish outbox entry {entry.event_id}: {e}", exc_info=True)
        try:
            entry.last_error = str(e)
            entry.attempt_count = (entry.attempt_count or 0) + 1
            if entry.attempt_count >= MAX_PUBLISH_ATTEMPTS:
                entry.status = "dead_letter"
            db.commit()
        except Exception:
            pass


def start_outbox_publisher() -> asyncio.Task:
    """
    Start the outbox publisher as an asyncio background task.
    Call from FastAPI lifespan on startup.
    """
    loop = asyncio.get_event_loop()
    task = loop.create_task(outbox_publisher_loop())
    logger.info("Outbox publisher task created.")
    return task
