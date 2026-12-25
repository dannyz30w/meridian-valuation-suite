"""Thread-safe rate limiter keeping SEC EDGAR traffic strictly under 10 req/s."""

from __future__ import annotations

import threading
import time


class RateLimiter:
    """Enforces a strict minimum spacing between outbound requests."""

    def __init__(self, max_requests_per_second: float = 8.0) -> None:
        if max_requests_per_second <= 0 or max_requests_per_second >= 10.0:
            raise ValueError("max_requests_per_second must be in (0, 10).")
        self._min_interval = 1.0 / max_requests_per_second
        self._lock = threading.Lock()
        self._next_allowed = 0.0

    def acquire(self) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                wait = self._next_allowed - now
                if wait <= 0:
                    self._next_allowed = now + self._min_interval
                    return
            time.sleep(min(wait, 0.25))
