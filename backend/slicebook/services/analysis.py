"""Reading what sliced files say, in the background and one at a time.

Each file is read by a process of its own, with little memory and little time: a file made to
exhaust a parser only loses its details (metadata/__main__.py).
"""

import tempfile
import uuid
from pathlib import Path
from threading import Event, Thread
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from slicebook.core.database import open_database
from slicebook.core.errors import AppError
from slicebook.core.logging import get_logger
from slicebook.metadata.__main__ import EXTENSIONS
from slicebook.metadata.details import Details
from slicebook.models import Analysis, FileVersion, Project, ProjectFile
from slicebook.services import changes, isolated
from slicebook.storage import library, names, pictures

logger = get_logger(__name__)

_SECONDS = 90
# In bytes. The details of a file go with every page that shows it.
_LONGEST = 1024 * 1024
# One in the application. The tests start several.
_readers: set[Reader] = set()


def needed(name: str) -> Analysis:
    """What a new version starts with."""
    readable = names.split(name)[1].lower() in EXTENSIONS
    return Analysis.PENDING if readable else Analysis.NONE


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
        while True:
            self._something.wait()
            self._something.clear()
            try:
                with open_database() as db:
                    while not self._stopped and read_next(db):
                        pass
            except Exception as exc:
                logger.error("analysis failed", error=type(exc).__name__, exc_info=exc)
            if self._stopped:
                return


def read_next(db: Session) -> bool:
    """Read one file that waits. Returns whether there was one."""
    db.expire_all()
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
    details: dict[str, Any] | None = None
    try:
        path = library.existing(project.folder, file.name, version.filename)
        details = _read(path, names.split(file.name)[1].lower(), version.id)
    except AppError:
        # Renamed, deleted or away. The storage layer has logged it.
        pass
    _save(db, project.id, version.id, details)
    return True


def _read(path: Path, extension: str, version_id: uuid.UUID) -> dict[str, Any] | None:
    with tempfile.TemporaryDirectory() as folder:
        try:
            printed = isolated.run(
                "", str(path), extension, folder, seconds=_SECONDS, kind=extension
            )
            if len(printed) > _LONGEST:
                raise ValueError("too much to say")
            details = Details.model_validate_json(printed)
        except isolated.Failed:
            return None
        except ValueError:
            logger.warning("the details of a file make no sense", kind=extension)
            return None
        pictures.prepare(version_id)
        # By their names, and not whatever is in the folder: the file may have taken the process.
        for plate in details.plates:
            drawn = Path(folder) / f"plate_{plate.number}.webp"
            plate.picture = plate.picture and drawn.is_file() and not drawn.is_symlink()
            if plate.picture:
                pictures.plate(version_id, plate.number).write_bytes(drawn.read_bytes())
        for number in range(1, details.photos + 1):
            photo = Path(folder) / f"photo_{number}.jpg"
            if not photo.is_file() or photo.is_symlink():
                details.photos = number - 1
                break
            pictures.photo(version_id, number).write_bytes(photo.read_bytes())
    return details.model_dump(mode="json")


def _save(
    db: Session, project_id: uuid.UUID, version_id: uuid.UUID, details: dict[str, Any] | None
) -> None:
    try:
        with changes.alone(db, project_id) as project:
            version = db.get(FileVersion, version_id)
            if version is None:
                return
            # What was read once stays, when a file that is read again is away.
            version.details = details or version.details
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
