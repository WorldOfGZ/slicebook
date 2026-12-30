"""Client address, HTTP hardening and request logging, applied to every request.

The application may sit behind any proxy, or none: nothing here relies on one.
"""

import re
import time
from collections.abc import Iterable, Mapping
from contextvars import ContextVar
from http import HTTPStatus
from ipaddress import IPv4Address, IPv4Network, IPv6Address, IPv6Network, ip_address

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from slicebook.core.logging import Level, get_logger
from slicebook.core.traces import plain

logger = get_logger(__name__)

HEALTH_PATH = "/api/v1/health"
SHARE_PREFIX = "/s/"
SHARE_ASSETS_PREFIX = "/s/assets/"
SEND_PREFIX = "/s/send/"

# Nothing is ever loaded from another origin. "blob:" is for the 3D viewer and photo previews.
CONTENT_SECURITY_POLICY = "; ".join(
    (
        "default-src 'none'",
        "script-src 'self'",
        "style-src 'self'",
        "img-src 'self' blob: data:",
        "font-src 'self'",
        "connect-src 'self'",
        "worker-src 'self' blob:",
        "manifest-src 'self'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    )
)

# Only for the script that reads objects, which is alone in its worker: it may compile the program
# that makes light copies (docs/adr/0019). Nothing else may, and no text ever becomes a script.
READER_SECURITY_POLICY = CONTENT_SECURITY_POLICY.replace(
    "script-src 'self'", "script-src 'self' 'wasm-unsafe-eval'"
)

# Without Strict-Transport-Security: it holds for every port of a machine, so it would cut the plain
# HTTP services that share its name. That choice belongs to the proxy (docs/adr/0007).
SECURITY_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Content-Type-Options": "nosniff",
    # A share link is a secret: its address must never reach another site.
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=(), payment=(), usb=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "X-Robots-Tag": "noindex, nofollow",
}

# Refused beyond, before anyone has to be signed in: a body is read in memory. Files come in
# pieces (services/uploads.py), which have a limit of their own.
MAX_BODY = 2 * 1024 * 1024
MAX_PIECE = 16 * 1024 * 1024


# Not worth a line each: the pieces of a file, what browsers report, and the logs once cleared.
_MANY = re.compile(r"^/api/v1/(logs$|projects/[^/]+/uploads/)")
_READS = {"GET", "HEAD", "OPTIONS"}
_LONGEST_METHOD = 20


def loggable_path(path: str) -> str:
    """Return ``path`` with any share token removed."""
    if path.startswith(SHARE_PREFIX) and not path.startswith((SHARE_ASSETS_PREFIX, SEND_PREFIX)):
        return f"{SHARE_PREFIX}[token]"
    return plain(path)


def _level(method: str, path: str, status: int) -> Level:
    """What was changed or refused is worth a line. The rest would bury it."""
    if status >= HTTPStatus.INTERNAL_SERVER_ERROR:
        return Level.ERROR
    if status == HTTPStatus.NOT_FOUND and not path.startswith(("/api/", SHARE_PREFIX)):
        # Robots try every address that they know.
        return Level.DEBUG
    if status < HTTPStatus.BAD_REQUEST and (method in _READS or _MANY.match(path)):
        return Level.DEBUG
    return Level.INFO


# Address of the client of the current request, for the limits and the audit log. Never log it.
client_address: ContextVar[str | None] = ContextVar("client_address", default=None)


class _TrustedProxies:
    """The proxies whose word is taken about client addresses, set in the interface."""

    networks: tuple[IPv4Network | IPv6Network, ...] = ()


def trust_proxies(networks: Iterable[IPv4Network | IPv6Network]) -> None:
    """Replace the trusted proxies. Takes effect on the next request."""
    _TrustedProxies.networks = tuple(networks)


# Some proxies add the port that the address came from.
_WITH_PORT = re.compile(r"\[([^\]]*)\](?::\d{1,5})?|([\d.]+):\d{1,5}")


def _parse(address: str) -> IPv4Address | IPv6Address | None:
    address = address.strip()
    if port := _WITH_PORT.fullmatch(address):
        address = port[1] or port[2] or ""
    try:
        # Without the name of the network card, which says nothing of who is calling.
        parsed = ip_address(address.partition("%")[0])
    except ValueError:
        return None
    # The socket listens on IPv4 and IPv6 at once: IPv4 clients appear as ::ffff:192.0.2.1.
    return getattr(parsed, "ipv4_mapped", None) or parsed


def real_address(peer: str, forwarded_for: str) -> str | None:
    """The nearest address that is not a trusted proxy.

    Each proxy adds the address it saw at the end of X-Forwarded-For, so the list is read from
    the end. What comes before an untrusted address may have been made up by the client. So may
    what comes before one that cannot be read: the proxy is then the last one that is sure.
    """
    current = _parse(peer)
    for hop in reversed(forwarded_for.split(",")):
        if current is None or not any(current in net for net in _TrustedProxies.networks):
            break
        if (named := _parse(hop)) is None:
            break
        current = named
    return None if current is None else str(current)


class ClientMiddleware:
    """Find out who is calling, and whether the browser uses HTTPS."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            headers = Headers(scope=scope)
            if "content-length" in headers and "transfer-encoding" in headers:
                # A proxy in front may read another end than we do, and take the rest for another
                # request. No browser sends both.
                await PlainTextResponse(
                    "Two lengths", status_code=400, headers={"Connection": "close"}
                )(scope, receive, send)
                return
            peer = scope["client"][0] if scope["client"] else ""
            # A proxy may add a line of its own after the one of the client: they are one list.
            forwarded = ",".join(headers.getlist("x-forwarded-for"))
            client_address.set(real_address(peer, forwarded))
            # Believed from anyone: lying about it only changes the sender's own cookie, and a
            # proxy with HTTPS then works without any setting (docs/adr/0007).
            if headers.get("x-forwarded-proto", "").split(",")[0].strip().lower() == "https":
                scope["scheme"] = "https"
        await self.app(scope, receive, send)


class SecurityHeadersMiddleware:
    """Add the security headers to every HTTP response."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    headers.setdefault(name, value)
                if scope["path"].startswith(("/api/", SHARE_PREFIX)):
                    headers.setdefault("Cache-Control", "no-store")
            await send(message)

        await self.app(scope, receive, send_with_headers)


class BuildMiddleware:
    """Say with each answer which build of its page the server has.

    A page that was open during an update is still the old one, and the rest of it is gone.
    """

    def __init__(self, app: ASGIApp, builds: Mapping[str, str]) -> None:
        self.app = app
        # By the start of the addresses that a page asks for its data.
        self.builds = builds

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        found = (one for start, one in self.builds.items() if scope["path"].startswith(start))
        build = next(found, None) if scope["type"] == "http" else None

        async def send_with_build(message: Message) -> None:
            if build and message["type"] == "http.response.start":
                MutableHeaders(scope=message)["X-Slicebook-Build"] = build
            await send(message)

        await self.app(scope, receive, send_with_build)


class RequestLogMiddleware:
    """Log method, path, status and duration: no address, no query string, no share token.

    When a request was refused, api/errors.py leaves the reason in its state.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = time.perf_counter()
        status = 500
        # Here first, so that every part of the application gets the same one.
        state = scope.setdefault("state", {})

        async def capture_status(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, capture_status)
        finally:
            # The container checks itself twice a minute, which would bury everything else.
            if scope["path"] != HEALTH_PATH or status != HTTPStatus.OK:
                logger.log(
                    _level(scope["method"], scope["path"], status).number,
                    "request",
                    # Whoever sends a request chooses it: 60 KB of it would push the rest out.
                    method=plain(scope["method"], _LONGEST_METHOD),
                    path=loggable_path(scope["path"]),
                    status=status,
                    **state.get("why", {}),
                    duration_ms=round((time.perf_counter() - started) * 1000, 1),
                )
