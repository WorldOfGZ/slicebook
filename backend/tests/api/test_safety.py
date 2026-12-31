"""The copies of the database, and the check of the library."""

import io
import sqlite3
import subprocess
import sys
import tarfile
import threading
import time
from collections import namedtuple
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from conftest import PASSWORD, Browser
from library import CUBE, TALLER, add_version, folder, new_project, picture, refused, upload
from sqlalchemy import select

from slicebook.__main__ import main
from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.core.errors import AppError
from slicebook.main import create_app
from slicebook.models import WebSession
from slicebook.services import backups, checkup
from slicebook.storage import disk

_Usage = namedtuple("_Usage", "total used free")


def _copies() -> list[Path]:
    return sorted(backups.folder().glob("*"))


def _daily() -> None:
    with open_database() as db:
        backups.make_daily(db)


def _later(monkeypatch: pytest.MonkeyPatch, **time_passed: float) -> None:
    now = backups.utc_now()
    monkeypatch.setattr(backups, "utc_now", lambda: now + timedelta(**time_passed))


def _photo(admin: Browser, project: dict[str, Any]) -> dict[str, Any]:
    body = {"upload_id": upload(admin, project, picture())}
    answer = admin.send("POST", f"/projects/{project['id']}/photos", body)
    assert answer.status_code == 201, answer.text
    return answer.json()


def _check(admin: Browser) -> dict[str, Any]:
    """Ask for a check, and wait for its result."""
    assert admin.send("POST", "/library/check").status_code == 202
    for _ in range(400):
        now = admin.send("GET", "/library/check").json()
        if now["running"] is None:
            return now
        time.sleep(0.02)
    raise AssertionError("never over")


def test_a_copy_brings_everything_back(
    admin: Browser, browser: Callable[..., Browser], tmp_path: Path
) -> None:
    """The database and its key, while people work: enough to start again with the library."""
    new_project(admin)
    answer = admin.send("POST", "/backups")
    assert answer.status_code == 201, answer.text
    (copy,) = answer.json()["copies"]
    assert (answer.json()["daily"], answer.json()["problem"]) == (True, None)
    path = backups.folder() / copy["name"]
    assert copy["size"] == path.stat().st_size
    with tarfile.open(path) as archive:
        assert archive.getnames() == ["slicebook.db", "secret.key"]
        assert {entry.mode for entry in archive} == {0o600}
        archive.extractall(tmp_path / "restored", filter="data")
    key = (tmp_path / "restored" / "secret.key").read_bytes()
    assert key == get_settings().key_path.read_bytes()
    connection = sqlite3.connect(tmp_path / "restored" / "slicebook.db")
    assert connection.execute("SELECT title FROM projects").fetchall() == [("Desk lamp",)]
    connection.close()


def test_one_copy_a_day(admin: Browser, monkeypatch: pytest.MonkeyPatch) -> None:
    """Once there is something to copy, and only if someone wants it."""
    _daily()
    _daily()
    assert len(_copies()) == 1
    _later(monkeypatch, hours=25)
    settings = admin.send("GET", "/settings").json()["settings"]
    admin.send("PUT", "/settings", {**settings, "daily_copy": False})
    _daily()
    assert len(_copies()) == 1
    assert admin.send("GET", "/backups").json()["daily"] is False
    admin.send("PUT", "/settings", {**settings, "daily_copy": True})
    _daily()
    assert len(_copies()) == 2


def test_old_copies_go_once_nobody_wants_new_ones(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """None takes their place any more, and they hold accounts that may be deleted since."""
    place = backups.folder()
    place.mkdir(parents=True)
    now = backups.utc_now()
    old, recent = ((now - timedelta(days=days)).strftime(backups._FORMAT) for days in (31, 29))
    for name in (old, recent, "mine.tar.gz"):
        (place / name).write_bytes(b"x")
    # While there is one every day, the last seven stay, whatever their age.
    _daily()
    assert {old, recent} < {copy.name for copy in _copies()}
    settings = admin.send("GET", "/settings").json()["settings"]
    admin.send("PUT", "/settings", {**settings, "daily_copy": False})
    _daily()
    left = {copy.name for copy in _copies()}
    assert old not in left
    assert {recent, "mine.tar.gz"} < left
    _later(monkeypatch, days=40)
    _daily()
    assert [copy.name for copy in _copies()] == ["mine.tar.gz"]


def test_a_new_instance_has_nothing_to_copy(client: object) -> None:
    """Not before its first account."""
    _daily()
    assert _copies() == []


def test_the_application_makes_it_by_itself(admin: Browser) -> None:
    """At its start, when there is none of the day."""
    with Browser(create_app()).http:
        for _ in range(200):
            if _copies():
                break
            time.sleep(0.02)
    (copy,) = _copies()
    assert copy.name.endswith(".tar.gz")


def test_the_last_seven_stay(admin: Browser) -> None:
    """And nothing that someone put there. What an interruption left goes."""
    place = backups.folder()
    place.mkdir(parents=True)
    for day in range(1, 9):
        (place / f"slicebook-2026120{day}-080000.tar.gz").write_bytes(b"x")
    (place / "mine.tar.gz").write_bytes(b"x")
    (place / "plain.part").write_bytes(b"half")
    kept = admin.send("POST", "/backups").json()["copies"]
    assert len(kept) == 7
    assert kept[-1]["name"] == "slicebook-20261203-080000.tar.gz"
    assert len(_copies()) == 8
    assert (place / "mine.tar.gz").exists()


def test_a_copy_that_fails_says_why(admin: Browser, monkeypatch: pytest.MonkeyPatch) -> None:
    """In the settings too: nobody asks for the one of every day."""
    with monkeypatch.context() as patch:
        patch.setattr(disk.shutil, "disk_usage", lambda _path: _Usage(10**9, 10**9, 10**6))
        answer = admin.send("POST", "/backups")
        assert (answer.status_code, answer.json()["code"]) == (507, "disk_full")
        with pytest.raises(AppError):
            _daily()
    assert admin.send("GET", "/backups").json()["problem"] == "disk_full"

    def refuse(*_args: object) -> None:
        raise sqlite3.DatabaseError("malformed")

    with monkeypatch.context() as patch:
        patch.setattr(backups.backups, "snapshot", refuse)
        answer = admin.send("POST", "/backups")
        assert (answer.status_code, answer.json()["code"]) == (503, "copy_failed")
    assert _copies() == []
    assert admin.send("POST", "/backups").json()["problem"] is None


def _download(browser: Browser, name: str) -> Any:
    return browser.http.post(f"/api/v1/backups/{name}/download")


def test_a_copy_is_taken_elsewhere(admin: Browser) -> None:
    """The one that is on the disk, whole. The activity says who took it, and which."""
    (copy,) = admin.send("POST", "/backups").json()["copies"]
    answer = _download(admin, copy["name"])
    assert answer.status_code == 200, answer.text
    assert answer.content == (backups.folder() / copy["name"]).read_bytes()
    with tarfile.open(fileobj=io.BytesIO(answer.content)) as archive:
        assert archive.getnames() == ["slicebook.db", "secret.key"]
    assert answer.headers["Content-Type"] == "application/gzip"
    assert answer.headers["Content-Disposition"] == f'attachment; filename="{copy["name"]}"'
    assert answer.headers["Cache-Control"] == "no-store"
    last = admin.send("GET", "/activity").json()[0]
    told = ("backup_downloaded", "owner", copy["name"])
    assert (last["action"], last["actor"], last["detail"]) == told


def test_only_a_copy_is_given(admin: Browser) -> None:
    """The name comes from the request, and the key is two folders away."""
    admin.send("POST", "/backups")
    (backups.folder() / "mine.tar.gz").write_bytes(b"x")
    for name in ("slicebook-20261203-080000.tar.gz", "mine.tar.gz", "..%2F..%2Fsecret.key", ".."):
        assert _download(admin, name).status_code == 404, name
    actions = [one["action"] for one in admin.send("GET", "/activity").json()]
    assert "backup_downloaded" not in actions


def test_a_browser_left_open_gives_no_copy(
    admin: Browser, browser: Callable[..., Browser], invite: Callable[..., Browser]
) -> None:
    """It holds the accounts and their key. A stolen token does not open it either."""
    (copy,) = admin.send("POST", "/backups").json()["copies"]
    member = invite("member")
    refused_member = _download(member, copy["name"])
    assert (refused_member.status_code, refused_member.json()["code"]) == (403, "forbidden")
    body = {"name": "Script", "scope": "admin", "days": 1}
    token = admin.send("POST", "/me/tokens", body).json()["secret"]
    script = browser(headers={"Authorization": f"Bearer {token}"})
    assert script.send("GET", "/backups").status_code == 200
    assert _download(script, copy["name"]).json()["code"] == "forbidden"

    with open_database() as db:
        for session in db.scalars(select(WebSession)):
            session.confirmed_at -= timedelta(minutes=16)
        db.commit()
    assert _download(admin, copy["name"]).json()["code"] == "confirm_password"
    assert admin.send("POST", "/me/confirm", {"password": PASSWORD}).status_code == 204
    assert _download(admin, copy["name"]).status_code == 200
    # Another site can make a browser send its cookie, and nothing more.
    del admin.http.headers["X-CSRF-Token"]
    assert _download(admin, copy["name"]).json()["code"] == "csrf_failed"


def test_only_administrators_see_them(admin: Browser, invite: Callable[..., Browser]) -> None:
    """The paths of the library hold the names of everything."""
    member = invite("member")
    for method, path in (
        ("GET", "/backups"),
        ("POST", "/backups"),
        ("GET", "/library/check"),
        ("POST", "/library/check"),
        ("DELETE", "/library/check"),
        ("GET", "/library/losses"),
        ("POST", "/library/losses"),
        ("DELETE", "/library/losses"),
    ):
        assert member.send(method, path).status_code == 403


def test_a_library_that_is_intact(admin: Browser) -> None:
    """Nothing to say but when, and how many files. An empty one too."""
    assert admin.send("GET", "/library/check").json() == {
        "running": None,
        "last": None,
        "problem": None,
    }
    assert _check(admin)["last"]["files"] == 0
    project = new_project(admin)
    add_version(admin, project)
    add_version(admin, project, content=TALLER)
    _photo(admin, project)
    last = _check(admin)["last"]
    assert (last["files"], last["damaged"]) == (3, [])


def test_what_is_missing_or_changed(
    admin: Browser, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """With where it was, so that someone can put it back. What is deleted since is forgotten."""
    project = new_project(admin)
    arm = add_version(admin, project, "arm.stl").json()
    for name in ("base.stl", "cover.stl", "disk.stl"):
        add_version(admin, project, name)
    photo = _photo(admin, project)
    place = folder(project)
    (place / "arm.stl" / "v001_arm.stl").unlink()
    (place / "base.stl" / "v001_base.stl").write_bytes(CUBE + b"longer")
    # The same size: only its content tells.
    (place / "cover.stl" / "v001_cover.stl").write_bytes(CUBE.replace(b"cube", b"cub3"))
    next((place / "_attachments").iterdir()).unlink()
    opened = Path.open

    def refuse(path: Path, *args: Any, **options: Any) -> Any:
        if path.name == "v001_disk.stl":
            raise OSError(5, "the disk is dying")
        return opened(path, *args, **options)

    monkeypatch.setattr(Path, "open", refuse)
    found = _check(admin)
    assert found["problem"] is None
    damaged = {one["path"]: one for one in found["last"]["damaged"]}
    assert {path: one["trouble"] for path, one in damaged.items()} == {
        "desk-lamp/arm.stl/v001_arm.stl": "missing",
        "desk-lamp/base.stl/v001_base.stl": "changed",
        "desk-lamp/cover.stl/v001_cover.stl": "changed",
        "desk-lamp/disk.stl/v001_disk.stl": "unreadable",
        next(path for path in damaged if "_attachments" in path): "missing",
    }
    assert damaged["desk-lamp/arm.stl/v001_arm.stl"] == {
        "trouble": "missing",
        "project_id": project["id"],
        "project": "Desk lamp",
        "path": "desk-lamp/arm.stl/v001_arm.stl",
        "file_id": arm["id"],
        "number": 1,
    }

    capsys.readouterr()
    with pytest.raises(SystemExit) as over:
        main(["check-library"])
    told = str(over.value).splitlines()
    assert "missing: desk-lamp/arm.stl/v001_arm.stl" in told
    assert told[-1] == "Files read: 5. Problems: 5."

    admin.send("DELETE", f"/projects/{project['id']}/photos/{photo['id']}")
    admin.send("DELETE", f"/projects/{project['id']}/files/{arm['id']}")
    left = admin.send("GET", "/library/check").json()["last"]["damaged"]
    assert len(left) == 3


def test_a_file_that_is_refused_is_not_missing(admin: Browser) -> None:
    """Someone would look for it, when only its access rights have to change."""
    add_version(admin, new_project(admin))
    with refused("v001_bracket.stl"):
        damaged = _check(admin)["last"]["damaged"]
    assert [one["trouble"] for one in damaged] == ["unreadable"]


def test_a_share_that_went_away_is_not_a_library_that_lost_everything(admin: Browser) -> None:
    """Its files are not missing: the check says that it cannot reach them."""
    add_version(admin, new_project(admin))
    root = get_settings().library_dir
    root.rename(root.with_name("away"))
    root.mkdir()
    found = _check(admin)
    assert (found["problem"], found["last"]) == ("library_unavailable", None)
    with pytest.raises(SystemExit, match="cannot be read"):
        main(["check-library"])


def test_a_check_can_be_stopped(admin: Browser, monkeypatch: pytest.MonkeyPatch) -> None:
    """The one before still counts. Asking twice starts one."""
    project = new_project(admin)
    add_version(admin, project)
    before = _check(admin)["last"]
    add_version(admin, project, content=TALLER)
    reading, go_on = threading.Event(), threading.Event()
    same = checkup._same

    def slow(*args: Any) -> bool:
        reading.set()
        go_on.wait(5)
        return same(*args)

    monkeypatch.setattr(checkup, "_same", slow)
    first = admin.send("POST", "/library/check").json()["running"]
    assert reading.wait(5)
    second = admin.send("POST", "/library/check").json()["running"]
    assert second["started_at"] == first["started_at"]
    assert (second["files"], second["total_files"]) == (0, 2)
    assert second["total_size"] == len(CUBE) + len(TALLER)
    threading.Timer(0.1, go_on.set).start()
    stopped = admin.send("DELETE", "/library/check").json()
    assert stopped == {"running": None, "last": before, "problem": None}
    # Nothing to stop any more.
    assert admin.send("DELETE", "/library/check").status_code == 200


def test_a_file_that_moves_during_the_check_is_not_missing(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Someone may rename it, or delete it, at that very moment."""
    project = new_project(admin)
    arm = add_version(admin, project, "arm.stl").json()
    base = add_version(admin, project, "base.stl").json()
    where, asked = checkup._where, set[Any]()

    def late(db: Any, one: Any) -> Any:
        place = where(db, one)
        if one not in asked:
            asked.add(one)
            path = f"/projects/{project['id']}/files"
            if place and place.file_id == checkup.uuid.UUID(arm["id"]):
                admin.send("PATCH", f"{path}/{arm['id']}", {"name": "arm left.stl"})
            else:
                admin.send("DELETE", f"{path}/{base['id']}")
        return place

    monkeypatch.setattr(checkup, "_where", late)
    assert _check(admin)["last"]["damaged"] == []


def test_a_check_that_fails_says_so(admin: Browser, monkeypatch: pytest.MonkeyPatch) -> None:
    """A mistake of ours must not look like a library that is fine."""

    def fail(*_args: object) -> None:
        raise RuntimeError

    monkeypatch.setattr(checkup, "_keep", fail)
    found = _check(admin)
    assert (found["problem"], found["last"]) == ("internal", None)


def test_a_result_that_makes_no_sense_is_none(admin: Browser) -> None:
    """Written by another version, for example."""
    _check(admin)
    with open_database() as db:
        row = db.query(checkup.Setting).filter_by(key="library_check").one()
        row.value = {"files": "many"}
        db.commit()
    assert admin.send("GET", "/library/check").json()["last"] is None


def test_the_same_from_a_command(admin: Browser, capsys: pytest.CaptureFixture[str]) -> None:
    """For a script that takes the copies elsewhere: the path, and nothing else."""
    add_version(admin, new_project(admin))
    capsys.readouterr()
    main(["backup"])
    path = Path(capsys.readouterr().out.strip().splitlines()[-1])
    assert path.is_file()
    main(["check-library"])
    assert "Files read: 1. All of them are as they were." in capsys.readouterr().out


def test_a_script_gets_the_path_and_nothing_else(admin: Browser) -> None:
    """Its own process, as on a server: what is logged must not end up in the path."""
    add_version(admin, new_project(admin))
    done = subprocess.run(
        [sys.executable, "-m", "slicebook", "backup"], capture_output=True, text=True, check=True
    )
    assert [Path(line) for line in done.stdout.splitlines()] == _copies()
    assert "database copied" in done.stderr


def test_a_command_that_cannot_copy_says_why(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """And does not end as if it had."""
    monkeypatch.setattr(disk.shutil, "disk_usage", lambda _path: _Usage(10**9, 10**9, 10**6))
    with pytest.raises(SystemExit, match="Not enough room"):
        main(["backup"])
