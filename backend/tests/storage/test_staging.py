"""Uploads that stop, and disks that fill up."""

import os
import shutil
import time
import uuid
from collections import namedtuple

import pytest
from conftest import Browser
from fastapi.testclient import TestClient
from library import CUBE, new_project, upload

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
