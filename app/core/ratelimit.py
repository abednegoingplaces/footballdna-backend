"""Small in-memory rate limiter (sliding window).

Good enough for a single Render instance. Counts reset when the service
restarts. If the API ever runs on several instances, move this to Redis.
"""
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

_hits: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()


def client_ip(request: Request) -> str:
    # Render sits behind a proxy; the real client is the first X-Forwarded-For entry.
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def hit(key: str, limit: int, window_seconds: int) -> None:
    """Record one attempt for ``key``; raise 429 once ``limit`` is exceeded."""
    now = time.monotonic()
    with _lock:
        q = _hits[key]
        while q and now - q[0] > window_seconds:
            q.popleft()
        if len(q) >= limit:
            retry = int(window_seconds - (now - q[0])) + 1
            raise HTTPException(
                status_code=429,
                detail="Too many attempts. Please wait a few minutes and try again.",
                headers={"Retry-After": str(retry)},
            )
        q.append(now)


def reset_all() -> None:
    """Used by tests."""
    with _lock:
        _hits.clear()
