"""A pretend Spoolman, which answers like version 0.27 does."""

import gzip
import json
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from typing import Any

# How Slicebook names the two that are not archived: their number, and when they were added.
ORANGE, GALAXY = "1-1764583200", "2-1764583200"
_ADDED = "2025-12-01T10:00:00Z"


class FakeSpoolman:
    """Its spools, what it was asked, and how it misbehaves."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, str, Any]] = []
        self.logins: list[str | None] = []
        # None: answer. A number: this status. "cut": hang up. "html": another server.
        # "gzip" and "half": behind a proxy that compresses, and that may lose the end.
        self.mood: int | str | None = None
        self.page = "<html>Hello</html>"
        orange = {
            "id": 1,
            "name": "Orange",
            "vendor": {"id": 1, "name": "Prusament"},
            "material": "PETG",
            "price": 29.9,
            "weight": 1000.0,
            "color_hex": "F0B010",
        }
        galaxy = {
            "id": 2,
            "name": "Galaxy",
            "material": "PLA",
            "multi_color_hexes": "111111,ff0000",
        }
        self.spools: dict[int, dict[str, Any]] = {
            1: {
                "id": 1,
                "registered": _ADDED,
                "filament": orange,
                "remaining_weight": 120.0,
                "location": "Shelf 1",
                "last_used": "2026-12-20T09:30:00",
                "archived": False,
            },
            2: {
                "id": 2,
                "registered": _ADDED,
                "filament": galaxy,
                "price": 9.5,
                "initial_weight": 500,
                "archived": False,
            },
            3: {"id": 3, "registered": _ADDED, "filament": galaxy, "archived": True},
        }
        # What it keeps of SpoolmanDB. A number: this status.
        self.catalogue: object = []
        self.address = ""

    @property
    def written(self) -> list[tuple[str, str, Any]]:
        """What someone tried to change. Nothing should ever be there."""
        return [one for one in self.asked if one[0] != "GET"]


@contextmanager
def fake_spoolman() -> Iterator[FakeSpoolman]:
    """Run one on this machine."""
    fake = FakeSpoolman()

    class Handler(BaseHTTPRequestHandler):
        def _answer(self) -> None:
            size = int(self.headers.get("content-length", 0))
            body = json.loads(self.rfile.read(size)) if size else None
            path = self.path.split("?")[0]
            fake.logins.append(self.headers.get("authorization"))
            if isinstance(fake.mood, int):
                self._send(fake.mood, {"message": "no"})
                return
            fake.asked.append((self.command, path, body))
            if fake.mood == "cut":
                self.close_connection = True
                return
            if fake.mood == "html":
                self._send(200, fake.page)
            elif path == "/api/v1/info":
                self._send(200, {"version": "0.27.1", "db_type": "sqlite"})
            elif path == "/api/v1/spool":
                self._send(200, list(fake.spools.values()))
            elif path == "/api/v1/external/filament":
                kept = fake.catalogue
                self._send(kept if isinstance(kept, int) else 200, kept)
            else:
                self._send(404, {"message": "Not Found"})

        def _send(self, status: int, body: object) -> None:
            content = (body if isinstance(body, str) else json.dumps(body)).encode()
            self.send_response(status)
            if fake.mood in {"gzip", "half"}:
                content = gzip.compress(content)
                self.send_header("content-encoding", "gzip")
            if fake.mood == "half":
                content = content[: len(content) // 2]
            self.send_header("content-length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        do_GET = do_PUT = do_POST = do_PATCH = do_DELETE = _answer

        def log_message(self, format: str, *args: object) -> None:
            """Say nothing."""

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    fake.address = f"http://127.0.0.1:{server.server_address[1]}"
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        yield fake
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
