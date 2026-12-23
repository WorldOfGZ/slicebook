"""The log that administrators read in the interface (docs/adr/0024).

The same lines as the standard output, in two small files. A file, and not the database: what goes
wrong is often the database, and a line must not wait for a transaction.
"""

import json
import logging
import os
import time
from collections.abc import Iterable, Iterator
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import RLock
from typing import Any

# Of each of the two files: thousands of lines, and never the disk of someone.
SIZE = 1024 * 1024
LIFE = timedelta(days=14)
_SECONDS = len("2026-12-23T08:00:00")
# Windows would write another end of line.
_BINARY = getattr(os, "O_BINARY", 0)


class LogFile(logging.Handler):
    """Writes lines of JSON, and reads them again."""

    def __init__(self, folder: Path) -> None:
        super().__init__()
        self._folder = folder
        self._current = folder / "slicebook.log"
        self._previous = folder / "slicebook.log.1"
        self._last = 0
        self._alone = RLock()

    def emit(self, record: logging.LogRecord) -> None:
        """Add a line. A disk that is full or away only loses it here: the container has it."""
        try:
            self._write(self.format(record))
        except OSError:
            return
        except Exception:
            self.handleError(record)

    def number(self, _logger: Any, _method: str, event: Any) -> Any:
        """A processor that gives each line a number of its own, larger than the one before."""
        with self._alone:
            self._last = max(self._last + 1, time.time_ns() // 1000)
            return {"id": str(self._last), **event}

    def read(self) -> Iterator[dict[str, Any]]:
        """Every line, the last one first. Few are read when few are needed: a NAS is slow."""
        with self._alone:
            lines = [line for path in self._files() for line in _lines(path)]
        return (entry for line in reversed(lines) if (entry := _entry(line)))

    def clear(self) -> None:
        """Forget everything."""
        with self._alone:
            for path in self._files():
                path.unlink(missing_ok=True)

    def purge(self) -> None:
        """Forget what is too old. Runs every day, and never stops the rest of the clean-up."""
        oldest = (datetime.now(UTC) - LIFE).isoformat()[:_SECONDS]
        with self._alone, suppress(OSError):
            for path in self._files():
                lines = _lines(path)
                kept = [line for line in lines if _date(line) >= oldest]
                if len(kept) < len(lines):
                    self._replace(path, kept)

    def _files(self) -> tuple[Path, Path]:
        return self._previous, self._current

    def _write(self, line: str) -> None:
        written = line.encode() + b"\n"
        with self._alone:
            self._folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            if self._current.exists() and self._current.stat().st_size + len(written) > SIZE:
                self._current.replace(self._previous)
            _append(self._current, written)

    def _replace(self, path: Path, lines: Iterable[bytes]) -> None:
        part = path.with_suffix(".part")
        part.unlink(missing_ok=True)
        _append(part, b"".join(line + b"\n" for line in lines))
        part.replace(path)


def _append(path: Path, content: bytes) -> None:
    # Nobody else on the host has to read it.
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | _BINARY, 0o600)
    with os.fdopen(descriptor, "ab") as file:
        file.write(content)


def _lines(path: Path) -> list[bytes]:
    try:
        return path.read_bytes().splitlines()
    except OSError:
        return []


def _entry(line: bytes) -> dict[str, Any] | None:
    """A line, unless a power cut left only a part of it."""
    try:
        entry = json.loads(line)
    except ValueError:
        return None
    whole = isinstance(entry, dict) and entry.keys() >= {"id", "timestamp", "level", "event"}
    return entry if whole else None


def _date(line: bytes) -> str:
    entry = _entry(line)
    return entry["timestamp"][:_SECONDS] if entry else ""
