"""
Distributed locks using Redis for ML Orchestrator AI.

Prevents concurrent execution of mutually exclusive operations:
  - Model promotion
  - Deployment
  - Workflow execution
  - Retraining
  - Dataset processing
  - Rollback

Uses a simple Redis SET NX PX pattern (not Redlock for single-node simplicity).
For production multi-node Redis, upgrade to redlock-py.
"""
import contextlib
import logging
import threading
import time
import uuid

from app.events.redis_streams import redis_streams

logger = logging.getLogger(__name__)

DEFAULT_LOCK_TTL_SECONDS = 300   # 5 minutes
DEFAULT_ACQUIRE_TIMEOUT_SECONDS = 30
DEFAULT_RETRY_INTERVAL_SECONDS = 0.5

_LOCAL_LOCKS_GUARD = threading.Lock()
_LOCAL_LOCKS: dict[str, threading.Lock] = {}


def _get_local_lock(lock_key: str) -> threading.Lock:
    with _LOCAL_LOCKS_GUARD:
        if lock_key not in _LOCAL_LOCKS:
            _LOCAL_LOCKS[lock_key] = threading.Lock()
        return _LOCAL_LOCKS[lock_key]


class DistributedLock:
    """
    Redis-based distributed lock.

    Usage:
        lock = DistributedLock("lock:workflow:{project_id}")
        if lock.acquire(timeout=30):
            try:
                ... do exclusive work ...
            finally:
                lock.release()
    """

    def __init__(
        self,
        lock_key: str,
        ttl_seconds: int = DEFAULT_LOCK_TTL_SECONDS,
    ):
        self.lock_key = lock_key
        self.ttl_ms = ttl_seconds * 1000
        self._owner_token: str | None = None

    @property
    def owner_token(self) -> str | None:
        return self._owner_token

    def acquire(
        self,
        timeout: float = DEFAULT_ACQUIRE_TIMEOUT_SECONDS,
        retry_interval: float = DEFAULT_RETRY_INTERVAL_SECONDS,
    ) -> bool:
        """
        Try to acquire the lock within `timeout` seconds.
        Returns True if acquired, False otherwise.
        """
        r = redis_streams._ensure_client()
        if not r:
            # Redis unavailable — enforce process-local mutex to prevent single-node races.
            local_lock = _get_local_lock(self.lock_key)
            acquired = local_lock.acquire(timeout=max(0.05, min(timeout, 5.0)))
            if acquired:
                self._owner_token = "__local_lock__"
                return True
            logger.warning(f"Local fallback lock acquisition timed out: {self.lock_key}")
            return False

        token = str(uuid.uuid4())
        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            acquired = r.set(self.lock_key, token, px=self.ttl_ms, nx=True)
            if acquired:
                self._owner_token = token
                logger.debug(f"Lock acquired: {self.lock_key} (owner={token[:8]})")
                return True
            time.sleep(retry_interval)

        logger.warning(f"Lock acquisition timed out: {self.lock_key}")
        return False

    def release(self) -> bool:
        """
        Release the lock. Only the owner can release it.
        Uses a Lua script to ensure atomicity.
        """
        if not self._owner_token:
            return False

        if self._owner_token == "__local_lock__":
            self._owner_token = None
            try:
                _get_local_lock(self.lock_key).release()
            except RuntimeError:
                pass
            return True

        if self._owner_token == "__no_redis__":
            self._owner_token = None
            return True

        r = redis_streams._ensure_client()
        if not r:
            self._owner_token = None
            return False

        # Atomic check-and-delete with Lua
        lua_script = """
        if redis.call("get", KEYS[1]) == ARGV[1] then
            return redis.call("del", KEYS[1])
        else
            return 0
        end
        """
        try:
            result = r.eval(lua_script, 1, self.lock_key, self._owner_token)
            self._owner_token = None
            if result:
                logger.debug(f"Lock released: {self.lock_key}")
                return True
            else:
                logger.warning(f"Lock release failed (not owner or expired): {self.lock_key}")
                return False
        except Exception as e:
            logger.error(f"Lock release error: {e}")
            return False

    def extend(self, ttl_seconds: int = DEFAULT_LOCK_TTL_SECONDS) -> bool:
        """Extend the lock TTL (heartbeat for long-running operations)."""
        if not self._owner_token or self._owner_token == "__no_redis__":
            return False
        r = redis_streams._ensure_client()
        if not r:
            return False
        try:
            current = r.get(self.lock_key)
            if current == self._owner_token:
                r.pexpire(self.lock_key, ttl_seconds * 1000)
                return True
            return False
        except Exception as e:
            logger.error(f"Lock extend error: {e}")
            return False


@contextlib.contextmanager
def acquire_lock(
    lock_key: str,
    ttl_seconds: int = DEFAULT_LOCK_TTL_SECONDS,
    timeout: float = DEFAULT_ACQUIRE_TIMEOUT_SECONDS,
):
    """
    Context manager for distributed locking.

    Usage:
        with acquire_lock("lock:workflow:{project_id}"):
            ... exclusive work ...
    """
    lock = DistributedLock(lock_key, ttl_seconds=ttl_seconds)
    acquired = lock.acquire(timeout=timeout)
    if not acquired:
        raise RuntimeError(
            f"Could not acquire lock '{lock_key}' within {timeout}s. "
            "Another operation may be in progress."
        )
    try:
        yield lock
    finally:
        lock.release()


# ── Predefined lock key patterns ─────────────────────────────────────────────

def workflow_lock_key(project_id: str) -> str:
    return f"lock:workflow:{project_id}"

def model_promotion_lock_key(model_id: str) -> str:
    return f"lock:model:{model_id}:promotion"

def deployment_lock_key(project_id: str) -> str:
    return f"lock:deployment:{project_id}"

def dataset_processing_lock_key(dataset_id: str) -> str:
    return f"lock:dataset:{dataset_id}:processing"

def rollback_lock_key(project_id: str) -> str:
    return f"lock:rollback:{project_id}"
