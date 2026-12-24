"""The print journal: optional, and only what people write down (docs/adr/0012)."""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, fields
from datetime import datetime
from itertools import islice
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import (
    Cause,
    FileRole,
    FileVersion,
    Photo,
    Print,
    Project,
    ProjectFile,
    ProjectMember,
    Result,
    Role,
    TrashKind,
    User,
)
from slicebook.services import changes, costs, instance, printers, spools, trash


@dataclass(frozen=True)
class Written:
    """What someone says about a print."""

    printed_at: datetime
    result: Result
    cause: Cause | None
    plate: int | None
    printer: str
    seconds: int | None
    grams: float | None
    notes: str
    # Of a partial print: what the printer calls the objects that failed, and how much is lost.
    failed_pieces: list[str]
    lost: float | None
    # None: say nothing of the spools.
    spools: list[spools.Chosen] | None = None


type Printed = tuple[uuid.UUID, int] | None


def check_on(db: Session) -> None:
    """Refuse when the journal is switched off."""
    if not instance.read(db).print_journal:
        raise AppError(ErrorCode.JOURNAL_OFF, "The print journal is switched off", 409)


def add(  # noqa: PLR0913, PLR0917 - a print, and where it comes from
    db: Session,
    project_id: uuid.UUID,
    user: User,
    printed: Printed,
    written: Written,
    offer: uuid.UUID | None = None,
) -> Print:
    """Write a print down. The offer that a printer made of it is then answered."""
    check_on(db)
    known, shelf = spools.known(db, written.spools or ()), costs.shelf(db)
    with changes.to(db, project_id) as project:
        entry = Print(created_by=user.id, spools=[])
        _fill(entry, written, known)
        _tie(entry, project, printed)
        _name_pieces(entry, project, written.failed_pieces)
        entry.cost = costs.of_print(db, entry, _details(project, entry), shelf)
        project.prints.append(entry)
        if offer:
            printers.accepted(db, user, offer)
    return entry


def change(
    db: Session, project_id: uuid.UUID, print_id: uuid.UUID, printed: Printed, written: Written
) -> Print:
    """Correct what was written."""
    check_on(db)
    known, shelf = spools.known(db, written.spools or ()), costs.shelf(db)
    with changes.to(db, project_id) as project:
        entry = changes.child(project.prints, print_id)
        _fill(entry, written, known)
        # A version that is gone cannot be chosen again: the print keeps what it knows.
        if printed is not None or _exists(project, entry.version_id):
            _tie(entry, project, printed)
        _name_pieces(entry, project, written.failed_pieces)
        entry.cost = costs.of_print(db, entry, _details(project, entry), shelf)
    return entry


def price(db: Session, project_id: uuid.UUID) -> None:
    """Give a cost to the prints that have none, with the prices of today. The others keep theirs.

    They were written down while nothing worked costs out.
    """
    check_on(db)
    shelf = costs.shelf(db)
    with changes.to(db, project_id) as project:
        for entry in project.prints:
            if entry.cost is None:
                entry.cost = costs.of_print(db, entry, _details(project, entry), shelf)


def _fill(entry: Print, written: Written, known: spools.AtHand | None) -> None:
    for field in fields(written):
        if field.name not in {"failed_pieces", "spools"}:
            setattr(entry, field.name, getattr(written, field.name))
    if entry.lost is not None and entry.grams:
        entry.lost = min(entry.lost, entry.grams)
    # Without an integration that knows the spools, those of a print stay as they are.
    if written.spools is not None and known:
        entry.spools = spools.merge(entry.spools, written.spools, known)


def restore(project: Project, user: User, known: dict[str, Any]) -> Print:
    """Add a print that an export describes. Called while the project is being changed."""
    entry = Print(id=uuid.uuid7(), created_by=user.id, **known)
    project.prints.append(entry)
    return entry


def _tie(entry: Print, project: Project, printed: Printed) -> None:
    if printed is None:
        entry.version_id = entry.file_name = entry.number = None
        return
    file_id, number = printed
    file = changes.child(project.files, file_id)
    version = next((one for one in file.versions if one.number == number), None)
    if version is None:
        raise AppError(ErrorCode.NOT_FOUND, "Unknown version", 404)
    entry.version_id, entry.file_name, entry.number = version.id, file.name, number


def _name_pieces(entry: Print, project: Project, labels: list[str]) -> None:
    """Keep the names of what failed, with the print: its version may go."""
    names = {piece["label"]: piece["name"] for piece in entry.failed_pieces or ()}
    for plate in (_details(project, entry) or {}).get("plates", []):
        names |= {piece["label"]: piece["name"] for piece in plate.get("pieces", [])}
    if unknown := set(labels) - set(names):
        raise AppError(ErrorCode.NOT_FOUND, f"Unknown objects: {len(unknown)}", 404)
    entry.failed_pieces = [
        {"label": label, "name": names[label]} for label in dict.fromkeys(labels)
    ]


def _exists(project: Project, version_id: uuid.UUID | None) -> bool:
    return version_id is None or _version(project, version_id) is not None


def _version(project: Project, version_id: uuid.UUID | None) -> FileVersion | None:
    versions = (version for file in project.files for version in file.versions)
    return next((version for version in versions if version.id == version_id), None)


def _details(project: Project, entry: Print) -> dict[str, Any] | None:
    """What the file says that was printed, while it is there."""
    version = _version(project, entry.version_id)
    return version.details if version else None


def delete(db: Session, project_id: uuid.UUID, actor: User, print_id: uuid.UUID) -> None:
    """Move a print to the trash, with its photos."""
    with changes.to(db, project_id) as project:
        entry = changes.child(project.prints, print_id)
        shown = [photo for photo in project.photos if photo.print_id == entry.id]
        title = entry.printed_at.date().isoformat()
        if entry.file_name:
            title = f"{entry.file_name}, v{entry.number}, {title}"
        content = trash.content_of(prints=[entry], photos=shown)
        trash.put(db, project, actor, kind=TrashKind.PRINT, title=title, content=content)


def _visible[*Columns](query: Select[*Columns], user: User) -> Select[*Columns]:
    if user.role == Role.ADMIN:
        return query
    return query.join(ProjectMember, ProjectMember.project_id == Project.id).where(
        ProjectMember.user_id == user.id
    )


def recent(  # noqa: PLR0913 - the filters of a list
    db: Session,
    user: User,
    *,
    before: datetime | None = None,
    result: Result | None = None,
    spool: str | None = None,
    limit: int,
) -> Sequence[tuple[Print, Project]]:
    """The prints of every project the account can see, the last ones first."""
    if not instance.read(db).print_journal:
        return []
    query = _visible(select(Print, Project).join(Project), user)
    if before:
        query = query.where(Print.printed_at < before)
    if result:
        query = query.where(Print.result == result)
    query = query.order_by(Print.printed_at.desc(), Print.id.desc())
    if spool is None:
        return [(entry, project) for entry, project in db.execute(query.limit(limit))]
    source = spools.source(db)
    # A journal is small: reading it is faster than keeping an index of its spools right.
    found = (
        (entry, project)
        for entry, project in db.execute(query)
        if any(used["id"] == spool and used["source"] == source for used in entry.spools)
    )
    return list(islice(found, limit))


def visible(db: Session, user: User) -> Sequence[Print]:
    """Every print that the account can see, the first ones first."""
    query = _visible(select(Print).join(Project), user)
    return db.scalars(query.order_by(Print.printed_at, Print.id)).all()


def versions_of(
    db: Session, entries: Sequence[Print]
) -> dict[uuid.UUID | None, tuple[uuid.UUID, int]]:
    """The file and the number of what was printed, by version. One that is gone is not there."""
    wanted = {entry.version_id for entry in entries if entry.version_id}
    query = select(FileVersion.id, FileVersion.file_id, FileVersion.number)
    rows = db.execute(query.where(FileVersion.id.in_(wanted)))
    return {version_id: (file_id, number) for version_id, file_id, number in rows}


def printed(db: Session, entries: Sequence[Print]) -> dict[uuid.UUID | None, FileVersion]:
    """What was printed, by version. One that is gone is not there."""
    wanted = {entry.version_id for entry in entries if entry.version_id}
    return {
        one.id: one for one in db.scalars(select(FileVersion).where(FileVersion.id.in_(wanted)))
    }


def photos_of(
    db: Session, entries: Sequence[Print]
) -> defaultdict[uuid.UUID | None, list[uuid.UUID]]:
    """The photos of each print."""
    found: defaultdict[uuid.UUID | None, list[uuid.UUID]] = defaultdict(list)
    query = select(Photo.print_id, Photo.id).order_by(Photo.id)
    for print_id, photo_id in db.execute(
        query.where(Photo.print_id.in_([entry.id for entry in entries]))
    ):
        found[print_id].append(photo_id)
    return found


def any_visible(db: Session, user: User) -> bool:
    """Whether the account has a use for the journal."""
    query = _visible(select(Print.id).join(Project), user)
    return db.scalar(query.limit(1)) is not None


@dataclass(frozen=True)
class Failed:
    """Which part of the prints failed, in percent, and how many prints say so."""

    share: int
    prints: int


# With fewer, one that fails says nothing of the next ones.
_ENOUGH = 10


def failed(db: Session, user: User) -> Failed | None:
    """How often prints fail, once enough were written down."""
    if not instance.read(db).print_journal:
        return None
    lost = func.count(Print.id).filter(Print.result == Result.FAILED)
    query = select(func.count(Print.id), lost).select_from(Print).join(Project)
    prints, bad = db.execute(_visible(query, user)).one()
    return Failed(round(100 * bad / prints), prints) if prints >= _ENOUGH else None


def recent_versions(
    db: Session, user: User, limit: int, role: FileRole | None = None
) -> Sequence[tuple[FileVersion, ProjectFile, Project]]:
    """The last version of the files that changed last, one line for each file."""
    # Identifiers grow with time.
    last = select(func.max(FileVersion.id)).group_by(FileVersion.file_id)
    query = _visible(
        select(FileVersion, ProjectFile, Project)
        .join(ProjectFile, FileVersion.file_id == ProjectFile.id)
        .join(Project, ProjectFile.project_id == Project.id)
        .where(FileVersion.id.in_(last)),
        user,
    )
    if role:
        query = query.where(ProjectFile.role == role)
    # An imported file is as old as it says, and not as its import.
    latest = query.order_by(FileVersion.created_at.desc(), FileVersion.id.desc())
    return [(version, file, project) for version, file, project in db.execute(latest.limit(limit))]
