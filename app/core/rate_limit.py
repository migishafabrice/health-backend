import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import HTTPException, Request, status

from app.core.config import settings

_BUCKETS: Dict[str, Deque[float]] = defaultdict(deque)


def reset_rate_limits() -> None:
    """Clear all in-memory rate-limit counters (primarily for automated tests)."""
    _BUCKETS.clear()


class RateLimiter:
    """Lightweight sliding-window rate limiter FastAPI dependency."""

    def __init__(self, max_requests: int, window_seconds: int, scope: str = "default"):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.scope = scope

    async def __call__(self, request: Request) -> None:
        if not settings.RATE_LIMIT_ENABLED:
            return

        client_host = request.client.host if request.client else "unknown"
        if settings.CLIENT_IP_HEADER:
            client_host = request.headers.get(settings.CLIENT_IP_HEADER) or client_host
        key = f"{self.scope}:{client_host}"
        now = time.monotonic()
        cutoff = now - self.window_seconds

        bucket = _BUCKETS[key]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()

        if len(bucket) >= self.max_requests:
            retry_after = max(1, int(self.window_seconds - (now - bucket[0])))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please try again later.",
                headers={"Retry-After": str(retry_after)},
            )

        bucket.append(now)
