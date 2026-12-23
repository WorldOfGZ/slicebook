"""The file that administrators read."""

import json
import logging
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from slicebook.core import logfile
from slicebook.core.logfile import LogFile


class _Lines(logging.Formatter):
    """What core/logging.py gives, without the rest of it."""

    def __init__(self, file: LogFile, at: datetime | None = None) -> None:
        super().__init__()
        self._file = file
        self.at = at

    def format(self, record: logging.LogRecord) -> str:
        at = self.at or datetime.now(UTC)
        line = {"timestamp": at.isoformat(), "level": "info", "event": record.getMessage()}
        return json.dumps(self._file.number(None, "", line))


@pytest.fixture
def file(tmp_path: Path) -> LogFile:
    """Nothing is on the disk yet."""
    made = LogFile(tmp_path / "data" / "logs")
    made.setFormatter(_Lines(made))
    return made


def _write(file: LogFile, *events: str, at: datetime | None = None) -> None:
    file.setFormatter(_Lines(file, at))
    for event in events:
        file.handle(logging.LogRecord("test", logging.INFO, "", 0, event, None, None))


def _events(file: LogFile) -> list[str]:
    return [line["event"] for line in file.read()]


def test_the_last_line_comes_first(file: LogFile) -> None:
    """Each has a number of its own, even in the same microsecond."""
    assert _events(file) == []
    _write(file, *(str(n) for n in range(50)))
    assert _events(file) == [str(n) for n in reversed(range(50))]
    numbers = [int(line["id"]) for line in file.read()]
    assert numbers == sorted(set(numbers), reverse=True)


def test_the_file_never_grows(file: LogFile, tmp_path: Path, monkeypatch: Any) -> None:
    """The oldest lines make room for the new ones."""
    monkeypatch.setattr(logfile, "SIZE", 2000)
    _write(file, *(f"line {n}" for n in range(200)))
    kept = sorted((tmp_path / "data" / "logs").iterdir())
    assert [path.name for path in kept] == ["slicebook.log", "slicebook.log.1"]
    assert all(path.stat().st_size <= 2000 for path in kept)
    assert _events(file)[0] == "line 199"
    assert len(_events(file)) > 15


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has other permissions")
def test_nobody_else_on_the_host_reads_it(file: LogFile, tmp_path: Path) -> None:
    """Like the database next to it."""
    _write(file, "one")
    folder = tmp_path / "data" / "logs"
    assert folder.stat().st_mode & 0o777 == 0o700
    assert (folder / "slicebook.log").stat().st_mode & 0o777 == 0o600


def test_lines_go_with_time(file: LogFile) -> None:
    """Those that are recent enough stay where they were."""
    now = datetime.now(UTC)
    _write(file, "old", at=now - logfile.LIFE - timedelta(hours=1))
    _write(file, "recent", at=now - logfile.LIFE + timedelta(hours=1))
    _write(file, "new")
    file.purge()
    assert _events(file) == ["new", "recent"]
    file.purge()
    assert _events(file) == ["new", "recent"]


def test_everything_can_be_forgotten(file: LogFile, monkeypatch: Any) -> None:
    """In both files, and writing goes on."""
    monkeypatch.setattr(logfile, "SIZE", 500)
    _write(file, *(f"line {n}" for n in range(20)))
    file.clear()
    assert _events(file) == []
    _write(file, "after")
    assert _events(file) == ["after"]


def test_a_line_that_was_cut_is_left_out(file: LogFile, tmp_path: Path) -> None:
    """A power cut in the middle of one, or a file that someone changed."""
    _write(file, "whole")
    path = tmp_path / "data" / "logs" / "slicebook.log"
    with path.open("ab") as opened:
        opened.write(b'{"id": "1", "event": "cu\n[]\n{"id": "2"}\n\x00\x00\n')
    _write(file, "next")
    assert _events(file) == ["next", "whole"]


def test_a_disk_that_fails_stops_nothing(
    file: LogFile, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The console still has the line, and the application goes on."""

    def full(*_args: object) -> int:
        raise OSError(28, "No space left on device")

    _write(file, "before")
    with monkeypatch.context() as broken:
        broken.setattr(os, "open", full)
        _write(file, "lost")
        file.purge()
    _write(file, "after")
    assert _events(file) == ["after", "before"]
    assert capsys.readouterr().err == ""


def test_a_mistake_in_a_line_is_said_and_no_more(
    file: LogFile, capsys: pytest.CaptureFixture[str]
) -> None:
    """As the standard library does, on the error output."""
    file.handle(logging.LogRecord("test", logging.INFO, "", 0, "%d", ("x",), None))
    assert "TypeError" in capsys.readouterr().err
    assert _events(file) == []
