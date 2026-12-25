import logging
import time

import redis
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.config import get_settings

logger = logging.getLogger("privacytrace.ratelimit")


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Redis-backed fixed-window rate limiter with safe fail-open if Redis is temporarily unreachable."""

    def __init__(self, app) -> None:
        super().__init__(app)
        self.settings = get_settings()
        try:
            self._redis = redis.from_url(self.settings.redis_url, decode_responses=True, socket_timeout=0.5)
        except Exception:
            self._redis = None

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path
        if path in ("/health", "/docs", "/openapi.json", "/redoc"):
            return await call_next(request)

        if self._redis is None:
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        is_ingestion = "/ingestion/" in path
        limit = (
            self.settings.ingestion_rate_limit_per_minute
            if is_ingestion
            else self.settings.rate_limit_per_minute
        )
        bucket = int(time.time() // 60)
        key = f"rl:{'ing' if is_ingestion else 'api'}:{client_ip}:{bucket}"

        try:
            count = self._redis.incr(key)
            if count == 1:
                self._redis.expire(key, 65)
            if count > limit:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded. Please retry shortly."},
                    headers={"Retry-After": "60"},
                )
        except Exception as exc:
            logger.debug("Rate limiter bypassed due to Redis error: %s", type(exc).__name__)

        return await call_next(request)
