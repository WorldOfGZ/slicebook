"""Where a content is already, so that nobody keeps the same file twice without knowing."""

import hashlib
import uuid
from collections.abc import Collection
from dataclasses import dataclass

from sqlalchemy import ColumnElement, select, true
from sqlalchemy.orm import Session

from slicebook.models import (
    FileVersion,
    Project,
    ProjectFile,
    ProjectMember,
    ProjectRole,
    Role,
    User,
)
from slicebook.services import uploads
from slicebook.storage import disk


@dataclass(frozen=True)
class Place:
    """A project where a file can go, or is already."""

    project: Project
    # The file that gets it as a version. Without one, it is a file of its own.
    file: ProjectFile | None = None
    number: int | None = None

    def is_of(self, user: User) -> bool:
        """Whether someone made this project, and not only got into it: anyone can be let in."""
        return self.project.created_by == user.id


def open_to(user: User, *roles: ProjectRole) -> ColumnElement[bool]:
    """Only the projects where someone has one of these roles. Administrators have them all."""
    if user.role == Role.ADMIN:
        return true()
    member = select(ProjectMember.project_id).where(
        ProjectMember.user_id == user.id, ProjectMember.role.in_(roles)
    )
    return Project.id.in_(member)


def known(
    db: Session,
    user: User,
    hashes: Collection[str],
    near: uuid.UUID | None = None,
    *,
    only: uuid.UUID | None = None,
) -> dict[str, Place]:
    """Where each content is already, among what someone can see, or in ``only`` this project.

    The first place it got, unless the project ``near`` has it too.
    """
    rows = db.execute(
        select(FileVersion, ProjectFile, Project)
        .join(ProjectFile, FileVersion.file_id == ProjectFile.id)
        .join(Project, ProjectFile.project_id == Project.id)
        .where(FileVersion.sha256.in_(hashes), *_seen(user, only))
        .order_by(Project.id == near, FileVersion.id.desc())
    )
    return {version.sha256: Place(project, file, version.number) for version, file, project in rows}


def _seen(user: User, only: uuid.UUID | None) -> list[ColumnElement[bool]]:
    here = [] if only is None else [Project.id == only]
    return [open_to(user, *ProjectRole), *here]


def of_upload(
    db: Session, project_id: uuid.UUID, user: User, upload_id: uuid.UUID, *, alone: bool = False
) -> Place | None:
    """Where the content of a complete upload is already, before it is added.

    ``alone``: whoever asks may not learn anything of the other projects.
    """
    only = project_id if alone else None
    upload, path = uploads.complete(db, project_id, user, upload_id)
    # Reading a large file takes a while, and no other one has its size most of the time. Only among
    # what they see: the time that the answer takes would tell the rest.
    alike = (
        select(FileVersion.id)
        .join(ProjectFile, FileVersion.file_id == ProjectFile.id)
        .join(Project, ProjectFile.project_id == Project.id)
        .where(FileVersion.size == upload.size, *_seen(user, only))
    )
    if db.scalar(alike.limit(1)) is None:
        return None
    with disk.reported(), path.open("rb") as content:
        digest = hashlib.file_digest(content, "sha256").hexdigest()
    return known(db, user, [digest], near=project_id, only=only).get(digest)
