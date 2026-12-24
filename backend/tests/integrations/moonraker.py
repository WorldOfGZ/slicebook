"""A pretend printer, which answers like a Snapmaker U1 does."""

import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit


class FakePrinter:
    """What it is doing, what it did, and the files it holds."""

    def __init__(self) -> None:
        self.state = "standby"
        self.file = ""
        self.position = 0
        # An HTTP status in place of any answer.
        self.mood: int | None = None
        self.jobs: list[dict[str, Any]] = []
        self.files: dict[str, bytes] = {}
        self.metadata: dict[str, dict[str, Any]] = {}
        # What its heads hold. Only a Snapmaker says it: the others answer with nothing.
        self.heads: dict[str, Any] = {}
        # The objects of the plate that someone stopped, as Klipper says them.
        self.stopped: Any = []
        self.asked: list[tuple[str, str]] = []
        self.keys: set[str | None] = set()
        self.address = ""

    def start(self, file: str, content: bytes = b"G28\n", **about: object) -> None:
        """Someone starts a print."""
        self.files[file] = content
        self.metadata[file] = {
            "size": len(content),
            "slicer": "SnapmakerOrca",
            "estimated_time": 1000,
            "gcode_start_byte": 100,
            "gcode_end_byte": 1100,
            "filament_total": 1000.0,
            "filament_type": "PLA;PETG;PLA",
            "filament_colour": "#111111;#F0B010;#FFFFFF",
            "filament_weight": [10.0, 5.0, 0.0],
            **about,
        }
        self.state, self.file, self.position = "printing", file, 100
        self.stopped = []
        self.jobs.append(self._job("in_progress"))

    def load(self, *heads: tuple[str, str, str] | None, order: Sequence[int] = ()) -> None:
        """Put spools in its heads: a brand, a material and a colour. None for an empty one."""
        self.heads = {
            "filament_vendor": [one[0] if one else "NONE" for one in heads],
            "filament_type": [one[1] if one else "NONE" for one in heads],
            "filament_color_rgba": [one[2] if one else "FFFFFFFF" for one in heads],
            "filament_exist": [one is not None for one in heads],
            # As long as this, whatever the file holds.
            "extruder_map_table": [*(order or range(len(heads))), *[0] * 28],
            # What tells one spool from its twins. Nobody should ask for it.
            "filament_sku": [34126 for _ in heads],
        }

    def _job(self, status: str) -> dict[str, Any]:
        return {
            "job_id": f"{len(self.jobs) + 9:06X}",
            "filename": self.file,
            "status": status,
            "metadata": self.metadata[self.file],
        }

    def end(self, status: str = "completed", used: float = 1000.0, at: float | None = None) -> None:
        """The print ends, well or not."""
        self.state = "complete" if status == "completed" else "cancelled"
        self.jobs[-1] |= {
            "status": status,
            "end_time": 1_797_944_400.0 if at is None else at,
            "print_duration": 1234.5,
            "filament_used": used,
        }


@contextmanager
def fake_printer() -> Iterator[FakePrinter]:
    """Run one on this machine."""
    fake = FakePrinter()

    class Handler(BaseHTTPRequestHandler):
        def _answer(self) -> None:
            parts = urlsplit(self.path)
            fake.asked.append((self.command, parts.path))
            fake.keys.add(self.headers.get("x-api-key"))
            if fake.mood:
                self._send(fake.mood, b"{}")
                return
            if parts.path.startswith("/server/files/gcodes/"):
                self._send(
                    200, fake.files[unquote(parts.path.removeprefix("/server/files/gcodes/"))]
                )
                return
            found = self._result(parts.path, parse_qs(parts.query, keep_blank_values=True))
            self._send(200 if found else 404, json.dumps({"result": found}).encode())

        def _result(self, path: str, query: dict[str, list[str]]) -> Any:
            if path == "/server/info":
                return {"klippy_connected": True, "moonraker_version": "2.2.0"}
            if path == "/printer/objects/query":
                card = {"progress": fake.position / 2000, "file_position": fake.position}
                stats = {"state": fake.state, "filename": fake.file}
                wanted = query.get("print_task_config", [""])[0].split(",")
                heads = {name: value for name, value in fake.heads.items() if name in wanted}
                return {
                    "status": {
                        "print_stats": stats,
                        "virtual_sdcard": card,
                        "print_task_config": heads,
                        "exclude_object": {"excluded_objects": fake.stopped},
                    }
                }
            if path == "/server/files/metadata":
                return fake.metadata.get(query["filename"][0])
            if path == "/server/history/list":
                return {"jobs": fake.jobs[::-1][: int(query["limit"][0])]}
            return None

        def _send(self, status: int, content: bytes) -> None:
            self.send_response(status)
            self.send_header("content-length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        do_GET = do_POST = do_PUT = do_DELETE = _answer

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
