"""Redis caching service."""
import json
import logging
from collections.abc import Callable
from functools import wraps

import redis

from config import settings

logger = logging.getLogger(__name__)

class CacheService:
    def __init__(self):
        try:
            self.redis = redis.from_url(settings.REDIS_URL, decode_responses=True)
            self.redis.ping()
        except Exception as e:
            logger.warning(f"Failed to connect to Redis for caching: {e}")
            self.redis = None

    def get(self, key: str) -> dict | None:
        if not self.redis:
            return None
        try:
            val = self.redis.get(key)
            if val:
                return json.loads(val)
        except Exception:
            pass
        return None

    def set(self, key: str, value: dict | list, expire: int = 300):
        if not self.redis:
            return
        try:
            self.redis.setex(key, expire, json.dumps(value))
        except Exception:
            pass

    def delete(self, key: str):
        if not self.redis:
            return
        try:
            self.redis.delete(key)
        except Exception:
            pass

    def incr(self, key: str) -> int:
        if not self.redis:
            raise RuntimeError("Redis not available")
        return self.redis.incr(key)

    def expire(self, key: str, time: int):
        if self.redis:
            self.redis.expire(key, time)


cache = CacheService()

def cached(prefix: str, expire: int = 300):
    """Decorator for caching API responses based on query params."""
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Generate cache key from kwargs
            key_parts = [f"{k}={v}" for k, v in kwargs.items() if isinstance(v, (str, int, bool))]
            cache_key = f"{prefix}:" + "&".join(sorted(key_parts))
            
            cached_val = cache.get(cache_key)
            if cached_val:
                return cached_val
                
            result = await func(*args, **kwargs)
            
            # Serialize if pydantic/sqlalchemy model (handled simply by fastAPI usually, 
            # but we need dict for json dumps)
            try:
                # We assume the result is a dict or serializable
                if hasattr(result, "dict"):
                    to_cache = result.dict()
                else:
                    to_cache = result
                cache.set(cache_key, to_cache, expire)
            except Exception:
                pass
                
            return result
        return wrapper
    return decorator
