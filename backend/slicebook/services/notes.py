"""Notes and links of a project."""

import uuid

from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import Note, Project, ProjectLink, TrashKind, User
from slicebook.services import changes, trash
from slicebook.storage import library, names


def add(db: Session, project_id: uuid.UUID, user: User, title: str, content: str) -> Note:
    """Add a note. The library gets it as a Markdown file."""
    with changes.to(db, project_id) as project:
        note = Note(
            title=title,
            content=content,
            filename=_free_name(project, title),
            created_by=user.id,
        )
        project.notes.append(note)
    return note


def change(  # noqa: PLR0913 - the fields of a note
    db: Session,
    project_id: uuid.UUID,
    note_id: uuid.UUID,
    *,
    title: str,
    content: str,
    revision: int,
) -> Note:
    """Replace a note, unless someone else changed it since it was read."""
    with changes.to(db, project_id) as project:
        note = changes.child(project.notes, note_id)
        if note.revision != revision:
            raise AppError(ErrorCode.CHANGED_MEANWHILE, "This note changed in the meantime", 409)
        if _filename(title) != _filename(note.title):
            library.delete(project.folder, library.NOTES, note.filename)
            note.filename = _free_name(project, title)
        note.title, note.content = title, content
        note.revision += 1
    return note


def delete(db: Session, project_id: uuid.UUID, actor: User, note_id: uuid.UUID) -> None:
    """Move a note to the trash, and delete its copy in the library."""
    with changes.to(db, project_id) as project:
        note = changes.child(project.notes, note_id)
        content = trash.content_of(notes=[note])
        trash.put(db, project, actor, kind=TrashKind.NOTE, title=note.title, content=content)


def _filename(title: str) -> str:
    return names.slug(title, "note") + ".md"


def _free_name(project: Project, title: str) -> str:
    used = {names.key(note.filename) for note in project.notes}
    return names.free(
        _filename(title),
        lambda name: names.key(name) in used or library.exists(project.folder, library.NOTES, name),
    )


def add_link(db: Session, project_id: uuid.UUID, user: User, title: str, url: str) -> ProjectLink:
    """Keep an address with a project. The server never visits it."""
    with changes.to(db, project_id) as project:
        link = ProjectLink(title=title, url=url, created_by=user.id)
        project.links.append(link)
    return link


def change_link(
    db: Session, project_id: uuid.UUID, link_id: uuid.UUID, title: str, url: str
) -> ProjectLink:
    """Correct a link."""
    with changes.to(db, project_id) as project:
        link = changes.child(project.links, link_id)
        link.title, link.url = title, url
    return link


def delete_link(db: Session, project_id: uuid.UUID, actor: User, link_id: uuid.UUID) -> None:
    """Move a link to the trash."""
    with changes.to(db, project_id) as project:
        link = changes.child(project.links, link_id)
        content = trash.content_of(links=[link])
        trash.put(db, project, actor, kind=TrashKind.LINK, title=link.title, content=content)
