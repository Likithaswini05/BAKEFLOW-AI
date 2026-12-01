"""Simple thread-safe in-memory sliding-window rate limiter for API endpoints."""

from collections import defaultdict, deque
from threading import Lock
from time import monotonic


class SlidingWindowRateLimiter:
    """Limits requests per key within a rolling time window."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def allow(self, key: str, max_requests: int, window_seconds: int) -> bool:
        """Record a hit for key and return True if within rate limit."""
        now = monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                return False
            bucket.append(now)
            return True

    def reset(self) -> None:
        """Clear all recorded rate-limit buckets (useful in automated tests)."""
        with self._lock:
            self._hits.clear()


chat_rate_limiter = SlidingWindowRateLimiter()
