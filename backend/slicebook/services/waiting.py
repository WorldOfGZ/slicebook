"""Files that arrived before anyone said which project they are for (docs/adr/0034).

They are in the library already, in a folder of their own, and only who sent them sees them. Their
name often tells where they go: that is proposed, and people decide.
"""

import re
import uuid
from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import (
    FileVersion,
    Project,
    ProjectFile,
    ProjectRole,
    ProjectStatus,
    Role,
    Upload,
    User,
    WaitingFile,
)
from slicebook.schemas.shapes import Drawing
from slicebook.services import analysis, copies, files, projects, recognition, rights, uploads
from slicebook.services.copies import Place
from slicebook.storage import disk, kinds, library, locks, names, pictures, staging

_FALLBACK = "file"
_LONGEST_TITLE = 120
# What people and browsers add to a name, besides what services/recognition.py knows.
_ADDED = re.compile(
    r"[ ._-]*\(\d{1,3}\)$|[ ._-]+(?:copy|copie|final|finale|new|old|(?:ver|rev)[ ._-]?\d{1,3})$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Waiting:
    """A file that waits, and what its name and its content tell."""

    file: WaitingFile
    # The same content, in a project that who sent it can see.
    known: Place | None
    places: list[Place]
    # The one of a project that would start with it.
    title: str


def start(db: Session, user: User, size: int) -> Upload:
    """Announce a file that has no project yet."""
    check(user)
    _open(db)
    return uploads.start(db, None, user, size)


def add(db: Session, user: User, upload_id: uuid.UUID, name: str) -> WaitingFile:
    """Keep a complete upload until it gets a project. Asking twice adds it once."""
    check(user)
    with locks.held(upload_id):
        done = db.get(WaitingFile, upload_id)
        if done is not None and done.user_id == user.id:
            return done
        _upload, source = uploads.complete(db, None, user, upload_id)
        name = names.clean(name, _FALLBACK)
        kinds.check(source, name)
        _open(db)
        with library.parcel(source, upload_id) as sent, locks.held(locks.LIBRARY):
            waiting = _place(db, user, sent, name)
        staging.delete(upload_id)
    analysis.wake()
    return waiting


def check(user: User) -> None:
    """Refuse an account that can only view: it has no project to put a file in."""
    if user.role == Role.VIEWER:
        raise AppError(ErrorCode.FORBIDDEN, "This account can only view projects", 403)


def _open(db: Session) -> None:
    """Make the folder, unless the library should not be empty: its share is then away."""
    used = (select(Project.id).limit(1), select(WaitingFile.id).limit(1))
    if any(db.scalar(query) is not None for query in used):
        library.check_present()
    library.make_room_to_wait()


def _place(db: Session, user: User, sent: library.Parcel, name: str) -> WaitingFile:
    filename = names.free(name, lambda one: _taken(db, one))
    library.place(sent, library.WAITING, filename)
    try:
        waiting, twins = _write_down(db, user, sent, name, filename)
    except BaseException:
        # Nobody would know whose file it is.
        db.rollback()
        with suppress(AppError):
            library.delete(library.WAITING, filename)
        raise
    for twin_id, left in twins:
        # The storage layer has logged it. It is then only a file too many.
        with suppress(AppError):
            library.delete(library.WAITING, left)
        pictures.forget(twin_id)
    return waiting


def _taken(db: Session, filename: str) -> bool:
    """Whether a file has this name, or a line that has lost its file.

    With another file there, that line would give it to someone else.
    """
    return library.exists(library.WAITING, filename) or _known(db, filename)


def _known(db: Session, filename: str) -> bool:
    wanted = names.key(filename)
    return any(names.key(one) == wanted for one in db.scalars(select(WaitingFile.filename)))


def _write_down(
    db: Session, user: User, sent: library.Parcel, name: str, filename: str
) -> tuple[WaitingFile, list[tuple[uuid.UUID, str]]]:
    """Save the line of a file. Returns the files that it replaces as well."""
    waiting = WaitingFile(
        id=sent.key,
        user_id=user.id,
        name=name,
        filename=filename,
        size=sent.size,
        sha256=sent.sha256,
        analysis=analysis.needed(name),
        created_by=user.id,
    )
    # The same file sent again is not a second one.
    twins = [
        one
        for one in own(db, user)
        if one.sha256 == sent.sha256 and names.key(one.name) == names.key(name)
    ]
    gone = [(one.id, one.filename) for one in twins]
    db.add(waiting)
    for one in (*twins, uploads.find(db, None, user, sent.key)):
        db.delete(one)
    db.commit()
    return waiting, gone


def own(db: Session, user: User) -> Sequence[WaitingFile]:
    """What someone sent and did not sort yet, the first one first."""
    return db.scalars(
        select(WaitingFile).where(WaitingFile.user_id == user.id).order_by(WaitingFile.id)
    ).all()


def find(db: Session, user: User, waiting_id: uuid.UUID) -> WaitingFile:
    """One's own file. Nobody else learns that it exists, administrators included."""
    waiting = db.get(WaitingFile, waiting_id)
    if waiting is None or waiting.user_id != user.id:
        raise AppError(ErrorCode.NOT_FOUND, "This file does not wait any more", 404)
    return waiting


def content(waiting: WaitingFile) -> Path:
    """Where the file is on the disk, unless something else took its place there."""
    path = library.existing(library.WAITING, waiting.filename)
    with disk.reported():
        if path.stat().st_size != waiting.size:
            raise AppError(ErrorCode.FILE_DAMAGED, "The file changed since it was sent", 409)
    return path


def picture(waiting: WaitingFile, plate: int | None) -> Path:
    """Where the picture of the object is, or of a plate."""
    path = pictures.plate(waiting.id, plate) if plate else pictures.drawn(waiting.id)
    if not path.is_file():
        raise AppError(ErrorCode.NOT_FOUND, "No picture", 404)
    return path


def draw(db: Session, waiting: WaitingFile, image: bytes, drawing: Drawing) -> WaitingFile:
    """Keep the picture that a browser made of the object. Its version gets it later."""
    files.keep_drawing(waiting, image, drawing)
    db.commit()
    return waiting


def remove(db: Session, user: User, waiting_id: uuid.UUID) -> None:
    """Delete a file for good: it was in no project, so in no trash."""
    with locks.held(waiting_id):
        db.expire_all()
        _remove(db, find(db, user, waiting_id))
        db.commit()


def _remove(db: Session, waiting: WaitingFile) -> None:
    # First: when the library is away, the file stays, and its line with it.
    library.delete(library.WAITING, waiting.filename)
    pictures.forget(waiting.id)
    db.delete(waiting)


def forget_account(db: Session, user: User) -> None:
    """Delete what someone left without a project, when their account is deleted."""
    for waiting in own(db, user):
        _remove(db, waiting)


# Giving a project


def sort(  # noqa: PLR0913 - a file, and where it goes
    db: Session,
    user: User,
    waiting_id: uuid.UUID,
    *,
    project_id: uuid.UUID | None = None,
    file_id: uuid.UUID | None = None,
    title: str | None = None,
) -> Place:
    """Make a version of a file, in a project that is there or in a new one called ``title``.

    As for any file that is sent: without ``file_id``, the file with the same name gets it.
    """
    with locks.held(waiting_id):
        db.expire_all()
        # The answer can be lost while a large file is copied: asking again must not add it twice.
        done = db.get(FileVersion, waiting_id)
        if done is not None:
            return _done(db, user, done)
        waiting = find(db, user, waiting_id)
        name, filename = waiting.name, waiting.filename
        if project_id is not None:
            _editable(db, user, project_id)
        # A copy, although it is on the same disk: until it is in the project, the file waits.
        with library.parcel(content(waiting), waiting_id) as sent:
            if sent.sha256 != waiting.sha256:
                raise AppError(ErrorCode.FILE_DAMAGED, "The file changed since it was sent", 409)
            if project_id is None:
                named = (title or _title(name))[:_LONGEST_TITLE]
                project_id = projects.create(db, user, named, "", ProjectStatus.ACTIVE).id
            label = files.Label(name, "", file_id=file_id)
            file = files.join(db, project_id, user, sent, label)
        _let_go(db, filename)
        return Place(_editable(db, user, project_id), file, file.last_number)


def _let_go(db: Session, filename: str) -> None:
    """Delete what a file left behind, once it is in a project.

    The copy took a while. The same file sent again meanwhile may have freed the name, and the file
    of someone else may have it now.
    """
    with suppress(AppError), locks.held(locks.LIBRARY):
        if not _known(db, filename):
            library.delete(library.WAITING, filename)


def _editable(db: Session, user: User, project_id: uuid.UUID) -> Project:
    return rights.require(db, db.get(Project, project_id), user, ProjectRole.EDITOR)


def _done(db: Session, user: User, version: FileVersion) -> Place:
    file = db.get_one(ProjectFile, version.file_id)
    return Place(_editable(db, user, file.project_id), file, version.number)


# What waits, and where it could go


def list_own(db: Session, user: User) -> list[Waiting]:
    """The files that someone has to sort, the last one first."""
    waiting = own(db, user)[::-1]
    if not waiting:
        return []
    known = copies.known(db, user, [one.sha256 for one in waiting])
    shelves = _shelves(db, user)
    return [
        Waiting(one, known.get(one.sha256), _places(one.name, shelves), _title(one.name))
        for one in waiting
    ]


def describe(db: Session, user: User, waiting: WaitingFile) -> Waiting:
    """One of them."""
    known = copies.known(db, user, [waiting.sha256])
    places = _places(waiting.name, _shelves(db, user))
    return Waiting(waiting, known.get(waiting.sha256), places, _title(waiting.name))


def version_of(db: Session, user: User, project_id: uuid.UUID, name: str) -> uuid.UUID | None:
    """The file of a project that a name leads to, when there is only one."""
    shelves = [one for one in _shelves(db, user) if one.project.id == project_id]
    found = [place.file for place in _places(name, shelves) if place.file]
    return found[0].id if len(found) == 1 else None


@dataclass(frozen=True)
class _Shelf:
    """A project where someone can put files, and the names that lead to it."""

    project: Project
    title: str
    files: list[tuple[ProjectFile, str, set[str]]]


def _shelves(db: Session, user: User) -> list[_Shelf]:
    """The last changed first. Only names are read: a library has thousands of versions."""
    if user.role == Role.VIEWER:
        return []
    found = db.scalars(
        select(Project)
        .where(copies.open_to(user, ProjectRole.EDITOR, ProjectRole.OWNER))
        .order_by(Project.updated_at.desc(), Project.id.desc())
    ).all()
    sent_as: dict[uuid.UUID, set[str]] = {}
    for file_id, name in db.execute(
        select(FileVersion.file_id, FileVersion.sent_as).where(FileVersion.sent_as.is_not(None))
    ):
        sent_as.setdefault(file_id, set()).add(_core(name or ""))
    of: dict[uuid.UUID, list[tuple[ProjectFile, str, set[str]]]] = {}
    for file in db.scalars(select(ProjectFile).order_by(ProjectFile.id)):
        extension = names.split(file.name)[1].lower()
        cores = {_core(file.name)} | sent_as.get(file.id, set())
        of.setdefault(file.project_id, []).append((file, extension, cores))
    return [_Shelf(one, _core(f"{one.title}.x"), of.get(one.id, [])) for one in found]


def _places(name: str, shelves: list[_Shelf]) -> list[Place]:
    """Where a name leads: a version of a file, or else a project that has something of that name.

    Only the obvious. When there are several, all of them are given, and none is the good one.
    """
    wanted, extension = _core(name), names.split(name)[1].lower()
    if not recognition.tells(wanted):
        return []
    versions = [
        Place(shelf.project, file, file.last_number + 1)
        for shelf in shelves
        for file, kind, cores in shelf.files
        if kind == extension and wanted in cores
    ]
    return versions or [
        Place(shelf.project)
        for shelf in shelves
        if shelf.title == wanted or any(wanted in cores for _file, _kind, cores in shelf.files)
    ]


def _plain(name: str) -> str:
    """A name without what was added to it: "Arm_v3 (1).stl" is the arm."""
    stem, extension = names.split(name)
    while True:
        shorter = _ADDED.sub("", recognition.bare(f"{stem}{extension}")) or stem
        if shorter == stem:
            return stem
        stem = shorter


def _core(name: str) -> str:
    return _plain(name).casefold()


def _title(name: str) -> str:
    """The title of a project that starts with a file: "boite-a-vis.stl" gives "Boite a vis"."""
    plain = _plain(name)
    return plain[:1].upper() + plain[1:]
