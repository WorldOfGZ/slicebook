"""Files that the disk does not give when the server wants to read them (services/analysis.py)."""

import errno
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest
import structlog
from api.test_waiting import _drop
from conftest import Browser
from library import add_version, new_project, refused, reload
from metadata.test_readers import _bambu
from sqlalchemy import update

from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import Analysis, FileVersion, WaitingFile
from slicebook.services import analysis

_OLD = {"plates": [], "material": "What an older version had found"}


def _states(browser: Browser, project: dict[str, Any]) -> list[str]:
    return [file["versions"][0]["analysis"] for file in reload(browser, project)["files"]]


def _wait_for(read: Callable[[], object], expected: object) -> None:
    for _ in range(200):
        if read() == expected:
            return
        time.sleep(0.05)
    raise AssertionError("it never came")


def _read_all() -> None:
    with open_database() as db:
        while analysis.read_next(db):
            pass


@pytest.fixture
def project(admin: Browser) -> dict[str, Any]:
    """Three sliced files that an update wants to read again. The last one is read first."""
    made = new_project(admin)
    for name in ("one", "two", "three"):
        add_version(admin, made, f"{name}.gcode.3mf", _bambu())
    _wait_for(lambda: _states(admin, made), ["done"] * 3)
    _want_all()
    return made


def _want_all() -> None:
    """As a migration does, for the test alone to read them.

    The reader of the application goes on looking for a moment after its last file: it is stopped,
    or it would take these ones when the computer is busy.
    """
    for reader in list(analysis._readers):
        reader.stop()
    with open_database() as db:
        for kind in (FileVersion, WaitingFile):
            db.execute(update(kind).values(analysis=Analysis.PENDING, details=_OLD))
        db.commit()


@contextmanager
def _library_away() -> Iterator[None]:
    """The share is not mounted: its folder is there, and empty."""
    there = get_settings().library_dir
    aside = there.with_name("aside")
    there.rename(aside)
    there.mkdir()
    yield
    there.rmdir()
    aside.rename(there)


def _old(browser: Browser, project: dict[str, Any]) -> list[bool]:
    files = reload(browser, project)["files"]
    return [file["versions"][0]["details"]["material"] == _OLD["material"] for file in files]


def test_a_file_that_is_refused_is_read_later(admin: Browser, project: dict[str, Any]) -> None:
    """It keeps what was known of it, says so, and does not hold back the ones behind it."""
    with refused("v001_three.gcode.3mf"):
        _read_all()
        assert _states(admin, project) == ["done", "done", "away"]
        assert _old(admin, project) == [False, False, True]
    # Nothing is asked for twice in a row.
    _read_all()
    assert _states(admin, project)[2] == "away"
    with open_database() as db:
        analysis.ask_again(db)
    _read_all()
    assert _states(admin, project) == ["done"] * 3
    assert _old(admin, project) == [False] * 3


def test_a_file_that_does_not_open(
    admin: Browser, project: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A NAS may show a file and refuse its content. The process that reads cannot say so."""
    real = Path.open

    def keep(path: Path, *about: Any, **options: Any) -> Any:
        if path.name == "v001_two.gcode.3mf":
            raise PermissionError(errno.EACCES, "refused", str(path))
        return real(path, *about, **options)

    monkeypatch.setattr(Path, "open", keep)
    _read_all()
    assert _states(admin, project) == ["done", "away", "done"]


def test_a_disk_that_goes_away_during_the_reading(
    admin: Browser, project: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The file is not the one that says nothing."""
    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(analysis, "_understand", lambda *_: patched.setattr(Path, "stat", _fail))
        with open_database() as db:
            assert analysis.read_next(db)
    assert _states(admin, project) == ["pending", "pending", "away"]


def test_pictures_wait_for_a_disk_that_is_full(
    admin: Browser, project: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The database is on the same one. The file does not keep the others waiting either."""

    def full(*_all: object) -> None:
        raise AppError(ErrorCode.DISK_FULL, "Not enough room on the disk", 507)

    with monkeypatch.context() as patched:
        patched.setattr(analysis.disk, "check_room", full)
        _read_all()
    assert _states(admin, project) == ["away"] * 3
    with open_database() as db:
        analysis.ask_again(db)
    _read_all()
    assert _states(admin, project) == ["done"] * 3


def _fail(_path: Path, **_options: object) -> None:
    raise OSError(errno.EIO, "gone")


def test_a_library_that_is_away_is_asked_once(admin: Browser, project: dict[str, Any]) -> None:
    """Hundreds of files would each leave a line in the logs."""
    waiting = _drop(admin, "lamp.gcode.3mf", _bambu())
    _read_all()
    assert admin.send("GET", "/waiting").json()[0]["analysis"] == "done"
    _want_all()
    with _library_away(), structlog.testing.capture_logs() as logs:
        _read_all()
    assert _states(admin, project) == ["away"] * 3
    (now,) = admin.send("GET", "/waiting").json()
    assert (now["id"], now["analysis"]) == (waiting["id"], "away")
    # One for the file, one for the library.
    assert [line["event"] for line in logs] == ["the disk failed"] * 2


def test_the_reader_asks_again_by_itself(
    admin: Browser, project: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nobody has to send a file, or to start the application again."""
    with _library_away():
        _read_all()
    monkeypatch.setattr(analysis, "_SOON", 0.2)
    asked: list[float] = []
    real = analysis.ask_again

    def count(db: Any) -> None:
        asked.append(time.monotonic())
        # The first time comes with the start. The share is still away, then for a while.
        if len(asked) > 3:
            real(db)

    monkeypatch.setattr(analysis, "ask_again", count)
    reader = analysis.Reader()
    try:
        _wait_for(lambda: _states(admin, project), ["done"] * 3)
        pauses = [after - before for before, after in pairwise(asked)]
        assert len(asked) == 4
        # Less and less often. A busy computer makes a pause longer, never shorter.
        assert all(pause >= least for pause, least in zip(pauses, (0.2, 0.4, 0.8), strict=True))
        time.sleep(0.5)
        assert len(asked) == 4
    finally:
        reader.stop()


def test_a_waiting_file_that_is_refused(admin: Browser) -> None:
    """The same as in a project, where it goes on waiting to be read."""
    _drop(admin, "lamp.gcode.3mf", _bambu())

    def state() -> str:
        return admin.send("GET", "/waiting").json()[0]["analysis"]

    _wait_for(state, "done")
    _want_all()
    with refused("lamp.gcode.3mf"):
        _read_all()
    assert state() == "away"
    with open_database() as db:
        analysis.ask_again(db)
    _read_all()
    assert state() == "done"


def test_nobody_draws_a_file_that_is_out_of_reach(admin: Browser, project: dict[str, Any]) -> None:
    """A browser would ask for it in vain. It may also have the pictures of its slicer."""
    with _library_away():
        _read_all()
    assert admin.send("GET", "/undrawn-files").json() == []
