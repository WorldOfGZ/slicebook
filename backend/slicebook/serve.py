"""Production entry point: ``python -m slicebook.serve``.

Opens one socket for IPv4 and IPv6. ``uvicorn --host ::`` is IPv6-only and ``--host 0.0.0.0``
IPv4-only, while a name such as ``slicebook.local`` may resolve to either.
"""

import socket
from types import FrameType

import uvicorn

from slicebook.core.config import SERVER_PORT

# Docker sends SIGKILL ten seconds after SIGTERM.
_GRACE_SECONDS = 5
_BACKLOG = 2048
# Browsers send a few thousand bytes. Without a limit, a header that never ends fills the memory.
_LARGEST_HEAD = 64 * 1024


def listening_socket(port: int = SERVER_PORT) -> socket.socket:
    """A socket listening on every address, dual stack when the kernel has IPv6."""
    if socket.has_dualstack_ipv6():
        sock = socket.create_server(
            ("", port), family=socket.AF_INET6, backlog=_BACKLOG, dualstack_ipv6=True
        )
    else:
        sock = socket.create_server(("", port), backlog=_BACKLOG)
    sock.set_inheritable(True)
    return sock


class _Server(uvicorn.Server):
    """End with exit code 0 after a graceful stop, instead of raising the signal again."""

    def handle_exit(self, sig: int, frame: FrameType | None) -> None:
        super().handle_exit(sig, frame)
        self._captured_signals.clear()


def configuration() -> uvicorn.Config:
    """How the server answers."""
    return uvicorn.Config(
        "slicebook.main:create_app",
        factory=True,
        # Done by ClientMiddleware, with the proxies chosen in the interface.
        proxy_headers=False,
        server_header=False,
        access_log=False,
        log_config=None,
        # The other one, httptools, knows no limit.
        http="h11",
        h11_max_incomplete_event_size=_LARGEST_HEAD,
        timeout_graceful_shutdown=_GRACE_SECONDS,
    )


def main() -> None:
    """Run the server until it is asked to stop."""
    _Server(configuration()).run(sockets=[listening_socket()])


if __name__ == "__main__":  # pragma: no cover
    main()
