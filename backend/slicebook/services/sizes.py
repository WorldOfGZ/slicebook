"""What projects take on the disks, and what is left there.

The library is never gone through for this: it may be a slow NAS. What it holds comes from the
database. /data is a local disk, which is asked.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import ColumnElement, case, func, select
from sqlalchemy.orm import Session

from slicebook.core.config import get_settings
from slicebook.core.errors import AppError
from slicebook.models import (
    FileRole,
    FileVersion,
    Note,
    Photo,
    Project,
    ProjectFile,
    ProjectRole,
    TrashEntry,
    User,
    WaitingFile,
)
from slicebook.services import copies
from slicebook.storage import disk, library, pictures, previews


@dataclass
class Taken:
    """What a project takes, in bytes. What it has in the trash is not in it."""

    files: int = 0
    documents: int = 0
    other_versions: int = 0
    photos: int = 0
    # As they are now. Their history is for editors, and its size would tell the others of it.
    notes: int = 0
    # Drawn or copied by the application, in /data.
    pictures: int = 0

    @property
    def total(self) -> int:
        """All of it."""
        return (
            self.files
            + self.documents
            + self.other_versions
            + self.photos
            + self.notes
            + self.pictures
        )


@dataclass(frozen=True)
class Storage:
    """What the application takes on a disk, and the room there, if the disk answers."""

    used: int
    room: disk.Room | None


def of(db: Session, project: Project) -> Taken:
    """What a project takes."""
    return _taken(db, Project.id == project.id).get(project.id, Taken())


def visible(db: Session, user: User) -> dict[uuid.UUID, int]:
    """What each project that an account can see takes in all. An empty one is left out."""
    return {
        one: taken.total for one, taken in _taken(db, copies.open_to(user, *ProjectRole)).items()
    }


def _taken(db: Session, among: ColumnElement[bool]) -> dict[uuid.UUID, Taken]:
    found: dict[uuid.UUID, Taken] = defaultdict(Taken)
    good = case((FileVersion.number == ProjectFile.good, 0), else_=1)
    # The version that stands for its file is the first.
    rank = func.row_number().over(
        partition_by=ProjectFile.id, order_by=(good, FileVersion.number.desc())
    )
    versions = db.execute(
        select(ProjectFile.project_id, ProjectFile.role, FileVersion.id, FileVersion.size, rank)
        .join(FileVersion, FileVersion.file_id == ProjectFile.id)
        .join(Project, ProjectFile.project_id == Project.id)
        .where(among)
    )
    for project_id, role, version_id, size, place in versions:
        taken = found[project_id]
        if place > 1:
            taken.other_versions += size
        elif role == FileRole.OTHER:
            taken.documents += size
        else:
            taken.files += size
        taken.pictures += disk.used(pictures.folder(version_id))
    photos = db.execute(
        select(Photo.project_id, Photo.id, Photo.size)
        .join(Project, Photo.project_id == Project.id)
        .where(among)
    )
    for project_id, photo_id, size in photos:
        found[project_id].photos += size or 0
        found[project_id].pictures += disk.used(previews.path(photo_id))
    notes = db.execute(
        select(Note.project_id, func.sum(func.octet_length(Note.content)))
        .join(Project, Note.project_id == Project.id)
        .where(among)
        .group_by(Note.project_id)
    )
    for project_id, size in notes:
        found[project_id].notes = size
    return found


def of_data() -> Storage:
    """The database with its copies, the pictures, and the files on their way in."""
    folder = get_settings().data_dir
    return Storage(disk.used(folder), disk.room(folder))


def of_library(db: Session) -> Storage:
    """The library: every version, the photos and the notes, also of what is in the trash."""
    sums = (
        func.sum(FileVersion.size),
        func.sum(Photo.size),
        func.sum(func.octet_length(Note.content)),
        func.sum(TrashEntry.size),
        func.sum(WaitingFile.size),
    )
    used = sum(db.scalar(select(one)) or 0 for one in sums)
    try:
        if used:
            library.check_present()
    except AppError:
        # The share is away: what is left would be said of another disk.
        return Storage(used, None)
    return Storage(used, disk.room(get_settings().library_dir))
