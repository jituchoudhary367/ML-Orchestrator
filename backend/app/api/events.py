"""
Real-Time Event Gateway API.

Provides Server-Sent Events (SSE) endpoints that stream DomainEvents 
directly from Redis Streams to the frontend.

Supports:
  - Global stream (/api/v1/events/stream)
  - Project-scoped stream (/api/v1/events/stream/{project_id})
  - Replay/resume via `last_event_id` query param or `Last-Event-ID` header.
"""
import asyncio
import json
import logging
from typing import AsyncGenerator, Optional

from fastapi import APIRouter, Depends, Header, Request, Query
from fastapi.responses import StreamingResponse

from app.api.rbac import get_current_user
from app.database.models.user import User
from app.events.redis_streams import (
    redis_streams,
    GLOBAL_STREAM,
    project_stream_key,
    notification_stream_key,
)
from config import settings

logger = logging.getLogger(__name__)
router = APIRouter()

# How long to block in Redis XREAD before returning to yield a heartbeat
XREAD_BLOCK_MS = 5000
# Interval for sending SSE comment heartbeats to keep connection alive
HEARTBEAT_INTERVAL_SEC = settings.REALTIME_HEARTBEAT_INTERVAL


async def _event_generator(
    request: Request,
    stream_keys: list[str],
    last_event_id: str,
) -> AsyncGenerator[str, None]:
    """
    Core generator for SSE. Reads from multiple Redis streams.
    Yields formatted SSE strings.
    """
    # Track the last ID for each stream separately
    cursors = {key: last_event_id for key in stream_keys}
    
    # If the client requests replay from '0' but the stream was trimmed, 
    # Redis handles it gracefully by returning from the oldest available.

    last_heartbeat = asyncio.get_event_loop().time()

    try:
        while True:
            if await request.is_disconnected():
                logger.debug(f"SSE client disconnected: {stream_keys}")
                break

            # Read from Redis (blocks for up to XREAD_BLOCK_MS)
            if redis_streams.available:
                # XREAD format: {stream_key: last_id, ...}
                result = redis_streams._ensure_client().xread(
                    cursors, count=100, block=XREAD_BLOCK_MS
                )
                
                if result:
                    for stream_key, messages in result:
                        for msg_id, fields in messages:
                            # Update cursor
                            cursors[stream_key] = msg_id
                            
                            # Construct SSE message
                            event_type = fields.get("event_type", "message")
                            data_json = json.dumps(fields)
                            
                            yield f"id: {msg_id}\n"
                            yield f"event: {event_type}\n"
                            yield f"data: {data_json}\n\n"
                            
                            # Reset heartbeat timer since we sent data
                            last_heartbeat = asyncio.get_event_loop().time()
            else:
                # Fallback if Redis is unavailable: sleep and yield heartbeats
                await asyncio.sleep(XREAD_BLOCK_MS / 1000)

            # Send heartbeat if needed
            now = asyncio.get_event_loop().time()
            if now - last_heartbeat > HEARTBEAT_INTERVAL_SEC:
                yield ": heartbeat\n\n"
                last_heartbeat = now
                
    except asyncio.CancelledError:
        logger.debug(f"SSE stream cancelled: {stream_keys}")
    except Exception as e:
        logger.error(f"SSE stream error: {e}", exc_info=True)
        # Yield a custom error event so the frontend can handle reconnects
        yield f"event: system.error\ndata: {json.dumps({'error': str(e)})}\n\n"


@router.get("/stream")
async def stream_global_events(
    request: Request,
    last_event_id: Optional[str] = Header(None, alias="Last-Event-ID"),
    cursor: str = Query("$", description="Start cursor. Use 0 for replay, $ for new only."),
    current_user: User = Depends(get_current_user),
):
    """
    Stream all global system events and the current user's notifications.
    """
    start_cursor = last_event_id or cursor
    stream_keys = [GLOBAL_STREAM, notification_stream_key(current_user.id)]
    
    return StreamingResponse(
        _event_generator(request, stream_keys, start_cursor),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/stream/{project_id}")
async def stream_project_events(
    project_id: str,
    request: Request,
    last_event_id: Optional[str] = Header(None, alias="Last-Event-ID"),
    cursor: str = Query("0", description="Start cursor. Default 0 to get full history."),
    current_user: User = Depends(get_current_user),
):
    """
    Stream events specific to a project.
    By default, starts at '0' to fetch the full workflow history, allowing
    the frontend to rebuild the current state without a separate REST fetch.
    """
    # TODO: Validate user has access to the project
    
    start_cursor = last_event_id or cursor
    stream_keys = [project_stream_key(project_id)]
    
    return StreamingResponse(
        _event_generator(request, stream_keys, start_cursor),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
