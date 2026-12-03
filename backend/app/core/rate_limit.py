"""In-memory sliding-window rate limiter.

Used as FastAPI dependencies. Auth endpoints use a stricter bucket than the
general API. Production can swap the store for Redis without changing the
interface.
"""

from __future__ import annotations

import time
import threading
from collections import defaultdict
from typing import Optional

from fastapi import HTTPException, Request, status

from app.core.config import settings


class RateLimiter:
    """Sliding-window rate limiter keyed by an arbitrary string."""

    def __init__(self, max_requests: int, window_seconds: int) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._records: dict[str, list[float]] = defaultdict(list)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.time()
        with self._lock:
            window_start = now - self.window_seconds
            timestamps = [t for t in self._records.get(key, []) if t > window_start]
            if len(timestamps) >= self.max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail={
                        "error": {
                            "code": "rate_limited",
                            "message": "Too many requests. Try again later.",
                        }
                    },
                )
            timestamps.append(now)
            self._records[key] = timestamps

    def reset(self) -> None:
        """Clear all recorded timestamps (useful between tests)."""
        with self._lock:
            self._records.clear()


api_rate_limiter = RateLimiter(
    max_requests=settings.rate_limit_requests,
    window_seconds=settings.rate_limit_window_seconds,
)

auth_rate_limiter = RateLimiter(
    max_requests=settings.auth_rate_limit_requests,
    window_seconds=settings.auth_rate_limit_window_seconds,
)


def _client_key(request: Request, user_id: Optional[int] = None) -> str:
    if user_id is not None:
        return f"api:user:{user_id}"
    host = request.client.host if request.client else "unknown"
    return f"api:ip:{host}"


def api_rate_limit(request: Request, user_id: Optional[int] = None) -> None:
    if not settings.rate_limit_enabled:
        return
    api_rate_limiter.check(_client_key(request, user_id))


def auth_rate_limit(request: Request) -> None:
    host = request.client.host if request.client else "unknown"
    auth_rate_limiter.check(f"auth:{host}")
