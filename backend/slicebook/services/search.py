"""Search in titles, descriptions, tags, designers, hardware, file names, comments, notes and links.

A home library is small: reading its texts is fast enough, and there is no index to keep right.
"""

import re
import unicodedata
import uuid
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.models import (
    Article,
    FileVersion,
    Hardware,
    Note,
    Project,
    ProjectFile,
    ProjectLink,
    ProjectMember,
    Role,
    User,
)
from slicebook.services import projects

_AROUND = 60
_LONGEST = 160
_ACCENTS = re.compile("[\u0300-\u036f]")


class HitKind(StrEnum):
    """What was found."""

    PROJECT = "project"
    FILE = "file"
    NOTE = "note"
    LINK = "link"


@dataclass(frozen=True)
class Hit:
    """Something that holds every word, alone or with its project."""

    kind: HitKind
    project: Project
    title: str
    excerpt: str
    file_id: uuid.UUID | None = None
    # What stands for the file, or for the project of the rest.
    object: tuple[FileVersion, int | None] | None = None
    cover: projects.Cover | None = None


@dataclass
class _Content:
    files: list[tuple[uuid.UUID, str, list[str]]] = field(default_factory=list)
    notes: list[tuple[str, str]] = field(default_factory=list)
    links: list[tuple[str, str]] = field(default_factory=list)
    hardware: list[str] = field(default_factory=list)


def plain(text: str) -> str:
    """Without case nor accents: "Étagère" is found with "etagere"."""
    if text.isascii():
        return text.lower()
    return _ACCENTS.sub("", unicodedata.normalize("NFD", text)).lower()


def _aligned(text: str) -> str:
    """The same, one character for one, to find a place in the text. Much slower."""
    if text.isascii():
        return text.lower()
    return "".join(plain(character)[:1] or character for character in text)


def find(db: Session, user: User, query: str, limit: int) -> list[Hit]:
    """What the account can see and that holds every word of the query, projects first."""
    words = plain(query).split()
    if not words:
        return []
    visible = select(Project).order_by(Project.updated_at.desc())
    if user.role != Role.ADMIN:
        visible = visible.join(ProjectMember).where(ProjectMember.user_id == user.id)
    contents = _read(db)
    hits: list[Hit] = []
    for project in db.scalars(visible):
        hits += _in_project(project, contents[project.id], words)
    order = list(HitKind)
    # The words in a title first, then projects before what is in them.
    hits.sort(key=lambda hit: (not _holds(hit.title, words), order.index(hit.kind)))
    return _illustrated(db, hits[:limit])


def _illustrated(db: Session, hits: list[Hit]) -> list[Hit]:
    if not hits:
        return []
    # Only for what is shown: this runs while people type.
    file_ids = {hit.file_id for hit in hits if hit.file_id}
    project_ids = {hit.project.id for hit in hits if not hit.file_id}
    files = projects.drawn(db, ProjectFile.id, ProjectFile.id.in_(file_ids))
    all_projects, covers = projects.pictures(db, ProjectFile.project_id.in_(project_ids))
    return [
        replace(hit, object=files.get(hit.file_id))
        if hit.file_id
        else replace(hit, object=all_projects.get(hit.project.id), cover=covers.get(hit.project.id))
        for hit in hits
    ]


def _read(db: Session) -> defaultdict[uuid.UUID, _Content]:
    """The texts of every project. Which ones may be seen is decided by the caller."""
    contents: defaultdict[uuid.UUID, _Content] = defaultdict(_Content)
    comments: defaultdict[uuid.UUID, list[str]] = defaultdict(list)
    for file_id, comment, sent_as in db.execute(
        select(FileVersion.file_id, FileVersion.comment, FileVersion.sent_as).order_by(
            FileVersion.number.desc()
        )
    ):
        comments[file_id] += filter(None, (comment, sent_as))
    files = select(ProjectFile.project_id, ProjectFile.id, ProjectFile.name)
    for project_id, file_id, name in db.execute(files.order_by(ProjectFile.id)):
        contents[project_id].files.append((file_id, name, comments[file_id]))
    for project_id, title, content in db.execute(
        select(Note.project_id, Note.title, Note.content).order_by(Note.id)
    ):
        contents[project_id].notes.append((title, content))
    for project_id, title, url in db.execute(
        select(ProjectLink.project_id, ProjectLink.title, ProjectLink.url).order_by(ProjectLink.id)
    ):
        contents[project_id].links.append((title, url))
    hardware = select(Hardware.project_id, Article.name, Article.reference).join(Article)
    for project_id, *said in db.execute(hardware.order_by(Hardware.id)):
        contents[project_id].hardware += filter(None, said)
    return contents


def _in_project(project: Project, content: _Content, words: list[str]) -> Iterator[Hit]:
    texts = (
        project.title,
        project.description,
        *project.tags,
        project.designer,
        *content.hardware,
    )
    if _holds(" ".join(texts), words):
        excerpt = (
            _excerpt(project.description, words)
            or _excerpt(", ".join(content.hardware), words)
            or _excerpt(project.designer, words)
            or ", ".join(project.tags)
        )
        yield Hit(HitKind.PROJECT, project, project.title, excerpt)
    # "lamp arm" finds the arm of the lamp: one word may be in the title of the project.
    named = plain(" ".join((project.title, *project.tags)))
    left = [word for word in words if word not in named]
    if not left:
        return
    for file_id, name, comments in content.files:
        if _holds(" ".join((name, *comments)), left):
            yield Hit(HitKind.FILE, project, name, _excerpt(" ".join(comments), left), file_id)
    for title, text in content.notes:
        if _holds(f"{title} {text}", left):
            yield Hit(HitKind.NOTE, project, title, _excerpt(text, left))
    for title, url in content.links:
        if _holds(f"{title} {url}", left):
            yield Hit(HitKind.LINK, project, title, url)


def _holds(text: str, words: list[str]) -> bool:
    simple = plain(text)
    return all(word in simple for word in words)


def _excerpt(text: str, words: list[str]) -> str:
    """The few words around the first one that was found."""
    line = " ".join(text.split())
    simple = _aligned(line)
    found = [at for word in words if (at := simple.find(word)) >= 0]
    if not found:
        return ""
    start = max(0, min(found) - _AROUND)
    # Not in the middle of a word.
    start = line.find(" ", start) + 1 if start else 0
    end = start + _LONGEST
    return ("..." if start else "") + line[start:end].strip() + ("..." if end < len(line) else "")
