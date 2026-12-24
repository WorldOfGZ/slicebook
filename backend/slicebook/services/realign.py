"""After an older copy of the database was put back, the library is ahead of it (docs/adr/0037).

The copy says where each file was on its day. What was renamed or deleted since is elsewhere in the
library, or in its trash: nothing is lost, but nothing is where the database looks for it. Each copy
carries a mark, so this runs once, at the first start. A file is only recognised by its content,
nothing is overwritten, and what came since stays where it is.
"""

import hashlib
import json
from collections import defaultdict
from collections.abc import Collection, Iterator
from contextlib import suppress
from dataclasses import dataclass

from PIL import Image
from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from slicebook.core.errors import AppError
from slicebook.core.logging import get_logger
from slicebook.models import (
    FileVersion,
    Photo,
    Project,
    ProjectFile,
    Setting,
    TrashEntry,
    WaitingFile,
)
from slicebook.services import changes, trash
from slicebook.services.backups import PUT_BACK
from slicebook.storage import disk, library, names

logger = get_logger(__name__)

type Parts = tuple[str, ...]


@dataclass(frozen=True)
class _Version:
    """Where the database looks for a content."""

    parts: Parts
    size: int
    sha256: str


@dataclass(frozen=True)
class _Picture:
    """Where the database looks for a photo, which has no hash."""

    parts: Parts
    pixels: tuple[int, int]


class _Strays:
    """The files of the library that the database does not look for where they are."""

    def __init__(self, known: Collection[Parts]) -> None:
        self._sizes = {parts: size for parts, size in library.walk() if _key(parts) not in known}
        self._hashes: dict[Parts, str] = {}

    def same_content(self, version: _Version) -> Parts | None:
        """The file that has the content of a version, whatever its name."""
        alike = [parts for parts, size in self._sizes.items() if size == version.size]
        # The trash first, where nobody uses it, then the one that kept its name.
        alike.sort(key=lambda parts: (parts[0] != library.TRASH, parts[-1] != version.parts[-1]))
        return next((parts for parts in alike if self._hash(parts) == version.sha256), None)

    def same_photo(self, photo: _Picture, near: Collection[Parts]) -> Parts | None:
        """The photo that was with the files of the project, or the only one that it can be."""
        alike = [
            parts
            for parts in self._sizes
            if parts[-2:] == photo.parts[-2:] and _pixels(parts) == photo.pixels
        ]
        with_files = [parts for parts in alike if _root(parts) in near]
        # The photo of someone must not end up in the project of someone else.
        return (with_files or alike)[0] if len(with_files or alike) == 1 else None

    def move(self, found: Parts, place: Parts) -> None:
        """Put a file where the database looks for it."""
        library.move_file(found, place)
        del self._sizes[found]
        for depth in range(len(found) - 1, 0, -1):
            if found[:depth] != (library.TRASH,):
                library.delete_if_empty(*found[:depth])

    def _hash(self, parts: Parts) -> str:
        if parts not in self._hashes:
            with disk.reported(), library.locate(*parts).open("rb") as file:
                self._hashes[parts] = hashlib.file_digest(file, "sha256").hexdigest()
        return self._hashes[parts]


def run(db: Session) -> None:
    """Put files back where the database looks for them, if it comes from a copy."""
    mark = db.scalar(select(Setting).where(Setting.key == PUT_BACK))
    if mark is None:
        return
    try:
        # A library that is away is not a library whose files moved.
        library.check_present()
        folders = _folders(db)
        moved, missing = _files(db)
    except AppError:
        # Next time. The storage layer has logged it.
        db.rollback()
        return
    # Their notes and their history are written again, as they were.
    db.execute(update(Project).values(copies_due=True, updated_at=Project.updated_at))
    db.delete(mark)
    db.commit()
    logger.info("library put back in order", folders=folders, files=moved, missing=missing)


def _folders(db: Session) -> int:
    """Find the folder of the projects that got another title since."""
    projects = db.scalars(
        select(Project).options(selectinload(Project.files).selectinload(ProjectFile.versions))
    ).all()
    taken = {names.key(project.folder) for project in projects}
    homeless = [project for project in projects if not library.exists(project.folder)]
    count = 0
    for folder in library.folders() if homeless else ():
        if names.key(folder) in taken:
            continue
        project = next((one for one in homeless if _is_of(folder, one)), None)
        if project:
            library.move((folder,), (project.folder,))
            homeless.remove(project)
            count += 1
    for project in homeless:
        library.create_folder(project.folder, again=True)
    return count


def _is_of(folder: str, project: Project) -> bool:
    """Whether a folder tells the history of this project: its date, and one of its files."""
    hashes = {version.sha256 for file in project.files for version in file.versions}
    with suppress(ValueError, TypeError, KeyError, AttributeError):
        told = json.loads(library.read(folder, library.MANIFEST) or b"null")
        there = {version["sha256"] for file in told["files"] for version in file["versions"]}
        return told["created_at"] == changes.date(project.created_at) and bool(hashes & there)
    return False


def _files(db: Session) -> tuple[int, int]:
    """Find the files one by one. Returns how many came back, and how many are nowhere."""
    versions, photos = [*_versions(db)], [*_photos(db)]
    lost = [one for one in versions if not library.exists(*one.parts)]
    unseen = [one for one in photos if not library.exists(*one.parts)]
    if not lost and not unseen:
        return 0, 0
    strays = _Strays({_key(one.parts) for one in (*versions, *photos)})
    # Where the files of each folder came from: its photos are there too.
    origins: defaultdict[Parts, set[Parts]] = defaultdict(set)
    count = 0
    for version in lost:
        found = strays.same_content(version)
        if found:
            strays.move(found, version.parts)
            origins[_root(version.parts)].add(_root(found))
            count += 1
    for photo in unseen:
        found = strays.same_photo(photo, origins[_root(photo.parts)])
        if found:
            strays.move(found, photo.parts)
            count += 1
    return count, len(lost) + len(unseen) - count


def _versions(db: Session) -> Iterator[_Version]:
    of_projects = (
        select(
            Project.folder,
            ProjectFile.name,
            FileVersion.filename,
            FileVersion.size,
            FileVersion.sha256,
        )
        .join(ProjectFile, ProjectFile.project_id == Project.id)
        .join(FileVersion, FileVersion.file_id == ProjectFile.id)
    )
    for folder, name, filename, size, sha256 in db.execute(of_projects):
        yield _Version((folder, name, filename), size, sha256)
    for waiting in db.scalars(select(WaitingFile)):
        yield _Version((library.WAITING, waiting.filename), waiting.size, waiting.sha256)
    for entry in db.scalars(select(TrashEntry)):
        for parts, version in trash.versions_of(entry):
            yield _Version(parts, version["size"], version["sha256"])


def _photos(db: Session) -> Iterator[_Picture]:
    of_projects = select(Project.folder, Photo.filename, Photo.width, Photo.height)
    for folder, filename, *pixels in db.execute(of_projects.join(Photo)):
        yield _Picture((folder, library.PHOTOS, filename), (pixels[0], pixels[1]))
    for entry in db.scalars(select(TrashEntry)):
        for parts, photo in trash.photos_of(entry):
            yield _Picture(parts, (photo["width"], photo["height"]))


def _pixels(parts: Parts) -> tuple[int, int] | None:
    with suppress(OSError), Image.open(library.locate(*parts), formats=("JPEG",)) as picture:
        return picture.size
    return None


def _root(parts: Parts) -> Parts:
    """The folder of a project, or the one of an entry of the trash."""
    return parts[:2] if parts[0] == library.TRASH else parts[:1]


def _key(parts: Parts) -> Parts:
    return tuple(names.key(part) for part in parts)
