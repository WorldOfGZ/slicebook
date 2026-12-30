"""Limits on attempts."""

import pytest

from slicebook.core import limits
from slicebook.core.errors import AppError
from slicebook.core.limits import Limiter, address_key


def _allowed(limiter: Limiter, key: str, tries: int) -> int:
    count = 0
    for _ in range(tries):
        try:
            limiter.take(key)
        except AppError:
            continue
        count += 1
    return count


def test_a_period_ends(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each key has its own count, which starts again after the period."""
    now = 1000.0
    monkeypatch.setattr(limits.time, "monotonic", lambda: now)
    limiter = Limiter(3, 60)
    assert _allowed(limiter, "a", 5) == 3
    assert _allowed(limiter, "b", 1) == 1
    now += 59
    assert _allowed(limiter, "a", 1) == 0
    now += 1
    assert _allowed(limiter, "a", 5) == 3


def test_memory_stays_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    """Someone who invents names or addresses must not fill the memory."""
    monkeypatch.setattr(limits, "_MAX_KEYS", 10)
    limiter = Limiter(1, 60)
    for number in range(50):
        limiter.take(str(number))
    assert len(limiter._uses) == 10


def test_what_is_over_makes_room_first(monkeypatch: pytest.MonkeyPatch) -> None:
    """Those that still count stay, even with a single use."""
    now = 1000.0
    monkeypatch.setattr(limits.time, "monotonic", lambda: now)
    monkeypatch.setattr(limits, "_MAX_KEYS", 10)
    limiter = Limiter(1, 60)
    assert [_allowed(limiter, f"old {number}", 1) for number in range(9)] == [1] * 9
    now += 30
    assert _allowed(limiter, "someone", 1) == 1
    now += 30
    assert _allowed(limiter, "new", 1) == 1
    assert set(limiter._uses) == {"someone", "new"}
    assert _allowed(limiter, "someone", 1) == 0


def test_an_ipv6_client_is_its_whole_network() -> None:
    """One subscriber has billions of addresses, all in the same /64."""
    assert address_key("2001:db8:1:2:aaaa::1") == address_key("2001:db8:1:2:bbbb::9")
    assert address_key("2001:db8:1:2::1") != address_key("2001:db8:1:3::1")
    assert address_key("192.0.2.1") != address_key("192.0.2.2")
    assert address_key(None) == "unknown"
