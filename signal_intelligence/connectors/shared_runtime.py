"""Shared rate limiter, response cache, and sanitizer for safe connectors."""

from __future__ import annotations

import threading
import time
from typing import Any, Optional

from scenario_engine.narrative_generator import sanitize_untrusted_text


class SharedRateLimiter:
    """Thread-safe per-source rate limiter shared across all connectors."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._last_seen: dict[str, float] = {}

    def wait(self, key: str, min_interval: float) -> None:
        interval = max(0.0, float(min_interval))
        if interval <= 0.0:
            return
        with self._lock:
            now = time.monotonic()
            prev = self._last_seen.get(key)
            if prev is not None:
                elapsed = now - prev
                if elapsed < interval:
                    time.sleep(interval - elapsed)
            self._last_seen[key] = time.monotonic()


class SharedResponseCache:
    """Thread-safe in-memory TTL cache shared across connectors."""

    def __init__(self, ttl_seconds: float = 300.0) -> None:
        self.ttl_seconds = float(ttl_seconds)
        self._lock = threading.Lock()
        self._store: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            item = self._store.get(key)
            if item is None:
                return None
            ts, val = item
            if time.monotonic() - ts > self.ttl_seconds:
                del self._store[key]
                return None
            return val

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            self._store[key] = (time.monotonic(), value)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


def sanitize_connector_text(text: str, *, max_length: int = 4000) -> str:
    """Strip unsafe control characters and prompt-injection markers from external text."""
    return sanitize_untrusted_text(str(text or ""), max_length=max_length)


GLOBAL_RATE_LIMITER = SharedRateLimiter()
GLOBAL_RESPONSE_CACHE = SharedResponseCache()
