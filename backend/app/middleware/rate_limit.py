"""Rate limiting middleware using Redis."""
import time
from fastapi import Request, HTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.services.cache import cache

# Basic fixed-window rate limiting
RATE_LIMIT_REQUESTS = 100  # max requests
RATE_LIMIT_WINDOW = 60     # seconds

class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # Skip rate limit for internal / health endpoints
        if request.url.path.startswith("/health") or request.url.path == "/":
            return await call_next(request)

        # Identify client (IP or auth token)
        client_ip = request.client.host if request.client else "unknown"
        token = request.headers.get("Authorization", "").replace("Bearer ", "")
        client_id = token if token else client_ip

        key = f"rate_limit:{client_id}"
        
        try:
            current_count = cache.incr(key)
            if current_count == 1:
                cache.expire(key, RATE_LIMIT_WINDOW)
            
            if current_count > RATE_LIMIT_REQUESTS:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Too many requests. Please try again later."}
                )
        except Exception:
            # If Redis fails, degrade gracefully (allow request)
            pass

        response = await call_next(request)
        return response
