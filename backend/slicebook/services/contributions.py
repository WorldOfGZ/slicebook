"""What an account left in the instance, for its export: every row says who made it.

A person may ask for all of them (docs/PRIVACY.md). Where they do not see a project any more, its
words are left out: others may have changed them since.
"""

import uuid
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.models import (
    AccountLink,
    Article,
    ArticleCategory,
    FileVersion,
    Hardware,
    Note,
    Photo,
    Planned,
    Print,
    Printer,
    Project,
    ProjectFile,
    ProjectLink,
    ProjectMember,
    Setting,
    TrashEntry,
    TrashKind,
    Upload,
    User,
)
from slicebook.services import rights, trash


class Kind(StrEnum):
    """What someone did, or made."""

    PROJECT = "project"
    FILE = "file"
    VERSION = "version"
    NOTE = "note"
    PHOTO = "photo"
    LINK = "link"
    PRINT = "print"
    HARDWARE = "hardware"
    PLANNED = "planned"
    # Someone was let into a project.
    ACCESS = "access"
    # Something was put in the trash.
    DELETION = "deletion"
    # An upload that is not complete.
    UPLOAD = "upload"
    # Of the whole instance.
    ARTICLE = "article"
    CATEGORY = "category"
    ACCOUNT = "account"
    INVITATION = "invitation"
    PRINTER = "printer"
    SETTING = "setting"


@dataclass(frozen=True)
class Contribution:
    """Something that has the account for its author."""

    kind: Kind
    created_at: datetime
    # Nothing when it is about no project, or about one that the account does not see.
    project: str | None = None
    name: str = ""
    # What was written with it, as it is now.
    text: str = ""
    in_trash: bool = False


# Which columns say what a row is, and what was written with it.
type Words = tuple[str, str]

# What a project holds, under the names that the trash gives it.
_HELD: dict[str, tuple[Kind, type[Any], Words]] = {
    "notes": (Kind.NOTE, Note, ("title", "content")),
    "photos": (Kind.PHOTO, Photo, ("", "caption")),
    "links": (Kind.LINK, ProjectLink, ("title", "url")),
    "prints": (Kind.PRINT, Print, ("file_name", "notes")),
    "hardware": (Kind.HARDWARE, Hardware, ("name", "")),
    "members": (Kind.ACCESS, ProjectMember, ("", "")),
}
_PROJECT: Words = ("title", "description")
_FILE: Words = ("name", "")
# The name of a version is made of the one of its file, and of its number.
_VERSION: Words = ("named", "comment")
_PLANNED: Words = ("named", "")
_OF_THE_INSTANCE: dict[Kind, type[Any]] = {
    Kind.UPLOAD: Upload,
    Kind.ACCOUNT: User,
    Kind.INVITATION: AccountLink,
    Kind.PRINTER: Printer,
    Kind.SETTING: Setting,
}
# Every account sees them.
_SHARED: dict[Kind, type[Any]] = {Kind.ARTICLE: Article, Kind.CATEGORY: ArticleCategory}


def of(db: Session, user: User) -> list[Contribution]:
    """Everything that has the account for its author, the oldest first."""
    deleted = (replace(one, in_trash=True) for one in _in_the_trash(db, user))
    found = [*_in_projects(db, user), *deleted, *_in_the_instance(db, user)]
    return sorted(found, key=lambda one: one.created_at)


def _say(kind: Kind, row: Mapping[str, Any], project: str | None, words: Words) -> Contribution:
    """A row, with its words when the account sees the project."""
    made = row["created_at"]
    name, text = ((row[column] or "") if column and project is not None else "" for column in words)
    return Contribution(
        kind=kind,
        # Text in the trash.
        created_at=datetime.fromisoformat(made) if isinstance(made, str) else made,
        project=project,
        name=name,
        text=text,
    )


def _read(row: Any, words: Words) -> dict[str, Any]:
    return {column: getattr(row, column) for column in ("created_at", *words) if column}


def _in_projects(db: Session, user: User) -> Iterator[Contribution]:
    query = rights.visible(select(Project.id, Project.title), user)
    titles: dict[uuid.UUID, str] = {project_id: title for project_id, title in db.execute(query)}
    for project in db.scalars(select(Project).where(Project.created_by == user.id)):
        yield _say(Kind.PROJECT, _read(project, _PROJECT), titles.get(project.id), _PROJECT)
    for kind, model, words in (*_HELD.values(), (Kind.FILE, ProjectFile, _FILE)):
        for row in db.scalars(select(model).where(model.created_by == user.id)):
            yield _say(kind, _read(row, words), titles.get(row.project_id), words)
    versions = select(FileVersion, FileVersion.number, ProjectFile.name, ProjectFile.project_id)
    planned = select(Planned, FileVersion.number, ProjectFile.name, ProjectFile.project_id)
    for kind, rows, words in (
        (Kind.VERSION, versions.where(FileVersion.created_by == user.id), _VERSION),
        (
            Kind.PLANNED,
            planned.join(FileVersion, Planned.version_id == FileVersion.id).where(
                Planned.created_by == user.id
            ),
            _PLANNED,
        ),
    ):
        for row, number, name, project_id in db.execute(
            rows.join(ProjectFile, FileVersion.file_id == ProjectFile.id)
        ):
            told = {**vars(row), "named": f"{name}, v{number}"}
            yield _say(kind, told, titles.get(project_id), words)


def _in_the_trash(db: Session, user: User) -> Iterator[Contribution]:
    """What the account made and that was deleted, by itself or not, and what it deleted."""
    seen = {
        entry.id: entry.title if project is None else project
        for entry, project in trash.list_visible(db, user)
    }
    author = str(user.id)
    for entry in db.scalars(select(TrashEntry)):
        project, content = seen.get(entry.id), entry.content
        if entry.created_by == user.id:
            yield _say(Kind.DELETION, vars(entry), project, ("title", ""))
        for kind, row, words in _held(entry.kind, content):
            if row["created_by"] == author:
                yield _say(kind, row, project, words)


def _held(kind: TrashKind, content: trash.Content) -> Iterator[tuple[Kind, trash.Content, Words]]:
    """The rows of an entry of the trash."""
    if kind == TrashKind.PROJECT:
        yield Kind.PROJECT, content["project"], _PROJECT
    for name, (held, _model, words) in _HELD.items():
        # Entries written before a kind existed do not have it.
        yield from ((held, row, words) for row in content.get(name, []))
    for file in content["files"]:
        if kind != TrashKind.VERSION:
            # Otherwise the file is still where it was.
            yield Kind.FILE, file, _FILE
        for version in file["versions"]:
            told = {**version, "named": f"{file['name']}, v{version['number']}"}
            yield Kind.VERSION, told, _VERSION


def _in_the_instance(db: Session, user: User) -> Iterator[Contribution]:
    """When, and nothing else where the names are those of other people, or of the instance."""
    for kind, model in _SHARED.items():
        for row in db.scalars(select(model).where(model.created_by == user.id)):
            yield Contribution(kind=kind, created_at=row.created_at, name=row.name)
    for kind, model in _OF_THE_INSTANCE.items():
        dates = select(model.created_at).where(model.created_by == user.id)
        yield from (Contribution(kind=kind, created_at=date) for date in db.scalars(dates))
