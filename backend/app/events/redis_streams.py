"""
Redis Streams abstraction for ML Orchestrator AI event backbone.

Provides:
  - XADD for publishing events
  - XREADGROUP / XACK for reliable consumer groups
  - XRANGE for replay (after reconnect / cursor)
  - Consumer group management
  - Dead-letter handling

Stream key conventions:
  - events:global         — all events (low-volume/summary)
  - events:{project_id}  — project-scoped events (most traffic)
  - events:system        — system health events

Max stream length: 50,000 entries per stream (MAXLEN ~).
"""
import json
import logging
import time
from typing import Dict, Generator, List, Optional, Tuple

import redis

from config import settings

logger = logging.getLogger(__name__)

# ── Stream key helpers ───────────────────────────────────────────────────────

GLOBAL_STREAM = "events:global"
SYSTEM_STREAM = "events:system"
NOTIFICATION_STREAM = "events:notifications"
MAX_STREAM_LEN = 50_000


def project_stream_key(project_id: str) -> str:
    return f"events:{project_id}"


def notification_stream_key(user_id: str) -> str:
    return f"events:user:{user_id}"


# ── Redis client ─────────────────────────────────────────────────────────────

class RedisStreamsClient:
    """
    Redis Streams client with graceful degradation.
    Falls back to no-op when Redis is unavailable.
    """

    def __init__(self):
        self._client: Optional[redis.Redis] = None
        self._connect()

    def _connect(self):
        try:
            self._client = redis.from_url(
                settings.REDIS_URL,
                decode_responses=True,
                socket_connect_timeout=3,
                socket_timeout=3,
                retry_on_timeout=True,
            )
            self._client.ping()
            logger.info("RedisStreamsClient connected.")
        except Exception as e:
            logger.warning(f"Redis Streams unavailable: {e}. Events will not be broadcast in real-time.")
            self._client = None

    @property
    def available(self) -> bool:
        return self._client is not None

    def _ensure_client(self) -> Optional[redis.Redis]:
        if not self._client:
            self._connect()
        return self._client

    # ── Publishing ───────────────────────────────────────────────────────────

    def xadd(self, stream_key: str, fields: Dict[str, str]) -> Optional[str]:
        """
        Publish an event to a Redis Stream.
        Returns the stream entry ID (e.g. "1234567890123-0") or None on failure.
        """
        r = self._ensure_client()
        if not r:
            return None
        try:
            entry_id = r.xadd(stream_key, fields, maxlen=MAX_STREAM_LEN, approximate=True)
            return entry_id
        except Exception as e:
            logger.error(f"XADD to {stream_key} failed: {e}")
            return None

    def publish_event(self, event_dict: Dict[str, str], project_id: Optional[str] = None) -> bool:
        """
        Publish an event to:
          - events:global (always)
          - events:{project_id} (when project_id is set)
          - events:user:{user_id} notifications stream (for notification events)
        """
        r = self._ensure_client()
        if not r:
            return False

        try:
            pipe = r.pipeline(transaction=False)
            pipe.xadd(GLOBAL_STREAM, event_dict, maxlen=MAX_STREAM_LEN, approximate=True)
            if project_id:
                pipe.xadd(project_stream_key(project_id), event_dict, maxlen=MAX_STREAM_LEN, approximate=True)
            # Notification events go to per-user stream
            event_type = event_dict.get("event_type", "")
            if event_type.startswith("notification.") and event_dict.get("user_id"):
                pipe.xadd(
                    notification_stream_key(event_dict["user_id"]),
                    event_dict,
                    maxlen=1000,
                    approximate=True,
                )
            pipe.execute()
            return True
        except Exception as e:
            logger.error(f"publish_event failed: {e}")
            return False

    # ── Reading ──────────────────────────────────────────────────────────────

    def xread(
        self,
        stream_key: str,
        last_id: str = "0",
        count: int = 100,
        block_ms: Optional[int] = None,
    ) -> List[Tuple[str, Dict[str, str]]]:
        """
        Read events from a stream starting after `last_id`.
        Returns list of (entry_id, fields) tuples.
        """
        r = self._ensure_client()
        if not r:
            return []
        try:
            kwargs: Dict = {"count": count}
            if block_ms is not None:
                kwargs["block"] = block_ms
            result = r.xread({stream_key: last_id}, **kwargs)
            if not result:
                return []
            entries = []
            for _stream, messages in result:
                for msg_id, fields in messages:
                    entries.append((msg_id, fields))
            return entries
        except Exception as e:
            logger.error(f"XREAD from {stream_key} failed: {e}")
            return []

    def xrange(
        self,
        stream_key: str,
        start: str = "-",
        end: str = "+",
        count: int = 1000,
    ) -> List[Tuple[str, Dict[str, str]]]:
        """
        Read a range of events from a stream (for replay).
        Use `start="(last_id"` for exclusive start.
        """
        r = self._ensure_client()
        if not r:
            return []
        try:
            result = r.xrange(stream_key, min=start, max=end, count=count)
            return [(msg_id, fields) for msg_id, fields in result]
        except Exception as e:
            logger.error(f"XRANGE on {stream_key} failed: {e}")
            return []

    def xlen(self, stream_key: str) -> int:
        r = self._ensure_client()
        if not r:
            return 0
        try:
            return r.xlen(stream_key)
        except Exception:
            return 0

    # ── Consumer Groups ──────────────────────────────────────────────────────

    def ensure_consumer_group(self, stream_key: str, group_name: str) -> bool:
        """Create consumer group if it doesn't exist."""
        r = self._ensure_client()
        if not r:
            return False
        try:
            r.xgroup_create(stream_key, group_name, id="0", mkstream=True)
            return True
        except redis.ResponseError as e:
            if "BUSYGROUP" in str(e):
                return True  # Already exists
            logger.error(f"Consumer group creation failed: {e}")
            return False

    def xreadgroup(
        self,
        group_name: str,
        consumer_name: str,
        stream_key: str,
        count: int = 10,
        block_ms: int = 1000,
    ) -> List[Tuple[str, Dict[str, str]]]:
        """Read undelivered messages from a consumer group."""
        r = self._ensure_client()
        if not r:
            return []
        try:
            result = r.xreadgroup(
                groupname=group_name,
                consumername=consumer_name,
                streams={stream_key: ">"},
                count=count,
                block=block_ms,
            )
            if not result:
                return []
            entries = []
            for _stream, messages in result:
                for msg_id, fields in messages:
                    entries.append((msg_id, fields))
            return entries
        except Exception as e:
            logger.error(f"XREADGROUP failed: {e}")
            return []

    def xack(self, stream_key: str, group_name: str, *message_ids: str) -> int:
        """Acknowledge messages in a consumer group."""
        r = self._ensure_client()
        if not r:
            return 0
        try:
            return r.xack(stream_key, group_name, *message_ids)
        except Exception as e:
            logger.error(f"XACK failed: {e}")
            return 0

    # ── Pub/Sub for low-latency notification broadcast ───────────────────────

    def publish_pubsub(self, channel: str, message: str) -> int:
        """
        Publish to Redis Pub/Sub for real-time broadcast.
        Less durable than Streams but lower latency for live UI updates.
        Used alongside streams (streams = durable, pubsub = low-latency).
        """
        r = self._ensure_client()
        if not r:
            return 0
        try:
            return r.publish(channel, message)
        except Exception as e:
            logger.error(f"Redis publish failed: {e}")
            return 0

    def get_stream_info(self, stream_key: str) -> Dict:
        """Get stream metadata."""
        r = self._ensure_client()
        if not r:
            return {}
        try:
            info = r.xinfo_stream(stream_key)
            return {
                "length": info.get("length", 0),
                "first_entry_id": info.get("first-entry", [None])[0] if info.get("first-entry") else None,
                "last_entry_id": info.get("last-entry", [None])[0] if info.get("last-entry") else None,
            }
        except Exception:
            return {}


# ── Singleton ────────────────────────────────────────────────────────────────

redis_streams = RedisStreamsClient()
