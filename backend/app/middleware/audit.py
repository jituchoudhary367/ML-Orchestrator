"""Audit logging middleware."""
import logging
import time

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger("audit")

class AuditMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start_time = time.time()
        
        # We can't easily read request body here without consuming it,
        # so we log path, method, IP, and user-agent.
        
        response = await call_next(request)
        
        process_time = time.time() - start_time
        
        # Log audit entry
        logger.info(
            f"AUDIT: method={request.method} path={request.url.path} "
            f"status={response.status_code} "
            f"ip={request.client.host if request.client else 'unknown'} "
            f"duration={process_time:.3f}s"
        )
        
        # Security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        
        return response
