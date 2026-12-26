"""What people want to print next: one list, for everyone who sees the projects (docs/adr/0045).

It is a reminder and never a queue: nothing goes to a printer, and no filament is set aside.
"""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import FileVersion, Planned, Print, Project, ProjectFile, Result, User
from slicebook.services import changes, instance, rights

# As many as one line may ask for.
MOST = 99
# The browser gives the date of a print to the minute.
_MINUTE = timedelta(minutes=1)


@dataclass(frozen=True)
class Found:
    """A line of the list, with what it is about."""

    planned: Planned
    version: FileVersion
    file: ProjectFile
    project: Project


def add(  # noqa: PLR0913, PLR0917 - what to print, how many times, and who asks
    db: Session,
    project_id: uuid.UUID,
    user: User,
    wanted: tuple[uuid.UUID, int],
    plate: int | None,
    copies: int,
) -> Planned:
    """Put a version on the list. One that is there already is wanted more times."""
    instance.check_journal(db)
    file_id, number = wanted
    with changes.alone(db, project_id) as project:
        file = changes.child(project.files, file_id)
        version = next((one for one in file.versions if one.number == number), None)
        if version is None:
            raise AppError(ErrorCode.NOT_FOUND, "Unknown version", 404)
        plate = _plate_of(version, plate)
        same = Planned.plate.is_not_distinct_from(plate)
        query = select(Planned).where(Planned.version_id == version.id, same)
        line = db.scalar(query)
        if line is None:
            line = Planned(version_id=version.id, plate=plate, copies=0, created_by=user.id)
            db.add(line)
        line.copies = min(MOST, line.copies + copies)
        db.commit()
    return line


def _plate_of(version: FileVersion, asked: int | None) -> int | None:
    """Which plate to print, when there is a choice."""
    numbers = {one["number"] for one in (version.details or {}).get("plates", [])}
    if len(numbers) <= 1:
        return None
    if asked not in numbers:
        raise AppError(ErrorCode.NOT_FOUND, "This version has several plates: say which one", 404)
    return asked


def change(db: Session, project_id: uuid.UUID, planned_id: uuid.UUID, copies: int) -> Planned:
    """Say how many times it is still to be printed."""
    instance.check_journal(db)
    with changes.alone(db, project_id) as project:
        line = changes.child(of(db, project), planned_id)
        line.copies = copies
        db.commit()
    return line


def remove(db: Session, project_id: uuid.UUID, planned_id: uuid.UUID) -> None:
    """Take a line off the list. There is nothing to bring back: it is added again in a click."""
    instance.check_journal(db)
    with changes.alone(db, project_id) as project:
        db.delete(changes.child(of(db, project), planned_id))
        db.commit()


def of(db: Session, project: Project) -> Sequence[Planned]:
    """What is on the list for a project, the first asked for first."""
    query = select(Planned).join(FileVersion).join(ProjectFile)
    return db.scalars(query.where(ProjectFile.project_id == project.id).order_by(Planned.id)).all()


def visible(db: Session, user: User) -> list[Found]:
    """The whole list, as far as the account sees its projects, the first asked for first."""
    if not instance.read(db).print_journal:
        return []
    query = (
        select(Planned, FileVersion, ProjectFile, Project)
        .join(FileVersion, Planned.version_id == FileVersion.id)
        .join(ProjectFile, FileVersion.file_id == ProjectFile.id)
        .join(Project, ProjectFile.project_id == Project.id)
        .order_by(Planned.id)
    )
    return [Found(*row) for row in db.execute(rights.visible(query, user))]


def any_visible(db: Session, user: User) -> bool:
    """Whether the account has something to print."""
    query = select(Planned.id).join(FileVersion).join(ProjectFile).join(Project)
    return db.scalar(rights.visible(query, user).limit(1)) is not None


def last_prints(db: Session, found: Iterable[Found]) -> dict[uuid.UUID, Print]:
    """For each line, the print that tells the most: the last good one, or else the last one."""
    lines = {one.planned.id: one.planned for one in found}
    query = select(Print).where(Print.version_id.in_({one.version_id for one in lines.values()}))
    told: dict[uuid.UUID, Print] = {}
    for entry in db.scalars(query.order_by(Print.printed_at.desc(), Print.id.desc())):
        for line in lines.values():
            if line.version_id != entry.version_id or line.plate not in {None, entry.plate}:
                continue
            known = told.setdefault(line.id, entry)
            if entry.result == Result.SUCCESS and known.result != Result.SUCCESS:
                told[line.id] = entry
    return told


def came_out(db: Session, project: Project, entry: Print) -> None:
    """Count a print that went well, once. Called while the project is being changed.

    What was printed is a file, whatever its version, and each of those that it was sliced from.
    """
    if entry.result != Result.SUCCESS or entry.version_id is None:
        return
    versions = {one.id: one for file in project.files for one in file.versions}
    printed = versions.get(entry.version_id)
    if printed is None:
        return
    lines = [one for one in of(db, project) if entry.printed_at > one.created_at - _MINUTE]
    made = [versions[uuid.UUID(one)] for one in printed.sources if uuid.UUID(one) in versions]
    for file_id in {printed.file_id, *(one.file_id for one in made)}:
        # Of a file that it was sliced from, nothing says which plate it was.
        plate = entry.plate if file_id == printed.file_id else None
        its = [
            line
            for line in lines
            if versions[line.version_id].file_id == file_id and line.plate in {None, plate}
        ]
        # The very version comes before another one of the same file.
        its.sort(key=lambda line: line.version_id not in {printed.id, *(one.id for one in made)})
        for line in its[:1]:
            line.copies -= 1
            if line.copies < 1:
                db.delete(line)
