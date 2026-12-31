"""A copy of the database and of its key, made every day while people work (docs/adr/0037).

Copying the folder of a database in use may give a damaged one. This copy is always whole: it is
what people take elsewhere, with the library. It does not hold the files, which never change once
they are there, nor what Slicebook can make again.
"""

import sqlite3
import tarfile
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Lock

from sqlalchemy.orm import Session

from slicebook.core import backups
from slicebook.core.config import get_settings
from slicebook.core.errors import AppError, ErrorCode
from slicebook.core.logging import get_logger
from slicebook.models import AuditAction, User
from slicebook.models.base import utc_now
from slicebook.services import accounts, audit, guard, instance
from slicebook.storage import disk

logger = get_logger(__name__)

KEPT = 7
# Once nobody wants one every day any more: no newer one takes their place, and they hold accounts
# that may be deleted since. As long as the copies that updates make.
LIFE = backups.LIFE
# The setting that a copy has, and that the database does not: see services/realign.py.
PUT_BACK = "put_back"
# A little less than a day, so that a question asked every hour does not slip.
_DAY = timedelta(hours=23, minutes=30)
_FORMAT = "slicebook-%Y%m%d-%H%M%S.tar.gz"


@dataclass(frozen=True)
class Copy:
    """A copy that is on the disk."""

    name: str
    made_at: datetime
    size: int


class _Memory:
    # Why the last one could not be made.
    problem: ErrorCode | None = None


_memory = _Memory()
_one_by_one = Lock()


def folder() -> Path:
    """Where they are, apart from those that updates make."""
    return get_settings().backups_dir / "daily"


def known() -> list[Copy]:
    """The copies, the last one first."""
    found = []
    for path in folder().glob("*.tar.gz"):
        try:
            made_at = datetime.strptime(path.name, _FORMAT).replace(tzinfo=UTC)
        except ValueError:
            # Put there by someone.
            continue
        found.append(Copy(path.name, made_at, path.stat().st_size))
    return sorted(found, key=lambda copy: copy.name, reverse=True)


def hand_over(db: Session, name: str, actor: User) -> Path:
    """The file of a copy, for an administrator who takes it elsewhere (docs/adr/0057)."""
    with guard.by_admin(db, actor):
        # Only one of ours: the name comes from the request.
        if name not in {copy.name for copy in known()}:
            raise AppError(ErrorCode.NOT_FOUND, "Unknown copy", 404)
        audit.record(db, AuditAction.BACKUP_DOWNLOADED, actor, detail=name)
        db.commit()
    return folder() / name


def problem() -> ErrorCode | None:
    """What happened to the last one, when it failed."""
    return _memory.problem


def forget() -> None:
    """Know nothing any more."""
    _memory.problem = None


def make_daily(db: Session) -> None:
    """Make the copy of the day, unless it is there, nobody wants it, or there is nothing yet."""
    if not instance.read(db).daily_copy:
        _let_go()
        return
    copies = known()
    if copies and utc_now() - copies[0].made_at < _DAY:
        return
    if accounts.any_account(db):
        make()


def _let_go() -> None:
    """Delete the copies that are too old, those that someone asked for included."""
    for copy in known():
        if utc_now() - copy.made_at > LIFE:
            with disk.reported():
                (folder() / copy.name).unlink(missing_ok=True)
            logger.info("old copy of the database deleted", made_at=copy.made_at.date().isoformat())


def make() -> Copy:
    """Make a copy now, and drop the oldest."""
    with _one_by_one:
        try:
            with disk.reported():
                copy = _make()
                for old in known()[KEPT:]:
                    (folder() / old.name).unlink(missing_ok=True)
        except AppError as exc:
            _memory.problem = exc.code
            raise
        except sqlite3.Error as exc:
            _memory.problem = ErrorCode.COPY_FAILED
            logger.error("the database cannot be copied", error=type(exc).__name__, exc_info=exc)
            raise AppError(
                ErrorCode.COPY_FAILED, "The database cannot be copied. The logs say more", 503
            ) from exc
        _memory.problem = None
    logger.info("database copied", bytes=copy.size)
    return copy


def _make() -> Copy:
    settings, target = get_settings(), folder()
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    for left in target.glob("*.part"):
        left.unlink()
    # The copy, then the same one packed next to it.
    disk.check_room(target, 2 * backups.weigh(settings.database_path))
    path = target / utc_now().strftime(_FORMAT)
    plain, packed = target / "plain.part", target / "packed.part"
    try:
        backups.snapshot(settings.database_path, plain)
        _mark(plain)
        # It holds accounts and their key: nobody else on the host may read it.
        packed.touch(mode=0o600)
        with tarfile.open(packed, "w:gz", compresslevel=6) as archive:
            for source, name in (
                (plain, settings.database_path.name),
                (settings.key_path, settings.key_path.name),
            ):
                # An instance that never needed its key has none.
                if source.is_file():
                    archive.add(source, name, filter=_private)
        packed.replace(path)
    finally:
        plain.unlink(missing_ok=True)
        packed.unlink(missing_ok=True)
    return Copy(path.name, utc_now(), path.stat().st_size)


def _mark(copy: Path) -> None:
    """So that the first start on this copy knows where it comes from."""
    now = utc_now().replace(tzinfo=None).isoformat(" ")
    connection = sqlite3.connect(copy)
    try:
        with connection:
            # It may be there: the library was away since that start.
            connection.execute(
                "INSERT OR IGNORE INTO settings (id, key, value, created_at, updated_at)"
                " VALUES (?, ?, 'true', ?, ?)",
                (uuid.uuid7().hex, PUT_BACK, now, now),
            )
    finally:
        connection.close()


def _private(entry: tarfile.TarInfo) -> tarfile.TarInfo:
    entry.mode = 0o600
    entry.uname = entry.gname = ""
    return entry
