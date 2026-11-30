import time
from typing import Any


class TtlCache:
    """
    Small per-worker TTL cache for hot catalogue reads. Writes clear the local copy at
    once; other workers converge within the TTL. Checkout always re-reads stock from Postgres.
    """

    def __init__(self, ttl_seconds: float = 30, max_entries: int = 500) -> None:
        self.ttl = ttl_seconds
        self.max = max_entries
        self._data: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Any | None:
        hit = self._data.get(key)
        if hit is None:
            return None
        expires, value = hit
        if expires < time.monotonic():
            self._data.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any) -> Any:
        if len(self._data) >= self.max:
            self._data.pop(next(iter(self._data)))
        self._data[key] = (time.monotonic() + self.ttl, value)
        return value

    def clear(self) -> None:
        self._data.clear()


catalog_cache = TtlCache()
