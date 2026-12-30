"""Copies of the database made before an update changes it.

They are only there to undo an update that went wrong. Files, photos and pictures are not in the
database, so a copy is small, and it is compressed. Their number, their age and the room they may
take are bounded: an update must never fill the disk of someone. Those of every day are made by
services/backups.py.
"""

import gzip
import re
import shutil
import sqlite3
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from slicebook.core.logging import get_logger

logger = get_logger(__name__)

KEPT = 3
LIFE = timedelta(days=30)
# All of them together. The last one always stays, whatever its size.
ROOM = 200 * 1024 * 1024
# Left free on the disk, once the copy is made.
_RESERVE = 200 * 1024 * 1024
# The browsers that are signed in, and the one-time links.
_KEYS = {"sessions", "account_links"}
_TABLES = "SELECT name FROM sqlite_master WHERE type = 'table'"
_NAME = re.compile(r"^slicebook-\d{8}-\d{6}-[\w]+\.db\.gz$")


def make(database: Path, folder: Path, revision: str) -> Path | None:
    """Copy the database as it is before leaving ``revision``.

    Without enough room there is no copy, and the update goes on: it is a single transaction, which
    changes nothing when it fails.
    """
    try:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        for left in folder.glob("*.part"):
            left.unlink()
        # The copy, then the same one compressed next to it.
        if shutil.disk_usage(folder).free < 2 * weigh(database) + _RESERVE:
            logger.warning("no copy of the database before the update", reason="disk almost full")
            return None
        path = _write(database, folder, revision)
        purge(folder)
    except (OSError, sqlite3.Error) as exc:
        logger.warning("no copy of the database before the update", reason=type(exc).__name__)
        return None
    logger.info("database copied before the update", revision=revision)
    return path


def weigh(database: Path) -> int:
    """How much room a database takes, with its journal."""
    return sum(path.stat().st_size for path in database.parent.glob(f"{database.name}*"))


def snapshot(database: Path, target: Path) -> None:
    """A whole copy at one point, with what is still in the journal, while others write.

    But for what lets a browser in: put back, it would open the door again to who was sent away.
    """
    connection = sqlite3.connect(database)
    try:
        connection.execute("VACUUM INTO ?", (str(target),))
    finally:
        connection.close()
    copy = sqlite3.connect(target)
    try:
        with copy:
            for table in _KEYS & {name for (name,) in copy.execute(_TABLES)}:
                copy.execute(f"DELETE FROM {table}")  # noqa: S608 - one of the names below
    finally:
        copy.close()


def _write(database: Path, folder: Path, revision: str) -> Path:
    now = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    path = folder / f"slicebook-{now}-{revision}.db.gz"
    plain, packed = folder / "plain.part", folder / "packed.part"
    try:
        snapshot(database, plain)
        # It holds accounts: nobody else on the host may read it.
        packed.touch(mode=0o600)
        with plain.open("rb") as source, gzip.open(packed, "wb", compresslevel=6) as target:
            shutil.copyfileobj(source, target)
        packed.replace(path)
    finally:
        plain.unlink(missing_ok=True)
        packed.unlink(missing_ok=True)
    return path


def purge(folder: Path) -> None:
    """Delete the copies that are too many, too old or too large. Runs every day."""
    if not folder.is_dir():
        return
    oldest = time.time() - LIFE.total_seconds()
    copies = sorted((one for one in folder.iterdir() if _NAME.match(one.name)), reverse=True)
    total = 0
    for rank, copy in enumerate(copies):
        about = copy.stat()
        total += about.st_size
        # The last one also goes with time: it holds accounts that may be deleted since.
        if about.st_mtime < oldest or rank >= KEPT or (rank and total > ROOM):
            copy.unlink(missing_ok=True)
