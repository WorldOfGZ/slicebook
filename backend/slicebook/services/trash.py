"""What was deleted, kept for a while in case it was a mistake.

The rows leave their tables and become the content of an entry, so the rest of the application never
sees them. The files wait in ``/library/.trash``, on the same disk, where a move is immediate.
"""

import uuid
from collections.abc import Iterator, Sequence
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Enum, Uuid, inspect, select
from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import (
    AuditAction,
    Base,
    FileVersion,
    Hardware,
    Note,
    OldNote,
    Photo,
    Print,
    Project,
    ProjectFile,
    ProjectLink,
    ProjectMember,
    ProjectRole,
    Role,
    TrashEntry,
    TrashKind,
    User,
)
from slicebook.models.base import UtcDateTime, utc_now
from slicebook.services import articles, audit, changes, instance, rights
from slicebook.storage import library, locks, names, pictures, previews

type Content = dict[str, Any]
type Paths = tuple[tuple[str, ...], tuple[str, ...]]


# What an entry holds


def content_of(  # noqa: PLR0913 - what a project holds
    *,
    files: Sequence[tuple[ProjectFile, Sequence[FileVersion]]] = (),
    notes: Sequence[Note] = (),
    photos: Sequence[Photo] = (),
    links: Sequence[ProjectLink] = (),
    prints: Sequence[Print] = (),
    hardware: Sequence[Hardware] = (),
) -> Content:
    """Describe rows that are about to go."""
    return {
        "files": [
            {**_dump(file), "versions": [_dump(version) for version in versions]}
            for file, versions in files
        ],
        "notes": [
            {**_dump(note), "history": [_dump(old) for old in note.history]} for note in notes
        ],
        "photos": [_dump(photo) for photo in photos],
        "links": [_dump(link) for link in links],
        "prints": [_dump(entry) for entry in prints],
        "hardware": [
            {
                **_dump(one),
                "name": one.name,
                "price": one.price,
                # In case nobody else needs it, and it goes meanwhile.
                "article": changes.describe_article(one.article),
            }
            for one in hardware
        ],
    }


def _dump(row: Base) -> Content:
    return {
        key: str(value) if isinstance(value, uuid.UUID) else _date(value)
        for key in inspect(type(row)).column_attrs.keys()  # noqa: SIM118 - not a dictionary
        for value in (getattr(row, key),)
    }


def _date(value: object) -> object:
    return value.isoformat() if isinstance(value, datetime) else value


def _load[T: Base](model: type[T], data: Content, **changed: object) -> T:
    """Make a row again. A column added since then gets its default value."""
    values: Content = {}
    for attribute in inspect(model).column_attrs:
        if attribute.key not in data:
            continue
        value, kind = data[attribute.key], attribute.columns[0].type
        if value is not None and isinstance(kind, Uuid):
            value = uuid.UUID(value)
        elif value is not None and isinstance(kind, UtcDateTime):
            value = datetime.fromisoformat(value)
        elif value is not None and isinstance(kind, Enum) and kind.enum_class:
            value = kind.enum_class(value)
        values[attribute.key] = value
    return model(**{**values, **changed})


def _paths(content: Content) -> Iterator[Paths]:
    """Where each file is in the entry, and where it goes in the project."""
    for file in content["files"]:
        for version in file["versions"]:
            filename = version["filename"]
            yield (file["name"], filename), (file.get("place", file["name"]), filename)
    for photo in content["photos"]:
        filename = photo["filename"]
        yield (library.PHOTOS, filename), (library.PHOTOS, photo.get("place", filename))


def _folder(entry: TrashEntry) -> tuple[str, str]:
    return library.TRASH, entry.id.hex


def versions_of(entry: TrashEntry) -> Iterator[tuple[tuple[str, ...], Content]]:
    """The versions of an entry, each with its path in the library."""
    for file in entry.content["files"]:
        for version in file["versions"]:
            yield (*_folder(entry), file["name"], version["filename"]), version


def photos_of(entry: TrashEntry) -> Iterator[tuple[tuple[str, ...], Content]]:
    """The photos of an entry, each with its path in the library."""
    for photo in entry.content["photos"]:
        yield (*_folder(entry), library.PHOTOS, photo["filename"]), photo


# Into the trash


def put(  # noqa: PLR0913 - what the entry says
    db: Session,
    project: Project,
    actor: User,
    *,
    kind: TrashKind,
    title: str,
    content: Content,
) -> None:
    """Move an item to the trash. Called while the project is being changed."""
    entry = _entry(project, actor, kind, title, content)
    db.add(entry)
    _detach(project, content)
    # Written down first: if the server stops now, the next start finishes the job.
    project.copies_due = True
    db.commit()
    try:
        _move_in(entry, project.folder)
    except AppError:
        with articles.alone():
            _merge(db, project, content)
            db.delete(entry)
            db.commit()
        raise
    entry.moving = False
    detail = f"{project.title}: {title}"
    audit.record(db, AuditAction.ITEM_DELETED, actor, detail=detail)


def _whole(project: Project) -> Content:
    """A project with all it contains, and who may bring it back."""
    content = content_of(
        files=[(file, file.versions) for file in project.files],
        notes=project.notes,
        photos=project.photos,
        links=project.links,
        prints=project.prints,
        hardware=project.hardware,
    )
    content["project"] = _dump(project)
    content["members"] = [_dump(member) for member in project.members]
    return content


def put_project(db: Session, project: Project, actor: User) -> None:
    """Move a project to the trash with all it contains. Called with its lock."""
    entry = _entry(project, actor, TrashKind.PROJECT, project.title, _whole(project))
    folder = project.folder
    db.add(entry)
    # The project goes last: until its files are safe, it is still there.
    entry.moving = True
    db.commit()
    try:
        # First: when the disk refuses, nothing has moved yet.
        library.delete(folder, library.MANIFEST)
        _move_in(entry, folder)
    except AppError:
        db.delete(entry)
        project.copies_due = True
        db.commit()
        raise
    _finish_project(db, entry, project)
    audit.record(db, AuditAction.PROJECT_DELETED, actor, detail=entry.title)
    db.commit()


def _finish_project(db: Session, entry: TrashEntry, project: Project) -> None:
    library.delete_if_empty(project.folder)
    db.delete(project)
    entry.moving = False


def _entry(
    project: Project, actor: User, kind: TrashKind, title: str, content: Content
) -> TrashEntry:
    return TrashEntry(
        id=uuid.uuid7(),
        project_id=project.id,
        kind=kind,
        title=title,
        size=_weigh(content),
        content=content,
        moving=True,
        created_by=actor.id,
    )


def _weigh(content: Content) -> int:
    sizes = [version["size"] for file in content["files"] for version in file["versions"]]
    return sum(sizes) + sum(photo["size"] or 0 for photo in content["photos"])


def _detach(project: Project, content: Content) -> None:
    """Take the rows out of the project."""
    for described in content["files"]:
        file = changes.child(project.files, uuid.UUID(described["id"]))
        gone = {version["id"] for version in described["versions"]}
        file.versions = [version for version in file.versions if str(version.id) not in gone]
        if not file.versions:
            project.files.remove(file)
    for note in content["notes"]:
        project.notes.remove(changes.child(project.notes, uuid.UUID(note["id"])))
    for photo in content["photos"]:
        project.photos.remove(changes.child(project.photos, uuid.UUID(photo["id"])))
    for link in content["links"]:
        project.links.remove(changes.child(project.links, uuid.UUID(link["id"])))
    for entry in content["prints"]:
        project.prints.remove(changes.child(project.prints, uuid.UUID(entry["id"])))
    for one in content["hardware"]:
        project.hardware.remove(changes.child(project.hardware, uuid.UUID(one["id"])))


def _move_in(entry: TrashEntry, folder: str) -> None:
    done: list[Paths] = []
    try:
        for inside, _place in _paths(entry.content):
            library.move_file((folder, *inside), (*_folder(entry), *inside))
            done.append(((folder, *inside), (*_folder(entry), *inside)))
        for note in entry.content["notes"]:
            # Its text is in the entry.
            library.delete(folder, library.NOTES, note["filename"])
        for photo in entry.content["photos"]:
            previews.forget(uuid.UUID(photo["id"]))
    except AppError:
        _undo(done)
        raise
    for name in {inside[0] for inside, _place in _paths(entry.content)} | {library.NOTES}:
        library.delete_if_empty(folder, name)


def _undo(done: list[Paths]) -> None:
    for source, target in reversed(done):
        library.move_file(target, source)


# Out of the trash


def restore(db: Session, user: User, entry_id: uuid.UUID) -> uuid.UUID:
    """Put something back where it was, and return its project."""
    entry = find(db, user, entry_id)
    project_id, title = entry.project_id, entry.title
    if entry.kind == TrashKind.PROJECT:
        _restore_project(db, user, entry_id, project_id)
    else:
        with changes.to(db, project_id) as project:
            # Read again, with the rights of who asked: both may have changed meanwhile.
            entry = find(db, user, entry_id)
            _choose_places(project, entry)
            db.commit()
            _move_out(entry, project.folder)
            with articles.alone():
                _merge(db, project, entry.content)
                db.delete(entry)
                title = f"{project.title}: {title}"
                audit.record(db, AuditAction.ITEM_RESTORED, user, detail=title)
                db.commit()
    library.delete_if_empty(library.TRASH, entry_id.hex)
    return project_id


def _restore_project(db: Session, user: User, entry_id: uuid.UUID, project_id: uuid.UUID) -> None:
    with locks.held(project_id), locks.held(locks.LIBRARY):
        db.expire_all()
        entry = find(db, user, entry_id)
        content = entry.content
        folder = content.get("place") or changes.free_folder(db, content["project"]["title"])
        library.create_folder(folder, again="place" in content)
        entry.content = {**content, "place": folder}
        db.commit()
        _move_out(entry, folder)
        project = _load(Project, content["project"], folder=folder, moving_from=None)
        known = set(db.scalars(select(User.id)))
        members = (_load(ProjectMember, member) for member in content["members"])
        project.members = [member for member in members if member.user_id in known]
        project.copies_due, project.updated_at = True, utc_now()
        with articles.alone():
            db.add(project)
            _merge(db, project, content)
            db.delete(entry)
            audit.record(db, AuditAction.ITEM_RESTORED, user, detail=entry.title)
            db.commit()
        changes.write_copies(db, project)


def _choose_places(project: Project, entry: TrashEntry) -> None:
    """Give another name to what lost its own in the meantime, and write it down."""
    here = {str(file.id): file.name for file in project.files}
    used = {names.key(name) for name in here.values()}

    def taken(name: str) -> bool:
        return names.key(name) in used or library.exists(project.folder, name)

    def photo_taken(name: str) -> bool:
        return library.exists(project.folder, library.PHOTOS, name)

    content = entry.content
    entry.content = {
        **content,
        "files": [
            {
                **file,
                "place": here.get(file["id"])
                or file.get("place")
                or names.free(file["name"], taken),
            }
            for file in content["files"]
        ],
        "photos": [
            {**photo, "place": photo.get("place") or names.free(photo["filename"], photo_taken)}
            for photo in content["photos"]
        ],
    }


def _move_out(entry: TrashEntry, folder: str) -> None:
    done: list[Paths] = []
    try:
        for inside, place in _paths(entry.content):
            library.move_file((*_folder(entry), *inside), (folder, *place))
            done.append(((*_folder(entry), *inside), (folder, *place)))
    except AppError:
        _undo(done)
        raise
    for inside, _place in _paths(entry.content):
        library.delete_if_empty(*_folder(entry), inside[0])


def _merge(db: Session, project: Project, content: Content) -> None:
    """Make the rows of an entry again, in a project that may have changed.

    Called alone with the articles, which hardware refers to.
    """
    files = {file.id: file for file in project.files}
    for described in content["files"]:
        file = files.get(uuid.UUID(described["id"]))
        if file is None:
            name = described.get("place", described["name"])
            file = _load(ProjectFile, described, name=name, moving_from=None)
            project.files.append(file)
        file.versions.extend(_load(FileVersion, version) for version in described["versions"])
        file.last_number = max(file.last_number, described["last_number"])
    used = {names.key(note.filename) for note in project.notes}
    for note in content["notes"]:
        filename = names.free(note["filename"], lambda name: names.key(name) in used)
        # Entries written before v0.3 have no history.
        history = [_load(OldNote, old) for old in note.get("history", [])]
        project.notes.append(_load(Note, note, filename=filename, history=history))
    for photo in content["photos"]:
        filename = photo.get("place", photo["filename"])
        project.photos.append(_load(Photo, photo, filename=filename))
    project.links.extend(_load(ProjectLink, link) for link in content["links"])
    # Entries written before the journal existed have none, nor those before the hardware.
    project.prints.extend(_load(Print, entry) for entry in content.get("prints", []))
    for one in content.get("hardware", []):
        article = articles.again(db, one)
        if not articles.more(project, article, one["quantity"]):
            line = _load(Hardware, one, article_id=article.id, article=article)
            project.hardware.append(line)
    db.flush()
    # Read again in the right order: an old version comes back before the recent ones.
    db.expire(project, ["files", "notes", "photos", "links", "prints", "hardware"])
    for file in files.values():
        db.expire(file, ["versions"])


# Looking into it, and emptying it


def list_visible(db: Session, user: User) -> list[tuple[TrashEntry, str | None]]:
    """What an account can bring back, the last deleted first, with the project it was in."""
    projects = {project.id: project for project in db.scalars(select(Project))}
    entries = db.scalars(select(TrashEntry).order_by(TrashEntry.id.desc()))
    return [
        (entry, None if entry.kind == TrashKind.PROJECT else projects[entry.project_id].title)
        for entry in entries
        if _allowed(entry, projects.get(entry.project_id), user)
    ]


def _allowed(entry: TrashEntry, project: Project | None, user: User) -> bool:
    """Owners bring projects back, editors what was inside. Like deleting."""
    if entry.moving:
        # Its files are still on their way.
        return False
    if entry.kind == TrashKind.PROJECT:
        members = entry.content["members"]
        given = {member["user_id"]: member["role"] for member in members}.get(str(user.id))
        return user.role == Role.ADMIN or (user.role != Role.VIEWER and given == ProjectRole.OWNER)
    return project is not None and rights.allows(rights.role_in(project, user), ProjectRole.EDITOR)


def find(db: Session, user: User, entry_id: uuid.UUID) -> TrashEntry:
    """An entry the account may act on."""
    entry = db.get(TrashEntry, entry_id)
    if entry is None or not _allowed(entry, db.get(Project, entry.project_id), user):
        raise _unknown()
    return entry


def _still_there(db: Session, entry_id: uuid.UUID) -> TrashEntry:
    """The entry, once alone: someone else may have acted on it first."""
    entry = db.get(TrashEntry, entry_id)
    if entry is None:
        raise _unknown()
    return entry


def erase(db: Session, user: User, entry_id: uuid.UUID) -> None:
    """Erase something for good, without waiting."""
    entry = find(db, user, entry_id)
    title = entry.title
    _erase(db, entry_id, entry.project_id, user)
    audit.record(db, AuditAction.ITEM_ERASED, user, detail=title)
    db.commit()


def empty(db: Session, user: User) -> None:
    """Erase everything the account can see in the trash."""
    for entry_id in [entry.id for entry, _project in list_visible(db, user)]:
        # May have gone with its project a moment ago.
        if db.get(TrashEntry, entry_id) is not None:
            erase(db, user, entry_id)


def _erase(
    db: Session, entry_id: uuid.UUID, project_id: uuid.UUID, user: User | None = None
) -> None:
    with locks.held(project_id):
        db.expire_all()
        entry = find(db, user, entry_id) if user else db.get(TrashEntry, entry_id)
        if entry is None:
            return
        going = [entry]
        if entry.kind == TrashKind.PROJECT:
            # What was deleted before the project has nowhere to go back to.
            going += db.scalars(
                select(TrashEntry).where(
                    TrashEntry.project_id == project_id, TrashEntry.id != entry_id
                )
            )
        for one in going:
            for inside, _place in _paths(one.content):
                library.delete(*_folder(one), *inside)
                library.delete_if_empty(*_folder(one), inside[0])
            library.delete_if_empty(*_folder(one))
            for file in one.content["files"]:
                for version in file["versions"]:
                    pictures.forget(uuid.UUID(version["id"]))
            db.delete(one)
        db.commit()


def purge(db: Session) -> None:
    """Finish what was interrupted, then erase what waited long enough."""
    for entry in list(db.scalars(select(TrashEntry).where(TrashEntry.moving))):
        try:
            _finish(db, entry.id, entry.project_id)
        except AppError:
            # The library is away: next time. The storage layer has logged it.
            db.rollback()
    oldest = utc_now() - timedelta(days=instance.read(db).trash_days)
    for entry in list(db.scalars(select(TrashEntry).where(TrashEntry.created_at < oldest))):
        try:
            _erase(db, entry.id, entry.project_id)
        except AppError:
            db.rollback()


def _finish(db: Session, entry_id: uuid.UUID, project_id: uuid.UUID) -> None:
    with changes.alone(db, project_id) as project:
        entry = _still_there(db, entry_id)
        if entry.kind == TrashKind.PROJECT:
            # It could be used until now: someone who left it must not come back with it, and what
            # was added must not be lost.
            entry.title, entry.content = project.title, _whole(project)
            entry.size = _weigh(entry.content)
            library.delete(project.folder, library.MANIFEST)
        _move_in(entry, project.folder)
        if entry.kind == TrashKind.PROJECT:
            _finish_project(db, entry, project)
        entry.moving = False
        db.commit()


def _unknown() -> AppError:
    return AppError(ErrorCode.NOT_FOUND, "Not in the trash, or not any more", 404)
