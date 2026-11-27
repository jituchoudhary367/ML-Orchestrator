"""Rate limiting middleware using Redis with bounded in-memory fallback."""
import hashlib
import threading
import time
from collections import deque

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.services.cache import cache

RATE_LIMIT_REQUESTS = 120       # General API limit per window
AUTH_RATE_LIMIT_REQUESTS = 20   # Stricter auth endpoint brute-force protection
RATE_LIMIT_WINDOW = 60          # seconds

_MEM_LOCK = threading.Lock()
_MEM_BUCKETS: dict[str, deque[float]] = {}
_MAX_MEM_CLIENTS = 2000


def _in_memory_check(key: str, limit: int, window_seconds: int) -> bool:
    """Return True if request is allowed, False if rate limit exceeded."""
    now = time.monotonic()
    cutoff = now - window_seconds
    with _MEM_LOCK:
        if len(_MEM_BUCKETS) > _MAX_MEM_CLIENTS:
            # Evict oldest arbitrary buckets to bound memory
            for k in list(_MEM_BUCKETS.keys())[: _MAX_MEM_CLIENTS // 4]:
                _MEM_BUCKETS.pop(k, None)
        dq = _MEM_BUCKETS.setdefault(key, deque())
        while dq and dq[0] < cutoff:
            dq.popleft()
        if len(dq) >= limit:
            return False
        dq.append(now)
        return True


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path in ("/", "/health") or path.startswith("/api/v1/observability/health") or path.startswith("/api/v1/observability/liveness"):
            return await call_next(request)

        is_auth_route = path.startswith("/api/v1/auth/login") or path.startswith("/api/v1/auth/register")
        limit = AUTH_RATE_LIMIT_REQUESTS if is_auth_route else RATE_LIMIT_REQUESTS

        client_ip = request.client.host if request.client else "unknown"
        raw_auth = request.headers.get("Authorization", "")
        if raw_auth:
            token_hash = hashlib.sha256(raw_auth.encode("utf-8")).hexdigest()[:16]
            client_id = f"tok:{token_hash}"
        else:
            client_id = f"ip:{client_ip}"

        scope = "auth" if is_auth_route else "api"
        key = f"rate_limit:{scope}:{client_id}"

        allowed = True
        try:
            current_count = cache.incr(key)
            if current_count is None:
                # Cache/Redis unavailable -> enforce in-memory fallback
                allowed = _in_memory_check(key, limit, RATE_LIMIT_WINDOW)
            else:
                if current_count == 1:
                    cache.expire(key, RATE_LIMIT_WINDOW)
                if current_count > limit:
                    allowed = False
        except Exception:
            allowed = _in_memory_check(key, limit, RATE_LIMIT_WINDOW)

        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Please try again later."},
                headers={"Retry-After": str(RATE_LIMIT_WINDOW)},
            )

        return await call_next(request)
