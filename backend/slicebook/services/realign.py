"""After an older copy of the database was put back, the library is ahead of it (docs/adr/0037).

The copy says where each file was on its day. What was renamed or deleted since is elsewhere in the
library, or in its trash: nothing is lost, but nothing is where the database looks for it. Each copy
carries a mark, so this runs once, at the first start. A file is only recognised by its content,
nothing is overwritten, and what came since stays where it is.

It only makes room for what was there first. A folder that lost its project may have been given to
the one of someone else, whose files must not be taken for the old ones: it gets another name.
"""

import hashlib
import json
import uuid
from collections import defaultdict
from collections.abc import Collection, Iterator
from contextlib import suppress
from dataclasses import dataclass

from PIL import Image
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, selectinload

from slicebook.core.errors import AppError
from slicebook.core.logging import get_logger
from slicebook.models import (
    AccountLink,
    FileVersion,
    Photo,
    Project,
    ProjectFile,
    Setting,
    TrashEntry,
    WaitingFile,
    WebSession,
)
from slicebook.services import changes, trash
from slicebook.services.backups import PUT_BACK
from slicebook.storage import disk, library, names

logger = get_logger(__name__)

type Parts = tuple[str, ...]

# The mark, once the sessions of that day are closed. It stays until the library is there.
_CLOSED = "closed"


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
    # In bytes, unless nobody has looked yet.
    size: int | None
    # Where the other files of its project are.
    near: frozenset[Parts]

    def is_at(self, parts: Parts, size: int | None) -> bool:
        """Whether a file of that size can be this one."""
        return self.size in {None, size} and _pixels(parts) == self.pixels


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

    def same_photo(self, photo: _Picture, origins: Collection[Parts]) -> Parts | None:
        """The photo that was with the files of its project, or the one that was deleted alone.

        The photo of someone must not end up in the project of someone else: it is never looked for
        in another project, and only in the trash with the size that it had.
        """
        alike = [
            parts
            for parts, size in self._sizes.items()
            if parts[-2:] == photo.parts[-2:] and photo.is_at(parts, size)
        ]
        near = [parts for parts in alike if _root(parts) in {*origins, *photo.near}]
        deleted = [parts for parts in alike if photo.size and parts[0] == library.TRASH]
        return (near or deleted)[0] if len(near or deleted) == 1 else None

    def move(self, found: Parts, place: Parts) -> None:
        """Put a file where the database looks for it."""
        library.move_file(found, place)
        del self._sizes[found]
        for depth in range(len(found) - 1, 0, -1):
            if found[:depth] != (library.TRASH,):
                library.delete_if_empty(*found[:depth])

    def _hash(self, parts: Parts) -> str:
        if parts not in self._hashes:
            self._hashes[parts] = _hash_of(parts)
        return self._hashes[parts]


def run(db: Session) -> None:
    """Put files back where the database looks for them, if it comes from a copy."""
    mark = db.scalar(select(Setting).where(Setting.key == PUT_BACK))
    if mark is None:
        return
    _sign_everyone_out(db, mark)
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


def _sign_everyone_out(db: Session, mark: Setting) -> None:
    """Close what was open on the day of the copy, once: whoever was sent away since is not back.

    Tokens, passwords, roles and public links are those of that day as well. Scripts need the first
    ones, and only people know which of them were withdrawn.
    """
    if mark.value != _CLOSED:
        # Those that are made today hold neither (core/backups.py).
        db.execute(delete(WebSession))
        db.execute(delete(AccountLink))
        mark.value = _CLOSED
        db.commit()
        logger.warning(
            "an older copy of the database was put back: everyone has to sign in again, and what "
            "was withdrawn since that day has to be withdrawn again"
        )


def _folders(db: Session) -> int:
    """Find the folder of the projects that got another title since, or lost it to another one."""
    projects = db.scalars(
        select(Project).options(selectinload(Project.files).selectinload(ProjectFile.versions))
    ).all()
    taken = {names.key(project.folder) for project in projects}
    homeless: list[Project] = []
    for project in projects:
        if not library.exists(project.folder):
            homeless.append(project)
        elif _is_of_another(project.folder, project):
            library.move(
                (project.folder,),
                (names.free(project.folder, lambda one: _in_use(one, taken)),),
            )
            homeless.append(project)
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


def _in_use(folder: str, taken: Collection[str]) -> bool:
    return names.key(folder) in taken or library.exists(folder)


@dataclass(frozen=True)
class _History:
    """What the folder of a project says of itself."""

    created_at: str
    # The hash of each version, by its place in the folder.
    hashes: dict[Parts, str]


def _history(folder: str) -> _History | None:
    """What a folder tells, unless nobody can read it or it is not the one of a project."""
    with suppress(ValueError, TypeError, KeyError, AttributeError, RecursionError):
        told = json.loads(library.read(folder, library.MANIFEST) or b"null")
        return _History(
            str(told["created_at"]),
            {
                (str(file["name"]), str(version["file"])): str(version["sha256"])
                for file in told["files"]
                for version in file["versions"]
            },
        )
    return None


def _is_of(folder: str, project: Project) -> bool:
    """Whether a folder tells the history of this project: its date, and one of its files."""
    hashes = {version.sha256 for file in project.files for version in file.versions}
    told = _history(folder)
    return (
        told is not None
        and told.created_at == changes.date(project.created_at)
        and not hashes.isdisjoint(told.hashes.values())
    )


def _is_of_another(folder: str, project: Project) -> bool:
    """Whether a folder tells the history of a project that was created at another time."""
    told = _history(folder)
    return told is not None and told.created_at != changes.date(project.created_at)


def _files(db: Session) -> tuple[int, int]:
    """Find the files one by one. Returns how many came back, and how many are nowhere."""
    versions, photos = [*_versions(db)], [*_photos(db)]
    in_place = _Places()
    lost = [one for one in versions if not in_place.has(one)]
    unseen = [one for one in photos if not in_place.has(one)]
    for one in (*lost, *unseen):
        _make_room(one.parts)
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


class _Places:
    """Whether what is where the database looks for a file is that file."""

    def __init__(self) -> None:
        self._told: dict[str, dict[Parts, str]] = {}

    def has(self, one: _Version | _Picture) -> bool:
        """By what its project says, or by its content. Another file can have its name since."""
        size = library.size(*one.parts)
        if size is None:
            return False
        if isinstance(one, _Picture):
            return one.is_at(one.parts, size)
        # Reading a whole library would take hours. The history of a project knows the hashes of its
        # files, and the folder of an entry of the trash is never the one of another. A damaged file
        # is in its place too: the check of the library says it.
        if one.parts[0] == library.TRASH or self._hash_told(one.parts) == one.sha256:
            return True
        return size == one.size and _hash_of(one.parts) == one.sha256

    def _hash_told(self, parts: Parts) -> str | None:
        folder, *inside = parts
        if folder == library.WAITING:
            return None
        if folder not in self._told:
            told = _history(folder)
            self._told[folder] = told.hashes if told else {}
        return self._told[folder].get(tuple(inside))


def _make_room(place: Parts) -> None:
    """Give another name to what took the place of a file since: it stays next to it."""
    if library.exists(*place):
        *folder, name = place
        free = names.free(name, lambda one: library.exists(*folder, one))
        library.move_file(place, (*folder, free))


def _hash_of(parts: Parts) -> str:
    with disk.reported(), library.locate(*parts).open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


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
    entries = db.scalars(select(TrashEntry)).all()
    # Each project, with what it has in the trash.
    near: defaultdict[uuid.UUID, set[Parts]] = defaultdict(set)
    for project_id, folder in db.execute(select(Project.id, Project.folder)):
        near[project_id].add((folder,))
    for entry in entries:
        near[entry.project_id].add((library.TRASH, entry.id.hex))
    of_projects = select(
        Project.id, Project.folder, Photo.filename, Photo.width, Photo.height, Photo.size
    )
    for project_id, folder, filename, width, height, size in db.execute(of_projects.join(Photo)):
        parts = (folder, library.PHOTOS, filename)
        yield _Picture(parts, (width, height), size, frozenset(near[project_id]))
    for entry in entries:
        for parts, photo in trash.photos_of(entry):
            pixels = (photo["width"], photo["height"])
            yield _Picture(parts, pixels, photo.get("size"), frozenset(near[entry.project_id]))


def _pixels(parts: Parts) -> tuple[int, int] | None:
    with suppress(OSError), Image.open(library.locate(*parts), formats=("JPEG",)) as picture:
        return picture.size
    return None


def _root(parts: Parts) -> Parts:
    """The folder of a project, or the one of an entry of the trash."""
    return parts[:2] if parts[0] == library.TRASH else parts[:1]


def _key(parts: Parts) -> Parts:
    return tuple(names.key(part) for part in parts)
