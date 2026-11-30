import time
from collections.abc import Callable

from fastapi import Request

from .errors import rate_limited


class FixedWindowLimiter:
    """
    In-process fixed-window counter keyed by client IP. Each worker keeps its own
    counts, so the effective limit is per worker; swap for Redis when scaling out.
    """

    def __init__(self, limit: int, window_seconds: int) -> None:
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, tuple[float, int]] = {}

    def _bucket(self, key: str) -> tuple[float, int]:
        current = time.monotonic()
        start, count = self._hits.get(key, (current, 0))
        if current - start >= self.window:
            start, count = current, 0
        if len(self._hits) > 50_000:
            self._hits = {k: v for k, v in self._hits.items() if current - v[0] < self.window}
        return start, count

    def blocked(self, key: str) -> bool:
        return self._bucket(key)[1] >= self.limit

    def hit(self, key: str) -> bool:
        """Records a hit and returns True if the caller is now over the limit."""
        start, count = self._bucket(key)
        self._hits[key] = (start, count + 1)
        return count + 1 > self.limit


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def limit_dependency(limiter: FixedWindowLimiter) -> Callable[[Request], None]:
    def dependency(request: Request) -> None:
        if limiter.hit(client_ip(request)):
            raise rate_limited()

    return dependency
