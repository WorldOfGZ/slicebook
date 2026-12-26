"""The room that projects take, and what is left on the disks."""

import errno
import os
import shutil
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

import pytest
from conftest import Browser
from library import (
    CUBE,
    TALLER,
    add_version,
    folder,
    new_project,
    picture,
    refused,
    reload,
    send_piece,
    upload,
)
from sqlalchemy import select, update

from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.core.errors import AppError
from slicebook.models import FileVersion, Photo
from slicebook.services import photos
from slicebook.storage import disk, pictures, previews

GB = 10**9
MANUAL = b"%PDF-1.7 how to put it together"


class _Usage(NamedTuple):
    total: int
    used: int
    free: int


def _add_photo(browser: Browser, project: dict[str, Any]) -> dict[str, Any]:
    body = {"upload_id": upload(browser, project, picture())}
    answer = browser.send("POST", f"/projects/{project['id']}/photos", body)
    assert answer.status_code == 201, answer.text
    return answer.json()


def _photo_file(project: dict[str, Any]) -> Path:
    return folder(project) / "_attachments" / "photo.jpg"


def _sizes(browser: Browser, project: dict[str, Any]) -> dict[str, int]:
    return reload(browser, project)["size"]


def _forget_photos() -> None:
    """As after the update from a version that did not keep their size."""
    with open_database() as db:
        db.execute(update(Photo).values(size=None))
        db.commit()


def test_a_project_counts_all_it_holds(admin: Browser) -> None:
    """The documents that go with it too, and what was drawn from its files."""
    project = new_project(admin)
    nothing = dict.fromkeys(
        ("total", "files", "documents", "other_versions", "photos", "notes", "pictures"), 0
    )
    assert _sizes(admin, project) == nothing
    assert admin.send("GET", "/projects/sizes").json() == {}

    add_version(admin, project)
    file = add_version(admin, project, content=TALLER).json()
    add_version(admin, project, "manual.pdf", MANUAL)
    photo = _add_photo(admin, project)
    base = f"/projects/{project['id']}"
    admin.send("POST", f"{base}/notes", {"title": "Glue", "content": "Colle à bois"})
    # Its small copy is made when someone looks at it.
    admin.send_raw(f"{base}/photos/{photo['id']}/preview")
    small = previews.path(uuid.UUID(photo["id"])).stat().st_size
    assert small > 0
    # Of an older version too.
    with open_database() as db:
        for version_id in db.scalars(select(FileVersion.id)):
            (pictures.prepare(version_id) / "object.webp").write_bytes(b"12345")

    found = _sizes(admin, project)
    assert found == {
        "files": len(TALLER),
        "documents": len(MANUAL),
        "other_versions": len(CUBE),
        "photos": _photo_file(project).stat().st_size,
        "notes": len("Colle à bois".encode()),
        "pictures": small + 3 * 5,
        "total": sum(value for key, value in found.items() if key != "total"),
    }
    assert admin.send("GET", "/projects/sizes").json() == {project["id"]: found["total"]}

    # The version that someone chose stands for the file, and the last one is then another one.
    admin.send("PUT", f"{base}/files/{file['id']}/good", {"number": 1})
    after = _sizes(admin, project)
    assert (after["files"], after["other_versions"]) == (len(CUBE), len(TALLER))
    assert after["total"] == found["total"]


def test_the_size_of_old_notes_is_not_told(admin: Browser, invite: Callable[..., Browser]) -> None:
    """What was taken out of a note is for editors only: a total must not give it away."""
    project = new_project(admin)
    base = f"/projects/{project['id']}"
    note = admin.send("POST", f"{base}/notes", {"title": "Door", "content": "The code is 1234"})
    body = {"title": "Door", "content": "Ask me", "revision": note.json()["revision"]}
    admin.send("PUT", f"{base}/notes/{note.json()['id']}", body)
    invite("bob")
    admin.send("PUT", f"{base}/members", {"username": "bob", "role": "viewer"})
    assert _sizes(admin, project)["notes"] == len("Ask me")


def test_only_the_projects_that_one_sees(admin: Browser, invite: Callable[..., Browser]) -> None:
    """A stranger does not learn that there is something."""
    mine, shared = new_project(admin), new_project(admin, "Shared")
    for project in (mine, shared):
        add_version(admin, project)
    bob = invite("bob")
    assert bob.send("GET", "/projects/sizes").json() == {}
    path = f"/projects/{shared['id']}/members"
    admin.send("PUT", path, {"username": "bob", "role": "viewer"})
    assert list(bob.send("GET", "/projects/sizes").json()) == [shared["id"]]


def test_photos_of_before_are_weighed(admin: Browser) -> None:
    """In the background, and later when the library does not answer."""
    project = new_project(admin)
    _add_photo(admin, project)
    size = _photo_file(project).stat().st_size
    changed = reload(admin, project)["updated_at"]
    _forget_photos()
    assert _sizes(admin, project)["photos"] == 0
    with refused("photo.jpg"), open_database() as db, pytest.raises(AppError):
        photos.weigh(db)
    with open_database() as db:
        before = db.scalars(select(Photo.updated_at)).one()
        photos.weigh(db)
        # Nothing is left to look at.
        photos.weigh(db)
        assert db.scalars(select(Photo.updated_at)).one() == before
    assert _sizes(admin, project)["photos"] == size
    assert reload(admin, project)["updated_at"] == changed

    # One that was deleted by hand does not stop the others.
    _forget_photos()
    _photo_file(project).unlink()
    with open_database() as db:
        photos.weigh(db)
    assert _sizes(admin, project)["photos"] == 0


def test_a_photo_weighs_in_the_trash(admin: Browser) -> None:
    """It takes the same room there, and no more in its project."""
    project = new_project(admin)
    photo = _add_photo(admin, project)
    size = _photo_file(project).stat().st_size
    admin.send("DELETE", f"/projects/{project['id']}/photos/{photo['id']}")
    [entry] = admin.send("GET", "/trash").json()
    assert entry["size"] == size
    assert _sizes(admin, project)["total"] == 0
    admin.send("POST", f"/trash/{entry['id']}/restore")
    assert _sizes(admin, project)["photos"] == size


def test_the_disks_say_what_is_left(admin: Browser, monkeypatch: pytest.MonkeyPatch) -> None:
    """What is in the trash, or without a project, takes room as well."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    add_version(admin, project, content=TALLER)
    admin.send("DELETE", f"/projects/{project['id']}/files/{file['id']}/versions/1")
    sent = admin.send("POST", "/waiting/uploads", {"size": len(CUBE)}).json()["id"]
    send_piece(admin, f"/waiting/uploads/{sent}", 0, CUBE)
    kept = admin.send("POST", "/waiting", {"upload_id": sent, "name": "later.stl"})
    assert kept.status_code == 201, kept.text

    monkeypatch.setattr(shutil, "disk_usage", lambda _: _Usage(1000 * GB, 400 * GB, 600 * GB))
    found = admin.send("GET", "/settings/storage").json()
    assert found["library"] == {
        "used": 2 * len(CUBE) + len(TALLER),
        "free": 600 * GB,
        "total": 1000 * GB,
        "low": False,
    }
    assert found["same_disk"] is True
    # The database is there at least.
    assert found["data"]["used"] >= get_settings().database_path.stat().st_size


@pytest.mark.parametrize(
    ("free", "total", "low"),
    [(9, 100, False), (4.9, 100, True), (0.7, 8, True), (1, 8, False), (6, 4000, False)],
)
def test_a_disk_that_fills_up(
    monkeypatch: pytest.MonkeyPatch, free: float, total: float, *, low: bool
) -> None:
    """A tenth of a small disk, and 5 GB of a large one."""
    usage = _Usage(int(total * GB), 0, int(free * GB))
    monkeypatch.setattr(shutil, "disk_usage", lambda _: usage)
    room = disk.room(get_settings().data_dir.parent)
    assert room is not None
    assert room.low is low


def test_a_library_that_is_away_has_no_room(admin: Browser) -> None:
    """Without the share, its folder is empty and on another disk, whose room says nothing."""
    project = new_project(admin)
    add_version(admin, project)
    root = get_settings().library_dir
    root.rename(root.with_name("away"))
    root.mkdir()
    found = admin.send("GET", "/settings/storage").json()
    assert found["library"] == {"used": len(CUBE), "free": None, "total": None, "low": False}
    assert found["same_disk"] is False
    assert found["data"]["free"] > 0
    root.rmdir()
    assert disk.room(root) is None


def test_the_room_of_the_disks_is_for_administrators(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """It says something of the machine, and of the projects of the others."""
    assert admin.send("GET", "/settings/storage").status_code == 200
    assert invite("bob").send("GET", "/settings/storage").status_code == 403


def test_a_folder_that_refuses_is_left_out(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The root of a disk may hold a folder that only the system reads."""
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "one").write_bytes(b"12345")
    (tmp_path / "lost+found").mkdir()
    listing = os.scandir

    def scandir(path: Any) -> Any:
        if Path(path).name == "lost+found":
            raise PermissionError(errno.EACCES, "refused")
        return listing(path)

    monkeypatch.setattr(os, "scandir", scandir)
    assert disk.used(tmp_path) == 5
    assert disk.used(tmp_path / "gone") == 0
