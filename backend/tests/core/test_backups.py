"""Copies of the database made before an update."""

import gzip
import os
import shutil
import sqlite3
import time
from collections import namedtuple
from pathlib import Path

import pytest
from alembic import command

from slicebook.core import backups
from slicebook.core.config import get_settings
from slicebook.core.database import alembic_config, get_engine, upgrade_database

_Usage = namedtuple("_Usage", "total used free")


def _copies() -> list[Path]:
    folder = get_settings().backups_dir
    return sorted(folder.iterdir()) if folder.exists() else []


def _old_database(revision: str = "0007") -> None:
    get_settings().data_dir.mkdir(parents=True, exist_ok=True)
    command.upgrade(alembic_config(), revision)


def test_an_update_starts_with_a_copy(tmp_path: Path) -> None:
    """The copy holds everything, also what is still in the journal of the database."""
    _old_database()
    with get_engine().connect() as connection:
        connection.exec_driver_sql(
            "INSERT INTO settings (id, key, value, created_at, updated_at)"
            " VALUES ('1', 'kept', '1', '2026-12-22', '2026-12-22')"
        )
        connection.commit()
    upgrade_database()
    (copy,) = _copies()
    assert copy.name.endswith("-0007.db.gz")
    restored = tmp_path / "restored.db"
    restored.write_bytes(gzip.decompress(copy.read_bytes()))
    connection = sqlite3.connect(restored)
    assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == ("0007",)
    assert connection.execute("SELECT key FROM settings").fetchall() == [("kept",)]
    connection.close()


def test_a_start_without_an_update_copies_nothing() -> None:
    """Neither the first start, nor the next ones."""
    upgrade_database()
    upgrade_database()
    assert _copies() == []


def test_copies_never_fill_the_disk(monkeypatch: pytest.MonkeyPatch) -> None:
    """The update goes on without one."""
    _old_database()
    monkeypatch.setattr(shutil, "disk_usage", lambda _path: _Usage(10**9, 10**9, 10**8))
    upgrade_database()
    assert _copies() == []


def test_an_update_goes_on_when_the_copy_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """Nothing half written stays on the disk."""
    _old_database()

    def fail(*_args: object, **_options: object) -> None:
        raise OSError("broken disk")

    monkeypatch.setattr(shutil, "copyfileobj", fail)
    upgrade_database()
    assert _copies() == []


def _pretend(name: str, size: int = 10, days: int = 0) -> Path:
    folder = get_settings().backups_dir
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_bytes(b"x" * size)
    then = time.time() - days * 86400
    os.utime(path, (then, then))
    return path


def test_only_the_last_copies_stay() -> None:
    """Three at most, for thirty days, and nothing that someone put there."""
    names = [f"slicebook-2026120{day}-080000-000{day}.db.gz" for day in range(1, 6)]
    for name in names:
        _pretend(name)
    mine = _pretend("before-moving-house.db")
    backups.purge(get_settings().backups_dir)
    assert _copies() == [mine, *(mine.parent / name for name in names[2:])]
    _pretend(names[-1], days=31)
    backups.purge(get_settings().backups_dir)
    assert names[-1] not in [copy.name for copy in _copies()]


def test_large_copies_leave_only_the_last_one(monkeypatch: pytest.MonkeyPatch) -> None:
    """All of them together have a limit, which the last one may exceed."""
    monkeypatch.setattr(backups, "ROOM", 100)
    for day in (1, 2, 3):
        _pretend(f"slicebook-2026120{day}-080000-0007.db.gz", size=90)
    backups.purge(get_settings().backups_dir)
    assert [copy.name for copy in _copies()] == ["slicebook-20261203-080000-0007.db.gz"]


def test_what_an_interruption_left_behind_goes() -> None:
    """A copy cut by a power failure takes room for nothing."""
    _old_database()
    folder = get_settings().backups_dir
    folder.mkdir()
    (folder / "2026-12-22.db.part").write_bytes(b"half")
    upgrade_database()
    (copy,) = _copies()
    assert copy.name.endswith(".db.gz")
