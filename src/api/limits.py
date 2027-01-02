"""Stop strangers from spending the free-tier quota.

Two limits, because they stop different things: the per-IP one stops a single
person hogging the demo, the daily one stops a crowd (or one person with many IPs).

# ponytail: in-memory counters, reset on restart and per process. Move to Redis
# if this ever runs more than one worker.
"""

import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException

from src.config import settings

_lock = Lock()
_by_ip: dict[str, deque] = defaultdict(deque)
_today: dict[str, int] = {}
_day = ""


def spend(kind: str, ip: str, daily_limit: int) -> None:
    """Record one use, or raise 429. Call it after validating the request."""
    global _day
    now = time.time()
    with _lock:
        today = time.strftime("%Y-%m-%d", time.gmtime(now))
        if today != _day:
            _day = today
            _today.clear()
            _by_ip.clear()

        recent = _by_ip[ip]
        while recent and recent[0] < now - 3600:
            recent.popleft()
        if len(recent) >= settings.hourly_limit_per_ip:
            raise HTTPException(429, "You have reached the hourly limit. Please try again later.")
        if _today.get(kind, 0) >= daily_limit:
            raise HTTPException(
                429, "The daily limit for this demo has been reached. The sample cases still work."
            )
        recent.append(now)
        _today[kind] = _today.get(kind, 0) + 1


def reset() -> None:
    """For tests."""
    _by_ip.clear()
    _today.clear()
