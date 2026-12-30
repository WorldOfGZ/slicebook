"""Limits on attempts and requests.

Counters live in memory: the application is a single process, and nobody but the owner of the
container can restart it. Nothing about who tried what is written anywhere.
"""

import ipaddress
import time
from threading import Lock

from slicebook.core.errors import AppError, ErrorCode

_MAX_KEYS = 10_000


class Limiter:
    """At most ``limit`` uses of a key per period of ``seconds``."""

    def __init__(self, limit: int, seconds: int) -> None:
        self._limit = limit
        self._seconds = seconds
        self._lock = Lock()
        # Key: (end of the period, uses)
        self._uses: dict[str, tuple[float, int]] = {}

    def take(self, key: str) -> None:
        """Count one use, or refuse it. Counting comes first, so parallel tries gain nothing."""
        now = time.monotonic()
        with self._lock:
            end, uses = self._uses.get(key, (0.0, 0))
            if now >= end:
                self._make_room(now)
                end, uses = now + self._seconds, 0
            if uses < self._limit:
                self._uses[key] = (end, uses + 1)
                return
        raise AppError(
            ErrorCode.TOO_MANY_ATTEMPTS, "Too many attempts", 429, retry_after=int(end - now) + 1
        )

    def reset(self, key: str | None = None) -> None:
        """Forget the uses of one key, or everything."""
        with self._lock:
            if key is None:
                self._uses.clear()
            else:
                self._uses.pop(key, None)

    def _make_room(self, now: float) -> None:
        if len(self._uses) < _MAX_KEYS:
            return
        self._uses = {key: use for key, use in self._uses.items() if use[0] > now}
        if len(self._uses) < _MAX_KEYS:
            return
        # Those with the fewest uses first, and many at once, so that it does not happen each time.
        # Someone who invents names must not free the one that they are locked out of.
        order = sorted(self._uses, key=lambda key: self._uses[key][1])
        for key in order[: _MAX_KEYS // 10]:
            del self._uses[key]


def address_key(address: str | None) -> str:
    """What identifies a client: its IPv4 address, or its IPv6 network, which one client owns."""
    if address is None:
        return "unknown"
    parsed = ipaddress.ip_address(address)
    if parsed.version == 4:  # noqa: PLR2004 - the IP version
        return address
    return str(ipaddress.ip_network((address, 64), strict=False))


# Every request to the API, per client or per token.
requests = Limiter(1200, 60)
# Requests that check a secret without being signed in: password, setup code, link.
anonymous = Limiter(20, 60)
# Passwords and two-step codes, per account, whether the account exists or not.
accounts = Limiter(5, 15 * 60)
# Passwords of a public link, whoever asks: someone may have thousands of addresses.
links = Limiter(100, 60 * 60)
# What the interface reports by itself, per account: a page that fails in a loop is one problem.
browsers = Limiter(30, 60)


def reset_all() -> None:
    """Forget every counter."""
    for limiter in (requests, anonymous, accounts, links, browsers):
        limiter.reset()
