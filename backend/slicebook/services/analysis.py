"""Reading what sliced files say, in the background and one at a time.

Each file is read by a process of its own, with little memory and little time: a file made to
exhaust a parser only loses its details (metadata/__main__.py).

A file that the disk refuses is not one that says nothing: it is asked for again later. One that
says less than the last time is remembered: nobody would see it (docs/adr/0055).
"""

import tempfile
import time
import uuid
from pathlib import Path
from threading import Event, Thread
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from slicebook.core.database import open_database
from slicebook.core.errors import AppError, ErrorCode
from slicebook.core.logging import get_logger
from slicebook.metadata import said
from slicebook.metadata.__main__ import EXTENSIONS
from slicebook.metadata.details import Read
from slicebook.models import Analysis, FileVersion, Project, ProjectFile, WaitingFile
from slicebook.services import changes, isolated, made
from slicebook.storage import disk, library, locks, names, pictures

logger = get_logger(__name__)

_SECONDS = 90
# In bytes, for all the pictures of a file. Beyond, the last ones are left out.
_MOST_DRAWN = 64 * 1024 * 1024
# What the disk refused is asked for again, soon at first, then less and less often.
_SOON = 60
_LATE = 24 * 60 * 60
_KINDS = (FileVersion, WaitingFile)
# One in the application. The tests start several.
_readers: set[Reader] = set()


def needed(name: str) -> Analysis:
    """What a new version starts with."""
    readable = names.split(name)[1].lower() in EXTENSIONS
    return Analysis.PENDING if readable else Analysis.NONE


def catch_up(db: Session) -> None:
    """Make again the pictures that are gone, after a copy of the database was put back.

    A copy says that they exist and does not hold them. Those of sliced files are read again, and
    a browser draws the objects (docs/adr/0037).
    """
    try:
        there = pictures.kept()
    except OSError as exc:
        logger.warning("the pictures cannot be listed", error=type(exc).__name__)
        return
    for kind in _KINDS:
        # What was read has a folder too, even without any picture.
        drawn = func.json_type(kind.picture) == "object"
        about = select(kind.id).where(or_(drawn, kind.analysis == Analysis.DONE))
        for lost in set(db.scalars(about)) - there:
            one = db.get(kind, lost)
            if one is None:
                continue
            one.picture = None
            if needed(_name(one)) == Analysis.PENDING:
                one.analysis = Analysis.PENDING
    db.commit()


def _name(one: FileVersion | WaitingFile) -> str:
    return one.name if isinstance(one, WaitingFile) else one.filename


def wake() -> None:
    """There is something to read."""
    for reader in list(_readers):
        reader.wake()


class Reader:
    """The thread that reads."""

    def __init__(self) -> None:
        self._stopped = False
        # Some files may wait since the last stop.
        self._something = Event()
        self._something.set()
        self._thread = Thread(target=self._run, name="analysis", daemon=True)
        _readers.add(self)
        self._thread.start()

    def wake(self) -> None:
        """Look for something to read."""
        self._something.set()

    def stop(self) -> None:
        """Finish the file under way, and no other."""
        self._stopped = True
        _readers.discard(self)
        self.wake()
        self._thread.join()

    def _run(self) -> None:
        # When to ask again for what was out of reach. At once for what was before the last stop.
        due: float | None = time.monotonic()
        pause = _SOON
        while True:
            self._something.wait(None if due is None else max(0, due - time.monotonic()))
            self._something.clear()
            if self._stopped:
                return
            again = due is not None and time.monotonic() >= due
            left = True
            try:
                with open_database() as db:
                    if again:
                        ask_again(db)
                    while not self._stopped and read_next(db):
                        pass
                    left = _some_are_away(db)
            except Exception as exc:
                logger.error("analysis failed", error=type(exc).__name__, exc_info=exc)
            if not left:
                due, pause = None, _SOON
            elif again or due is None:
                due, pause = time.monotonic() + pause, min(2 * pause, _LATE)


def ask_again(db: Session) -> None:
    """Put back in the queue what the disk did not give."""
    for kind in _KINDS:
        away = update(kind).where(kind.analysis == Analysis.AWAY)
        db.execute(away.values(analysis=Analysis.PENDING))
    db.commit()


def _some_are_away(db: Session) -> bool:
    found = (select(kind.id).where(kind.analysis == Analysis.AWAY).limit(1) for kind in _KINDS)
    return any(db.scalar(query) is not None for query in found)


def _put_off(db: Session, one: FileVersion | WaitingFile) -> None:
    """Leave a file for later. When the whole library is away, leave them all at once."""
    kind, one_id = type(one), one.id
    try:
        library.check_present()
    except AppError:
        for each in _KINDS:
            waiting = update(each).where(each.analysis == Analysis.PENDING)
            db.execute(waiting.values(analysis=Analysis.AWAY))
    else:
        db.execute(update(kind).where(kind.id == one_id).values(analysis=Analysis.AWAY))
    db.commit()


def read_next(db: Session) -> bool:
    """Read one file. Returns whether there was one to read."""
    db.expire_all()
    return _read_a_version(db) or _read_a_waiting_file(db)


def _read_a_version(db: Session) -> bool:
    found = db.execute(
        select(FileVersion, ProjectFile, Project)
        .join(ProjectFile, FileVersion.file_id == ProjectFile.id)
        .join(Project, ProjectFile.project_id == Project.id)
        .where(FileVersion.analysis == Analysis.PENDING)
        .order_by(FileVersion.id.desc())
        .limit(1)
    ).first()
    if found is None:
        return False
    version, file, project = found
    if needed(file.name) == Analysis.NONE:
        # Sent before this version of the application knew the difference.
        version.analysis = Analysis.NONE
        db.commit()
        return True
    try:
        details = _read(file.name, version.id, project.folder, file.name, version.filename)
    except _Away:
        _put_off(db, version)
    except _Gone:
        _save(db, project.id, version.id, None, there=False)
    else:
        _save(db, project.id, version.id, details)
    return True


def _read_a_waiting_file(db: Session) -> bool:
    """The same for a file that has no project yet: what it says comes with it."""
    pending = select(WaitingFile).where(WaitingFile.analysis == Analysis.PENDING)
    waiting = db.scalar(pending.order_by(WaitingFile.id.desc()).limit(1))
    if waiting is None:
        return False
    waiting_id = waiting.id
    try:
        details = _read(waiting.name, waiting_id, library.WAITING, waiting.filename)
    except _Away:
        _put_off(db, waiting)
        return True
    except _Gone:
        details = None
    with locks.held(waiting_id):
        db.expire_all()
        now = db.get(WaitingFile, waiting_id)
        if now is not None:
            now.details = details
            now.analysis = Analysis.DONE if details else Analysis.FAILED
            db.commit()
        elif db.get(FileVersion, waiting_id) is None:
            # Taken away meanwhile. One that got a project is read again there.
            pictures.forget(waiting_id)
    return True


class _Away(Exception):
    """The disk did not give the file. It may do so later."""


class _Gone(Exception):
    """The file was deleted by hand. The check of the library says so (services/checkup.py)."""


def _read(name: str, version_id: uuid.UUID, *place: str) -> dict[str, Any] | None:
    """What a file says, or nothing when it cannot be understood."""
    try:
        path = library.readable(*place)
        details = _understand(path, names.split(name)[1].lower(), version_id)
        if details is None:
            # It says nothing, unless the disk went away while it was being read.
            library.readable(*place)
    except AppError as exc:
        # The storage layer has logged it.
        raise (_Gone if exc.code == ErrorCode.FILE_MISSING else _Away) from exc
    return details


def _understand(path: Path, extension: str, version_id: uuid.UUID) -> dict[str, Any] | None:
    with tempfile.TemporaryDirectory() as folder:
        try:
            printed = isolated.run(
                "", str(path), extension, folder, seconds=_SECONDS, kind=extension
            )
            details = Read.model_validate_json(printed)
        except isolated.Failed:
            return None
        except ValueError:
            logger.warning("the details of a file make no sense", kind=extension)
            return None
        _keep(Path(folder), details, version_id)
    return details.model_dump(mode="json")


def _keep(folder: Path, details: Read, version_id: uuid.UUID) -> None:
    """Take the pictures that the process left, and say which ones there are.

    By their names, and not whatever is in the folder: the file may have taken the process.
    """
    kept: dict[Path, Path] = {}
    left = _MOST_DRAWN

    def take(drawn: Path, place: Path) -> bool:
        nonlocal left
        if not drawn.is_file() or drawn.is_symlink() or drawn.stat().st_size > left:
            return False
        left -= drawn.stat().st_size
        kept[drawn] = place
        return True

    for plate in details.plates:
        plate.picture = plate.picture and take(
            folder / f"plate_{plate.number}.webp", pictures.plate(version_id, plate.number)
        )
    for number in range(1, details.photos + 1):
        if not take(folder / f"photo_{number}.jpg", pictures.photo(version_id, number)):
            details.photos = number - 1
            break
    where = pictures.prepare(version_id)
    # The database is on the same disk, and it has to write too.
    disk.check_room(where, _MOST_DRAWN - left)
    with disk.reported():
        for drawn, place in kept.items():
            place.write_bytes(drawn.read_bytes())


def _tells_objects_apart(version: FileVersion) -> bool:
    return any(plate.get("pieces") for plate in (version.details or {}).get("plates", []))


def _compare(version: FileVersion, details: dict[str, Any] | None) -> None:
    """Remember what the file said, and does not say this time."""
    already = {(name, plate) for name, plate in version.lost or []}
    now = said.lost(version.details, details, already)
    version.lost = now or None
    if fresh := [one for one in now if one not in already]:
        # Our own words, and nothing of what the file says.
        words = " ".join(name if plate is None else f"{name}:{plate}" for name, plate in fresh)
        kind = names.split(version.filename)[1].lower()
        logger.warning("a file says less than it did", kind=kind, lost=words)


def _save(
    db: Session,
    project_id: uuid.UUID,
    version_id: uuid.UUID,
    details: dict[str, Any] | None,
    *,
    there: bool = True,
) -> None:
    try:
        with changes.alone(db, project_id) as project:
            version = db.get(FileVersion, version_id)
            if version is None:
                return
            file = changes.child(project.files, version.file_id)
            known = any(map(_tells_objects_apart, file.versions))
            if there:
                _compare(version, details)
            # What was read once stays, when a file that is read again is away.
            version.details = details or version.details
            if not known and _tells_objects_apart(version):
                made.settle(project, file)
            version.analysis = Analysis.DONE if version.details else Analysis.FAILED
            # Not a change that someone made: the date of the project stays.
            db.execute(
                update(Project)
                .where(Project.id == project_id)
                .values(copies_due=True, updated_at=Project.updated_at)
            )
            db.commit()
            changes.write_copies(db, project)
    except AppError:
        # The project went away while its file was being read.
        db.rollback()
