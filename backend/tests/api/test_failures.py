"""What happens when something breaks. An update of a library shows here first, and nowhere else."""

import asyncio
import errno
import json
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
import structlog
from conftest import Browser
from fastapi.testclient import TestClient
from integrations.moonraker import FakePrinter, fake_printer
from integrations.spoolman import fake_spoolman
from library import CUBE, TALLER, add_version, folder, new_project, reload, upload
from metadata.test_readers import _bambu
from sqlalchemy import select

from slicebook import main
from slicebook.core import crypto
from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.core.errors import AppError, ErrorCode
from slicebook.integrations.contract import IntegrationError, Problem
from slicebook.integrations.cost.integration import Costs
from slicebook.integrations.moonraker.integration import Moonraker
from slicebook.models import Analysis, FileVersion, Printer, Project, TrashEntry, User
from slicebook.services import analysis, imports, printers, setup, trash
from slicebook.storage import disk, library


def _events(logs: list[Any]) -> list[tuple[str, str | None]]:
    return [(log["event"], log.get("error")) for log in logs]


def _wait_for[T](read: Callable[[], T], ready: Callable[[T], bool]) -> T:
    """What is read once it is as expected: the work is done by a thread."""
    for _ in range(200):
        found = read()
        if ready(found):
            return found
        time.sleep(0.05)
    raise AssertionError("it never came")


def _job(admin: Browser) -> dict[str, Any]:
    """The import of the only folder that waits, once it is over."""
    return _wait_for(
        lambda: admin.send("GET", "/imports").json()[0]["job"],
        lambda job: job["state"] in {"done", "failed"},
    )


# The work in the background goes on


@pytest.mark.parametrize(
    ("work", "loop", "event"),
    [
        ("_clean_up", main._clean_up_daily, "daily clean-up failed"),
        ("_look_for_updates", main._look_for_updates_daily, "looking for updates failed"),
        ("_settle_spools", main._settle_spools_daily, "spools of older prints"),
    ],
)
def test_the_daily_work_survives_a_failure(
    monkeypatch: pytest.MonkeyPatch,
    work: str,
    loop: Callable[[], Any],
    event: str,
) -> None:
    """Otherwise the trash would fill up until the next restart."""
    done: list[int] = []

    def fail() -> None:
        done.append(1)
        if len(done) == 3:
            raise KeyboardInterrupt
        raise RuntimeError("broken")

    async def at_once(_seconds: float) -> None:
        return None

    monkeypatch.setattr(main, work, fail)
    monkeypatch.setattr(main.asyncio, "sleep", at_once)
    with structlog.testing.capture_logs() as logs, pytest.raises(KeyboardInterrupt):
        asyncio.run(loop())
    assert _events(logs) == [(event, "RuntimeError")] * 2


def test_older_prints_wait_for_the_spools(monkeypatch: pytest.MonkeyPatch) -> None:
    """After a power cut, what knows them may start well after Slicebook."""
    answers = iter([False] * 8 + [True, False])
    pauses: list[float] = []

    async def at_once(seconds: float) -> None:
        pauses.append(seconds)
        if len(pauses) == 10:
            raise KeyboardInterrupt

    monkeypatch.setattr(main, "_settle_spools", lambda: next(answers))
    monkeypatch.setattr(main.asyncio, "sleep", at_once)
    with pytest.raises(KeyboardInterrupt):
        asyncio.run(main._settle_spools_daily())
    minutes = [pause / 60 for pause in pauses]
    assert minutes == [1, 2, 4, 8, 16, 32, 60, 60, 24 * 60, 1]


def test_a_stop_waits_for_the_work_under_way(monkeypatch: pytest.MonkeyPatch) -> None:
    """The database would close while it is read. A failure does not hold the stop either."""
    under_way: list[int] = []
    left_when_it_closes: list[int] = []

    class Database:
        def dispose(self) -> None:
            left_when_it_closes.append(len(under_way))

    def slow() -> None:
        under_way.append(1)
        time.sleep(0.3)
        under_way.pop()
        raise RuntimeError("broken")

    monkeypatch.setattr(main, "_DAY", 0)
    monkeypatch.setattr(main, "_clean_up", slow)
    monkeypatch.setattr(main, "_look_for_updates", slow)
    monkeypatch.setattr(main, "get_engine", Database)
    with TestClient(main.create_app()):
        _wait_for(lambda: len(under_way), lambda count: count == 2)
    assert left_when_it_closes == [0]


def test_files_are_still_read_after_a_failure(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The reader is one thread: without it, every file would wait for the next restart."""
    broken = threading.Event()
    real = analysis.read_next

    def once(db: Any) -> bool:
        if broken.is_set():
            return real(db)
        broken.set()
        raise RuntimeError("broken")

    monkeypatch.setattr(analysis, "read_next", once)
    project = new_project(admin)
    add_version(admin, project, "one.gcode.3mf", _bambu())
    assert broken.wait(5)
    add_version(admin, project, "two.gcode.3mf", _bambu())
    _wait_for(
        lambda: {file["versions"][0]["analysis"] for file in reload(admin, project)["files"]},
        lambda states: states == {"done"},
    )


def test_a_file_that_goes_away_while_it_is_read(admin: Browser) -> None:
    """Deleted with its project, or on its own."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    with open_database() as db:
        version_id = db.scalars(select(FileVersion.id)).one()
        project_id = db.scalars(select(Project.id)).one()
        db.rollback()
        admin.send("DELETE", f"/projects/{project['id']}/files/{file['id']}")
        analysis._save(db, project_id, version_id, None)
        admin.send("DELETE", f"/projects/{project['id']}")
        analysis._save(db, project_id, version_id, None)
        assert not list(db.scalars(select(FileVersion)))


# Printers


@pytest.fixture
def printer(admin: Browser, monkeypatch: pytest.MonkeyPatch) -> Iterator[FakePrinter]:
    """A printer that is known, and looked at when a test wants to."""
    monkeypatch.setattr(printers, "wake", lambda: None)
    printers._watched.clear()
    with fake_printer() as fake:
        body = {"kind": "moonraker", "name": "U1", "settings": {"address": fake.address}}
        assert admin.send("POST", "/printers", body).status_code == 201
        yield fake
    printers._watched.clear()


def _look() -> None:
    with open_database() as db:
        for one in printers.configured(db):
            printers.look(db, one)


def _activity(admin: Browser) -> str:
    return admin.send("GET", "/printers").json()[0]["activity"]


def test_a_mistake_about_a_printer_stays_inside(
    admin: Browser, printer: FakePrinter, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The others go on, and it is said once in the settings."""
    _look()
    assert _activity(admin) == "idle"
    with monkeypatch.context() as broken:
        broken.setattr(Moonraker, "state", lambda _self: 1 / 0)
        with structlog.testing.capture_logs() as logs:
            _look()
    assert ("looking at a printer failed", "ZeroDivisionError") in _events(logs)
    assert _activity(admin) == "away"
    setup_view = admin.send("GET", "/printers/setup").json()
    assert setup_view["printers"][0]["problem"] == "internal"
    with structlog.testing.capture_logs() as logs:
        _look()
        _look()
    # Said once, like the failure.
    assert [log["event"] for log in logs].count("a printer answers again") == 1
    assert _activity(admin) == "idle"
    assert printer.asked


def test_the_thread_that_looks_at_printers_survives(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It waits a little, then looks again."""
    rounds: list[int] = []

    def fail(_self: printers.Watcher) -> float:
        rounds.append(1)
        raise RuntimeError("broken")

    monkeypatch.setattr(printers.Watcher, "_round", fail)
    monkeypatch.setattr(printers, "_AWAY", 0.01)
    watcher = printers.Watcher()
    for _ in range(200):
        if len(rounds) > 2:
            break
        time.sleep(0.01)
    watcher.stop()
    assert len(rounds) > 2
    assert admin.send("GET", "/health").status_code == 200


def test_a_name_still_tells_when_the_file_cannot_be_read(
    admin: Browser, printer: FakePrinter, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The printer says how large its file is, then does not give it."""
    project = new_project(admin)
    content = b"; generated by OrcaSlicer\nG1 X1\n"
    add_version(admin, project, "bracket-left.gcode", content)

    def refuse(_self: Moonraker, _job: Any) -> str:
        raise IntegrationError(Problem.UNREACHABLE)

    monkeypatch.setattr(Moonraker, "digest", refuse)
    printer.start("bracket-left.gcode", content)
    _look()
    job = admin.send("GET", "/printers").json()[0]["job"]
    assert (job["file_name"], job["sure"]) == ("bracket-left.gcode", False)


def test_a_printer_whose_settings_do_not_fit_any_more(admin: Browser) -> None:
    """After an update of its integration, for example: it says so, and nothing else stops."""
    with open_database() as db:
        db.add(Printer(name="Old", integration="moonraker", settings={"address": "ftp://nas"}))
        db.commit()
    _look()
    assert _activity(admin) == "away"


# What it costs, and the spools


def test_a_print_is_written_down_without_its_cost(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The print matters more."""
    admin.send("PUT", "/integrations/cost", {"enabled": True, "settings": {"filament_price": 20}})
    project = new_project(admin)
    add_version(admin, project, "plate.gcode.3mf", _bambu())
    monkeypatch.setattr(Costs, "cost", lambda *_a: 1 / 0)
    path = f"/projects/{project['id']}/prints"
    written = admin.send("POST", path, {"result": "success", "grams": 12})
    assert (written.status_code, written.json()["cost"]) == (201, None)
    assert reload(admin, project)["files"][0]["versions"][0]["cost"] is None
    state = {one["id"]: one["state"] for one in admin.send("GET", "/integrations").json()}
    assert state["cost"]["problem"] == "internal"


def test_a_lost_key_only_loses_what_it_protected(admin: Browser) -> None:
    """The start says it, and the password of an integration has to be typed again."""
    with fake_spoolman() as fake:
        settings = {"address": fake.address, "username": "me", "password": "s3cret"}
        body = {"enabled": True, "settings": settings}
        assert admin.send("PUT", "/integrations/spoolman", body).json()["state"]["problem"] is None
        get_settings().key_path.unlink()
        crypto._key.cache_clear()
        with open_database() as db, structlog.testing.capture_logs() as logs:
            setup.announce(db)
        assert "secret.key is missing" in logs[0]["event"]
        # Signed out, since sessions are recognised with the key.
        assert admin.send("GET", "/me").status_code == 401
        proof = admin.sign_in("owner")
        assert proof.status_code == 200
        fake.logins.clear()
        assert admin.send("POST", "/integrations/spoolman/check").status_code == 200
        assert fake.logins == ["Basic bWU6"], "without the password, and without an error"


# Folders to import, and the library


def test_an_import_that_fails_says_so(admin: Browser, monkeypatch: pytest.MonkeyPatch) -> None:
    """And can be asked again: the folder is still there."""
    waiting = get_settings().library_dir / imports.FOLDER / "lamp"
    waiting.mkdir(parents=True)
    (waiting / "arm.stl").write_bytes(CUBE)

    def ask() -> dict[str, Any]:
        admin.send("POST", "/imports", {"name": "lamp", "title": "Lamp"})
        return _job(admin)

    def full(*_a: object, **_k: object) -> None:
        raise AppError(ErrorCode.DISK_FULL, "full", 507)

    with monkeypatch.context() as broken:
        broken.setattr(imports.files, "adopt", lambda *_a, **_k: 1 / 0)
        assert (ask()["state"], ask()["error"]) == ("failed", "internal")
        broken.setattr(imports.files, "adopt", full)
        assert ask()["error"] == "disk_full"
    assert ask()["state"] == "done"


def test_a_folder_that_goes_away_hides_no_other(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An import removes the originals while the page asks how far it is."""
    root = get_settings().library_dir / imports.FOLDER
    for name in ("lamp", "vase"):
        (root / name).mkdir(parents=True)
        (root / name / "arm.stl").write_bytes(CUBE)
    real = imports._plan
    failure: list[OSError] = [FileNotFoundError(errno.ENOENT, "gone")]

    def plan(folder: Path) -> Any:
        if folder.name == "lamp":
            raise failure[0]
        return real(folder)

    def listed() -> list[str]:
        return [one["name"] for one in admin.send("GET", "/imports").json()]

    monkeypatch.setattr(imports, "_plan", plan)
    assert listed() == ["vase"]
    monkeypatch.setitem(imports._jobs, "lamp", imports.Job(imports.State.RUNNING, done=1, total=1))
    assert listed() == ["lamp", "vase"]
    # A disk that breaks is still told.
    monkeypatch.delitem(imports._jobs, "lamp")
    failure[0] = OSError(errno.EIO, "broken")
    assert admin.send("GET", "/imports").status_code == 503


@pytest.mark.parametrize("read", ["before", "after"])
@pytest.mark.parametrize("stays", [False, True])
def test_an_import_that_ends_during_a_look_is_asked_again(
    admin: Browser, monkeypatch: pytest.MonkeyPatch, read: str, stays: bool
) -> None:
    """The page stops asking once it is over, and would keep what was read halfway."""
    waiting = get_settings().library_dir / imports.FOLDER / "lamp"
    waiting.mkdir(parents=True)
    (waiting / "arm.stl").write_bytes(CUBE)
    if stays:
        (waiting / "base.stl").write_bytes(TALLER)
    job = imports.Job(imports.State.RUNNING, done=1, total=1)
    monkeypatch.setitem(imports._jobs, "lamp", job)
    real = imports._plan

    def end() -> None:
        (waiting / "arm.stl").unlink()
        if not stays:
            waiting.rmdir()
        job.state = imports.State.DONE

    def plan(folder: Path) -> Any:
        if read == "after":
            end()
            return real(folder)
        found = real(folder)
        end()
        return found

    with monkeypatch.context() as during:
        during.setattr(imports, "_plan", plan)
        (seen,) = admin.send("GET", "/imports").json()
        assert seen["job"]["state"] == "running"
    left = admin.send("GET", "/imports").json()
    assert [(one["files"], one["job"]["state"]) for one in left] == (
        [([{"name": "base.stl", "versions": 1}], "done")] if stays else []
    )


def test_a_folder_that_goes_away_once_listed_is_not_shown_empty(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    waiting = get_settings().library_dir / imports.FOLDER / "lamp"
    waiting.mkdir(parents=True)
    monkeypatch.setitem(imports._jobs, "lamp", imports.Job(imports.State.DONE, done=1, total=1))
    real = imports._plain_folder

    def plain(path: Path) -> bool:
        there = real(path)
        path.rmdir()
        return there

    monkeypatch.setattr(imports, "_plain_folder", plain)
    assert admin.send("GET", "/imports").json() == []


def test_an_export_with_holes_is_taken_as_far_as_it_goes(admin: Browser) -> None:
    """People open these folders, and tidy them."""
    waiting = get_settings().library_dir / imports.FOLDER / "lamp"
    (waiting / "arm.stl").mkdir(parents=True)
    (waiting / "arm.stl" / "v001_arm.stl").write_bytes(CUBE)
    known = {"number": 1, "file": "v001_arm.stl"}
    gone = {"number": 2, "file": "v002_arm.stl", "sources": [{"name": "nothing.stl", "number": 1}]}
    manifest = {
        "format": 1,
        "title": "Lamp",
        "files": [
            {"name": "arm.stl", "role": "source", "color": "#zzzzzz", "versions": [known, gone]},
            {"name": "gone.stl", "versions": [known]},
        ],
        "prints": [{"printed_at": "2026-12-01T10:00:00Z", "result": "success", "file": "gone.stl"}],
    }
    (waiting / "_slicebook.json").write_text(json.dumps(manifest), encoding="utf-8")
    admin.send("POST", "/imports", {"name": "lamp", "title": "Lamp"})
    project = admin.send("GET", f"/projects/{_job(admin)['project_id']}").json()
    assert [(one["name"], one["role"], one["color"]) for one in project["files"]] == [
        ("arm.stl", "source", None)
    ]
    assert [one["file_name"] for one in project["prints"]] == ["gone.stl"]
    assert project["prints"][0]["version"] is None


def test_the_library_never_loses_what_is_in_the_way(admin: Browser) -> None:
    """A folder or a file that someone put there by hand is not replaced."""
    project = new_project(admin)
    add_version(admin, project)
    root = get_settings().library_dir
    (root / "mine").mkdir()
    with pytest.raises(AppError):
        library.move((project["folder"],), ("mine",))
    assert folder(project).is_dir()
    # Already done, after an interruption.
    library.move(("nothing",), (project["folder"],))
    (root / "a").write_text("one", encoding="utf-8")
    (root / "b").write_text("two", encoding="utf-8")
    with pytest.raises(AppError):
        library.move_file(("a",), ("b",))
    assert (root / "b").read_text(encoding="utf-8") == "two"
    library.move_file(("nothing",), ("c",))
    library.delete("nothing")


def test_a_trash_that_cannot_be_emptied_is_tried_again(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The share is away: the entry stays, and goes the next day."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    admin.send("DELETE", f"/projects/{project['id']}/files/{file['id']}")

    def away(*_parts: str) -> None:
        raise AppError(ErrorCode.LIBRARY_UNAVAILABLE, "away", 503)

    with open_database() as db:
        entry = db.scalars(select(TrashEntry)).one()
        entry.created_at = entry.created_at.replace(year=2020)
        db.commit()
        with monkeypatch.context() as broken:
            broken.setattr(library, "delete", away)
            trash.purge(db)
        assert db.scalars(select(TrashEntry)).one()
        trash.purge(db)
        assert not list(db.scalars(select(TrashEntry)))


@pytest.mark.parametrize(
    ("number", "code"),
    [(errno.ENOSPC, "disk_full"), (errno.EDQUOT, "disk_full"), (errno.EIO, "library_unavailable")],
)
def test_a_disk_that_fails_is_told_without_a_name(number: int, code: str) -> None:
    """The log says what happened, and not to which file."""
    with structlog.testing.capture_logs() as logs, pytest.raises(AppError) as failure:  # noqa: SIM117
        with disk.reported():
            raise OSError(number, "broken", "/library/a-gift-for-someone.stl")
    assert failure.value.code == code
    assert "gift" not in str(logs)


def test_the_same_upload_twice_adds_one_version(admin: Browser) -> None:
    """A connection cut after the server did its work: the browser asks again."""
    project = new_project(admin)
    body = {"upload_id": upload(admin, project, TALLER), "name": "arm.stl"}
    first = admin.send("POST", f"/projects/{project['id']}/files", body)
    again = admin.send("POST", f"/projects/{project['id']}/files", body)
    assert (first.status_code, again.status_code) == (201, 201)
    assert len(reload(admin, project)["files"][0]["versions"]) == 1


# Processes that open files from anywhere


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such limits")
def test_a_process_that_opens_files_has_little_memory() -> None:
    """A trap takes its own process down, and not the server."""
    script = (
        "from slicebook.metadata import limit\nlimit.apply()\n"
        "try:\n    bytearray(2 * 1024**3)\nexcept MemoryError:\n    print('refused')"
    )
    root = str(Path(main.__file__).resolve().parents[1])
    done = subprocess.run(  # noqa: S603 - our own script
        [sys.executable, "-c", script],
        env={**os.environ, "PYTHONPATH": root},
        capture_output=True,
        text=True,
        check=True,
    )
    assert done.stdout.strip() == "refused"


def test_details_are_read_again_after_a_failure(admin: Browser) -> None:
    """A file that failed says so, and is not shown as waiting for ever."""
    project = new_project(admin)
    add_version(admin, project, "plate.gcode.3mf", _bambu(**{"Metadata/slice_info.config": b"<"}))
    version = _wait_for(
        lambda: reload(admin, project)["files"][0]["versions"][0],
        lambda one: one["analysis"] != Analysis.PENDING,
    )
    assert (version["analysis"], version["details"]) == ("failed", None)
    with open_database() as db:
        assert db.scalars(select(User)).one().username == "owner"
