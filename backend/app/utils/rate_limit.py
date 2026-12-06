from collections import defaultdict, deque
import threading
import time
from fastapi import HTTPException, status


class SlidingWindowRateLimiter:
    """In-memory per-user sliding-window rate limiter for upload authorization."""

    def __init__(self, max_requests: int = 25, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check_and_record(self, user_key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            q = self._hits[user_key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= self.max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many upload requests. Please wait a moment before uploading more files.",
                )
            q.append(now)


upload_auth_limiter = SlidingWindowRateLimiter(max_requests=25, window_seconds=60)
