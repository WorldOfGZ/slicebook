"""Reading the whole library again, to say what is missing and what changed (docs/adr/0037).

A disk that fails and a hand that slips say nothing. The hash of each version was written down when
it came: reading the file again tells whether it is still the same. Nothing is repaired: only
people know where they have another copy.
"""

import hashlib
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from threading import Event, Lock, Thread

from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.core.database import open_database
from slicebook.core.errors import AppError, ErrorCode
from slicebook.core.logging import get_logger
from slicebook.models import FileVersion, Photo, Project, ProjectFile, Setting
from slicebook.models.base import utc_now
from slicebook.storage import library

logger = get_logger(__name__)

_KEY = "library_check"
_BLOCK = 1024 * 1024


class Trouble(StrEnum):
    """What can happen to a file."""

    MISSING = "missing"
    CHANGED = "changed"
    # The disk refuses to give it.
    UNREADABLE = "unreadable"


class _Finding(BaseModel):
    """A version or a photo that is not as it was. Its name is only read when it is shown."""

    id: uuid.UUID
    trouble: Trouble


class Result(BaseModel):
    """How the last check ended. Kept with the settings."""

    ended_at: datetime
    files: int
    findings: list[_Finding] = []


@dataclass
class Check:
    """A check that is under way. Kept in memory: after a restart, someone asks again."""

    started_at: datetime = field(default_factory=utc_now)
    files: int = 0
    total_files: int = 0
    size: int = 0
    total_size: int = 0
    # What stopped it, when it was not someone.
    error: ErrorCode | None = None
    findings: list[_Finding] = field(default_factory=list)
    stopped: Event = field(default_factory=Event)


@dataclass(frozen=True)
class Place:
    """Where a file is, and what it should be."""

    project_id: uuid.UUID
    project: str
    parts: tuple[str, ...]
    size: int | None = None
    sha256: str | None = None
    file_id: uuid.UUID | None = None
    number: int | None = None


@dataclass(frozen=True)
class Damage:
    """A file that needs someone."""

    trouble: Trouble
    place: Place


class _Memory:
    check: Check | None = None
    thread: Thread | None = None
    error: ErrorCode | None = None


_memory = _Memory()
_guard = Lock()


def current() -> Check | None:
    """The check that is under way."""
    return _memory.check


def error() -> ErrorCode | None:
    """What stopped the last one before its end, when it was not someone."""
    return _memory.error


def last(db: Session) -> Result | None:
    """The result of the last check that went to its end."""
    row = db.scalar(select(Setting).where(Setting.key == _KEY))
    try:
        return Result.model_validate(row.value) if row else None
    except ValidationError:
        return None


def damages(db: Session, found: Iterable[_Finding]) -> list[Damage]:
    """What is wrong, without what was deleted since."""
    return [
        Damage(one.trouble, place) for one in found if (place := _where(db, one.id)) is not None
    ]


def start() -> None:
    """Read the library again, in the background. Asking twice changes nothing."""
    with _guard:
        if _memory.check is not None:
            return
        _memory.check, _memory.error = Check(), None
        _memory.thread = Thread(target=_go_on, args=(_memory.check,), name="checkup", daemon=True)
        _memory.thread.start()


def stop() -> None:
    """Give up the check under way, and wait until it is over."""
    with _guard:
        check, thread = _memory.check, _memory.thread
    if check and thread:
        check.stopped.set()
        thread.join()


def forget() -> None:
    """Know nothing any more."""
    stop()
    _memory.error = None


def _go_on(check: Check) -> None:
    try:
        run(check)
    except AppError as exc:
        _memory.error = exc.code
    except Exception as exc:
        _memory.error = ErrorCode.INTERNAL
        logger.error("the check of the library failed", error=type(exc).__name__, exc_info=exc)
    finally:
        _memory.check = _memory.thread = None


def run(check: Check) -> Result | None:
    """Read every version and look for every photo. Nothing is returned when it was stopped."""
    with open_database() as db:
        versions = db.execute(select(FileVersion.id, FileVersion.size)).all()
        photos = db.scalars(select(Photo.id)).all()
        db.rollback()
        wanted = [version_id for version_id, _size in versions] + list(photos)
        check.total_files = len(wanted)
        check.total_size = sum(size for _version_id, size in versions)
        if wanted:
            library.check_present()
        for one in wanted:
            before = check.size
            trouble = _look(db, one, check)
            if trouble:
                # It may have been renamed or deleted at that very moment.
                check.size = before
                trouble = _look(db, one, check)
            if check.stopped.is_set():
                return None
            if trouble:
                check.findings.append(_Finding(id=one, trouble=trouble))
            check.files += 1
        result = Result(ended_at=utc_now(), files=len(wanted), findings=check.findings)
        _keep(db, result)
    logger.info("library checked", files=result.files, problems=len(result.findings))
    return result


def _keep(db: Session, result: Result) -> None:
    row = db.scalar(select(Setting).where(Setting.key == _KEY))
    if row is None:
        row = Setting(key=_KEY)
        db.add(row)
    row.value = result.model_dump(mode="json")
    db.commit()


def _where(db: Session, one: uuid.UUID) -> Place | None:
    """Where a version or a photo is now, unless it is gone."""
    version = db.execute(
        select(
            Project.id,
            Project.title,
            Project.folder,
            ProjectFile.name,
            FileVersion.filename,
            FileVersion.size,
            FileVersion.sha256,
            ProjectFile.id,
            FileVersion.number,
        )
        .join(ProjectFile, ProjectFile.project_id == Project.id)
        .join(FileVersion, FileVersion.file_id == ProjectFile.id)
        .where(FileVersion.id == one)
    ).first()
    if version:
        project_id, title, folder, name, filename, size, sha256, file_id, number = version
        return Place(project_id, title, (folder, name, filename), size, sha256, file_id, number)
    photo = db.execute(
        select(Project.id, Project.title, Project.folder, Photo.filename)
        .join(Photo, Photo.project_id == Project.id)
        .where(Photo.id == one)
    ).first()
    if photo is None:
        return None
    project_id, title, folder, filename = photo
    return Place(project_id, title, (folder, library.PHOTOS, filename))


def _look(db: Session, one: uuid.UUID, check: Check) -> Trouble | None:
    place = _where(db, one)
    # A check may take hours: the database must not keep its journal for that long.
    db.rollback()
    if place is None:
        return None
    try:
        path = library.locate(*place.parts)
        if not library.is_file(path):
            trouble = Trouble.MISSING
        elif place.sha256 is None or _same(path, place, check):
            return None
        else:
            trouble = Trouble.CHANGED
    except OSError as exc:
        # Without the path, which holds the name of a file.
        logger.warning("a file cannot be read", error=type(exc).__name__)
        trouble = Trouble.UNREADABLE
    # Is it this file, or the whole library?
    library.check_present()
    return trouble


def _same(path: Path, place: Place, check: Check) -> bool:
    if path.stat().st_size != place.size:
        return False
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while not check.stopped.is_set() and (block := file.read(_BLOCK)):
            digest.update(block)
            check.size += len(block)
    return check.stopped.is_set() or digest.hexdigest() == place.sha256
