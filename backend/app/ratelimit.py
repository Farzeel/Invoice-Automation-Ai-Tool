"""A very small in-memory rate limit for the upload endpoint.

It protects the OpenAI budget. It works per process, so it is enough for one
backend container. For several containers you would use Redis or the proxy.
"""

from collections import defaultdict, deque
import os
import time

from fastapi import HTTPException, Request

WINDOW_SECONDS = 60.0


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str, limit: int, now: float | None = None) -> bool:
        current = time.monotonic() if now is None else now
        hits = self._hits[key]
        while hits and current - hits[0] >= WINDOW_SECONDS:
            hits.popleft()
        if len(hits) >= limit:
            return False
        hits.append(current)
        return True

    def reset(self) -> None:
        self._hits.clear()


upload_limiter = RateLimiter()


def _client_key(request: Request) -> str:
    # Only trust X-Forwarded-For when our own reverse proxy sets it.
    if os.getenv("TRUST_PROXY_HEADERS") == "1":
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def limit_uploads(request: Request) -> None:
    limit = int(os.getenv("UPLOADS_PER_MINUTE", "20"))
    if limit <= 0:
        return  # 0 switches the limit off
    if not upload_limiter.allow(_client_key(request), limit):
        raise HTTPException(429, "Too many uploads. Please wait a minute.")
