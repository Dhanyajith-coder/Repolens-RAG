"""Small in-process TTL cache for graph and repository metadata."""

import time
from threading import Lock
from typing import Any, Hashable, Optional

from app.config import settings


class TTLCache:
    """Thread-safe cache that expires entries after a fixed number of seconds."""

    def __init__(self, ttl_seconds: int = 300) -> None:
        self.ttl_seconds = ttl_seconds
        self._items: dict[Hashable, tuple[float, Any]] = {}
        self._lock = Lock()

    def get(self, key: Hashable) -> Optional[Any]:
        """Return a cached value, or None when missing or expired."""
        now = time.monotonic()
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return None
            expires_at, value = item
            if expires_at <= now:
                del self._items[key]
                return None
            return value

    def set(self, key: Hashable, value: Any, ttl_seconds: Optional[int] = None) -> None:
        """Store a value until the TTL elapses."""
        ttl = self.ttl_seconds if ttl_seconds is None else ttl_seconds
        with self._lock:
            self._items[key] = (time.monotonic() + ttl, value)

    def clear(self) -> None:
        """Remove every cached entry."""
        with self._lock:
            self._items.clear()


metadata_cache = TTLCache(ttl_seconds=settings.cache_ttl_seconds)
