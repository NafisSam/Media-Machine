"""
Access control + rate limiting for the bot. Fails SAFE: if ALLOWED_USER_IDS
is not set, nobody is authorized (not "everybody"). You must explicitly
allowlist yourself/your admins.

This matters because the bot calls a paid LLM API and writes content under
the brand's name -- an unauthenticated bot is an open cost+abuse surface.
"""

import os
import time
import logging

logger = logging.getLogger(__name__)


def _load_allowed_ids() -> set:
    raw = os.environ.get("ALLOWED_USER_IDS", "").strip()
    if not raw:
        logger.warning(
            "ALLOWED_USER_IDS is not set -- the bot will reject every user. "
            "Set it to a comma-separated list of Telegram numeric user IDs "
            "(get yours from @userinfobot) to use the bot."
        )
        return set()
    ids = set()
    for part in raw.split(","):
        part = part.strip()
        if part:
            try:
                ids.add(int(part))
            except ValueError:
                logger.warning(f"Ignoring invalid entry in ALLOWED_USER_IDS: {part!r}")
    return ids


ALLOWED_USER_IDS = _load_allowed_ids()


def is_authorized(user_id: int) -> bool:
    return user_id in ALLOWED_USER_IDS


class RateLimiter:
    """
    Simple in-memory sliding-window rate limiter, per user.
    Fine for a single-process, single-admin/small-team bot. If this grows
    to many concurrent admins on multiple processes, swap for Redis.
    """

    def __init__(self, max_requests: int, window_seconds: int):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict = {}  # user_id -> list of timestamps

    def allow(self, user_id: int) -> bool:
        now = time.time()
        hits = self._hits.setdefault(user_id, [])
        cutoff = now - self.window_seconds
        # drop anything outside the window
        while hits and hits[0] < cutoff:
            hits.pop(0)
        if len(hits) >= self.max_requests:
            return False
        hits.append(now)
        return True

    def seconds_until_next_slot(self, user_id: int) -> int:
        hits = self._hits.get(user_id, [])
        if not hits:
            return 0
        return max(0, int(self.window_seconds - (time.time() - hits[0])))


def build_default_rate_limiter() -> RateLimiter:
    max_requests = int(os.environ.get("RATE_LIMIT_MAX_REQUESTS", "20"))
    window_seconds = int(os.environ.get("RATE_LIMIT_WINDOW_SECONDS", str(60 * 60)))  # 1 hour
    return RateLimiter(max_requests, window_seconds)
