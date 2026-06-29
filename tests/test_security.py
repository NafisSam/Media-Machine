import importlib
import os

import core.security as security


def test_fail_safe_when_unset(monkeypatch):
    monkeypatch.delenv("ALLOWED_USER_IDS", raising=False)
    importlib.reload(security)
    assert security.ALLOWED_USER_IDS == set()
    assert security.is_authorized(12345) is False


def test_authorized_when_in_allowlist(monkeypatch):
    monkeypatch.setenv("ALLOWED_USER_IDS", "111,222, 333")
    importlib.reload(security)
    assert security.is_authorized(111) is True
    assert security.is_authorized(222) is True
    assert security.is_authorized(999) is False


def test_invalid_entries_in_allowlist_are_ignored_not_fatal(monkeypatch):
    monkeypatch.setenv("ALLOWED_USER_IDS", "111,not_a_number,222")
    importlib.reload(security)
    assert security.is_authorized(111) is True
    assert security.is_authorized(222) is True


def test_rate_limiter_blocks_after_max():
    rl = security.RateLimiter(max_requests=3, window_seconds=60)
    assert rl.allow(1) is True
    assert rl.allow(1) is True
    assert rl.allow(1) is True
    assert rl.allow(1) is False  # 4th request in window


def test_rate_limiter_is_per_user():
    rl = security.RateLimiter(max_requests=1, window_seconds=60)
    assert rl.allow(1) is True
    assert rl.allow(1) is False
    assert rl.allow(2) is True  # different user, separate bucket


def test_rate_limiter_window_expires(monkeypatch):
    rl = security.RateLimiter(max_requests=1, window_seconds=10)
    t = [1000.0]
    monkeypatch.setattr(security.time, "time", lambda: t[0])
    assert rl.allow(1) is True
    assert rl.allow(1) is False
    t[0] += 11  # past the window
    assert rl.allow(1) is True
