"""Changing a project: one change at a time, saved, then copied to the library (docs/adr/0004).

The database is right, and the copies follow it: notes as Markdown, and _slicebook.json for what
file names cannot say. A copy that could not be written, because the share was away, is written
later. No name of a person goes there, except the designer of a model that someone wrote down.
"""

import json
import uuid
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from slicebook.core.database import open_database
from slicebook.core.errors import AppError, ErrorCode
from slicebook.core.logging import get_logger
from slicebook.models import Article, Base, Hardware, Project, ProjectFile
from slicebook.models.base import utc_now
from slicebook.services import rights
from slicebook.storage import library, locks, names

logger = get_logger(__name__)

# Of _slicebook.json. An older Slicebook refuses a higher number (services/imports.py), and loses
# without a word what it does not know: the number goes up with each thing that is added.
# 2: who designed the model, its licence and its page.
# 3: what is known of each article, whose price is now the one of a pack.
FORMAT = 3


@contextmanager
def alone(db: Session, project_id: uuid.UUID) -> Iterator[Project]:
    """Work on a project while nobody else does, on fresh data and with a role that still counts."""
    with locks.held(project_id):
        # What was read before waiting may be out of date.
        db.expire_all()
        project = db.get(Project, project_id)
        if project is None:
            raise AppError(ErrorCode.NOT_FOUND, "Unknown project", 404)
        rights.check_again(db, project)
        yield project


@contextmanager
def to(db: Session, project_id: uuid.UUID) -> Iterator[Project]:
    """Change a project. The change is saved at the end of the block, if nothing failed."""
    with alone(db, project_id) as project:
        yield project
        project.updated_at = utc_now()
        project.copies_due = True
        db.commit()
        write_copies(db, project)


def free_folder(db: Session, title: str) -> str:
    """The folder of a new project, or of a renamed one. Called with the lock of the library."""
    used = {
        names.key(folder)
        for row in db.execute(select(Project.folder, Project.moving_from))
        for folder in row
        if folder
    }
    return names.free(
        folder_name(title), lambda name: names.key(name) in used or library.exists(name)
    )


def folder_name(title: str) -> str:
    """The name that a title gives to a folder."""
    return names.slug(title, "project")


def child[T: Base](of_project: Iterable[T], item_id: uuid.UUID) -> T:
    """One item of a project, or a "not found" error."""
    for item in of_project:
        if item.id == item_id:
            return item
    raise AppError(ErrorCode.NOT_FOUND, "Unknown item", 404)


def catch_up_later() -> None:
    """The same as below, once an answer is on its way: many projects may have the same price."""
    with open_database() as db:
        catch_up(db)


def catch_up(db: Session) -> None:
    """Finish the renames that were interrupted, then write the copies that are late."""
    late = select(Project.id).where(Project.moving_from.is_not(None) | Project.copies_due)
    moving = select(ProjectFile.project_id).where(ProjectFile.moving_from.is_not(None))
    for project_id in {*db.scalars(late), *db.scalars(moving)}:
        with locks.held(project_id):
            db.expire_all()
            project = db.get(Project, project_id)
            if project is None:
                continue
            try:
                _repair(db, project)
            except Exception as exc:
                # This runs at each start: one project must not keep the others, and the whole
                # application, from starting.
                db.rollback()
                logger.error(
                    "the copies of a project failed", error=type(exc).__name__, exc_info=exc
                )


def _repair(db: Session, project: Project) -> None:
    try:
        if project.moving_from:
            library.move((project.moving_from,), (project.folder,))
            project.moving_from = None
        for file in project.files:
            if file.moving_from:
                library.move((project.folder, file.moving_from), (project.folder, file.name))
                file.moving_from = None
    except AppError:
        # The library is away: next time. The storage layer has logged it.
        db.rollback()
        return
    db.commit()
    write_copies(db, project)


def write_copies(db: Session, project: Project) -> None:
    """Write the copies of a project. Called with its lock, once the change is saved."""
    # Those do not wait for the project: they may have changed since it was read.
    needed = select(Article).join(Hardware).where(Hardware.project_id == project.id)
    db.scalars(needed.execution_options(populate_existing=True)).all()
    try:
        for note in project.notes:
            _copy(note.content, project.folder, library.NOTES, note.filename)
        described = json.dumps(_describe(project), ensure_ascii=False, indent=2) + "\n"
        _copy(described, project.folder, library.MANIFEST)
    except AppError:
        return
    # Not a change of the project: its date stays the same.
    db.execute(
        update(Project)
        .where(Project.id == project.id)
        .values(copies_due=False, updated_at=Project.updated_at)
    )
    db.commit()


def _copy(text: str, *parts: str) -> None:
    content = text.encode()
    if library.read(*parts) != content:
        library.write(content, *parts)


def _describe(project: Project) -> dict[str, Any]:
    numbers = {
        str(version.id): {"name": file.name, "number": version.number}
        for file in project.files
        for version in file.versions
    }
    return {
        "format": FORMAT,
        "title": project.title,
        "description": project.description,
        "status": project.status,
        "tags": project.tags,
        "designer": project.designer,
        "license": project.license,
        "origin": project.origin,
        "cover": next(
            (
                {kind: name}
                for kind, item_id, name in (
                    *(("file", file.id, file.name) for file in project.files),
                    *(("photo", photo.id, photo.filename) for photo in project.photos),
                )
                if item_id == project.cover
            ),
            None,
        ),
        "created_at": date(project.created_at),
        "files": [
            {
                "name": file.name,
                "role": file.role,
                "color": file.color,
                "good": file.chosen.number if file.chosen else None,
                "quantity": file.quantity,
                "yields": file.yields,
                "versions": [
                    {
                        "number": version.number,
                        "file": version.filename,
                        "sent_as": version.sent_as,
                        "side": version.side,
                        "size": version.size,
                        "sha256": version.sha256,
                        "comment": version.comment,
                        "sources": [numbers[one] for one in version.sources if one in numbers],
                        "details": version.details,
                        "created_at": date(version.created_at),
                    }
                    for version in file.versions
                ],
            }
            for file in project.files
        ],
        "notes": [
            {"title": note.title, "file": note.filename, "created_at": date(note.created_at)}
            for note in project.notes
        ],
        "photos": [
            {"caption": photo.caption, "file": photo.filename, "framing": photo.framing}
            for photo in project.photos
        ],
        "prints": [
            {
                "printed_at": date(entry.printed_at),
                "result": entry.result,
                "cause": entry.cause,
                "file": entry.file_name,
                "number": entry.number,
                "plate": entry.plate,
                "printer": entry.printer,
                "seconds": entry.seconds,
                "grams": entry.grams,
                "failed_pieces": entry.failed_pieces,
                "lost": entry.lost,
                "spools": [
                    {name: used[name] for name in ("name", "material", "color", "grams")}
                    | ({"look": used["look"]} if used.get("look") else {})
                    for used in entry.spools
                    if used["grams"]
                ],
                "cost": entry.cost,
                "notes": entry.notes,
                "photos": [
                    photo.filename for photo in project.photos if photo.print_id == entry.id
                ],
            }
            for entry in project.prints
        ],
        "links": [{"title": link.title, "url": link.url} for link in project.links],
        "hardware": [
            {"name": one.name, "quantity": one.quantity, **describe_article(one.article)}
            for one in project.hardware
        ],
    }


def describe_article(article: Article) -> dict[str, Any]:
    """What is known of an article besides its name, for who does not know it."""
    return {
        "price": article.price,
        "pack": article.pack,
        "reference": article.reference,
        "link": article.link,
        "category": article.category.name if article.category else "",
        "shape": article.category.shape if article.category else None,
    }


def date(value: datetime) -> str:
    """A date as the library writes it."""
    return value.isoformat(timespec="seconds")
