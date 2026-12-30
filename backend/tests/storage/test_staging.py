"""Uploads that stop, and disks that fill up."""

import os
import shutil
import time
import uuid
from collections import namedtuple

import pytest
from conftest import Browser
from fastapi.testclient import TestClient
from library import CUBE, TALLER, add_version, new_project, send_piece, upload

from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.main import create_app
from slicebook.services import upkeep

Usage = namedtuple("Usage", "total used free")


def test_a_full_disk_is_known_before_sending(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The database needs some room too."""
    project = new_project(admin)
    monkeypatch.setattr(shutil, "disk_usage", lambda _path: Usage(1, 1, 50 * 1024 * 1024))
    answer = admin.send("POST", f"/projects/{project['id']}/uploads", {"size": 10})
    assert (answer.status_code, answer.json()["code"]) == (507, "disk_full")


def test_forgotten_uploads_are_deleted(admin: Browser) -> None:
    """After a day without a new piece, or with their project."""
    project = new_project(admin)
    old, recent = upload(admin, project, CUBE), upload(admin, project, CUBE)
    two_days_ago = time.time() - 2 * 24 * 3600
    os.utime(get_settings().uploads_dir / uuid.UUID(old).hex, (two_days_ago, two_days_ago))
    with open_database() as db:
        upkeep.run(db)
    base = f"/projects/{project['id']}/uploads"
    assert admin.send("GET", f"{base}/{old}").status_code == 404
    assert admin.send("GET", f"{base}/{recent}").status_code == 200


def test_copies_cut_short_are_deleted_at_startup(admin: Browser) -> None:
    """The upload they come from is still there."""
    new_project(admin)
    left = get_settings().library_dir / ".incoming" / "half"
    left.write_bytes(b"half")
    with TestClient(create_app()):
        assert not left.exists()


_RESERVE = 100 * 1024 * 1024


def _leave(monkeypatch: pytest.MonkeyPatch, free: int) -> None:
    monkeypatch.setattr(shutil, "disk_usage", lambda _path: Usage(10**12, 0, _RESERVE + free))


def test_uploads_together_leave_room_for_the_database(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each of them had enough when it was announced. What has no room is sent again later."""
    project = new_project(admin)
    base = f"/projects/{project['id']}/uploads"
    # On one disk, a file is there twice while it is copied to its project.
    _leave(monkeypatch, 2 * len(CUBE))
    first, second = (
        admin.send("POST", base, {"size": len(CUBE)}).json()["id"] for _file in range(2)
    )
    assert send_piece(admin, f"{base}/{first}", 0, CUBE).status_code == 200
    _leave(monkeypatch, len(CUBE) - 1)
    refused = send_piece(admin, f"{base}/{second}", 0, CUBE)
    assert (refused.status_code, refused.json()["code"]) == (507, "disk_full")
    assert admin.send("GET", f"{base}/{second}").json()["received"] == 0
    assert admin.send("POST", base, {"size": len(CUBE)}).status_code == 507
    _leave(monkeypatch, len(CUBE))
    assert send_piece(admin, f"{base}/{second}", 0, CUBE).status_code == 200


def test_a_copy_inside_the_library_leaves_room_too(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Restoring a version sends nothing, and writes as much."""
    project = new_project(admin)
    file = add_version(admin, project).json()["id"]
    add_version(admin, project, content=TALLER)
    path = f"/projects/{project['id']}/files/{file}/versions/1/restore"
    _leave(monkeypatch, len(CUBE) - 1)
    answer = admin.send("POST", path)
    assert (answer.status_code, answer.json()["code"]) == (507, "disk_full")
    assert list((get_settings().library_dir / ".incoming").iterdir()) == []
    _leave(monkeypatch, len(CUBE))
    assert admin.send("POST", path).status_code == 201
