"""Projects, what they contain, and who may work on them."""

import uuid
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from slicebook.models.account import User, text_enum
from slicebook.models.base import Base

_FOLDER = String(120)


class ProjectStatus(StrEnum):
    """Where a project stands."""

    IDEA = "idea"
    ACTIVE = "active"
    DONE = "done"
    ARCHIVED = "archived"


class ProjectRole(StrEnum):
    """What someone may do in one project, each level including the previous one."""

    VIEWER = "viewer"
    EDITOR = "editor"
    OWNER = "owner"


class FileRole(StrEnum):
    """What a file is for."""

    SOURCE = "source"
    MESH = "mesh"
    SLICED = "sliced"
    OTHER = "other"


class Analysis(StrEnum):
    """Whether what a file says about itself was read (services/analysis.py)."""

    NONE = "none"
    PENDING = "pending"
    DONE = "done"
    FAILED = "failed"


class Project(Base):
    """What someone wants to print, with everything needed to print it again."""

    __tablename__ = "projects"

    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[ProjectStatus] = mapped_column(text_enum(ProjectStatus))
    # Its folder in the library.
    folder: Mapped[str] = mapped_column(_FOLDER, unique=True)
    # Where the folder still is while it is being renamed (docs/adr/0004).
    moving_from: Mapped[str | None] = mapped_column(_FOLDER, default=None)
    # Whether _slicebook.json and the notes of the library still have to be written.
    copies_due: Mapped[bool] = mapped_column(default=True)

    members: Mapped[list[ProjectMember]] = relationship(
        cascade="all, delete-orphan", order_by="ProjectMember.id"
    )
    files: Mapped[list[ProjectFile]] = relationship(
        cascade="all, delete-orphan", order_by="ProjectFile.id"
    )
    notes: Mapped[list[Note]] = relationship(cascade="all, delete-orphan", order_by="Note.id")
    photos: Mapped[list[Photo]] = relationship(cascade="all, delete-orphan", order_by="Photo.id")
    links: Mapped[list[ProjectLink]] = relationship(
        cascade="all, delete-orphan", order_by="ProjectLink.id"
    )


class ProjectMember(Base):
    """Someone who may see a project. Administrators see them all without being listed."""

    __tablename__ = "project_members"
    __table_args__ = (UniqueConstraint("project_id", "user_id"),)

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    role: Mapped[ProjectRole] = mapped_column(text_enum(ProjectRole))

    user: Mapped[User] = relationship(lazy="joined")


class ProjectFile(Base):
    """A file of a project, whatever its versions."""

    __tablename__ = "files"
    __table_args__ = (UniqueConstraint("project_id", "name"),)

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    # With its extension. Also the name of its folder in the library.
    name: Mapped[str] = mapped_column(_FOLDER)
    moving_from: Mapped[str | None] = mapped_column(_FOLDER, default=None)
    role: Mapped[FileRole] = mapped_column(text_enum(FileRole))
    # Of the filament it is meant for, as #rrggbb. Empty: the one that the file gives.
    color: Mapped[str | None] = mapped_column(String(7), default=None)
    # The number of a deleted version is never given again.
    last_number: Mapped[int] = mapped_column(default=0)

    versions: Mapped[list[FileVersion]] = relationship(
        cascade="all, delete-orphan", order_by="FileVersion.number"
    )


class FileVersion(Base):
    """The content of a file at one point. Never modified (docs/adr/0010)."""

    __tablename__ = "file_versions"
    __table_args__ = (UniqueConstraint("file_id", "number"),)

    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("files.id", ondelete="CASCADE"))
    number: Mapped[int]
    # Its name in the folder of the file. Stays the same when the file is renamed.
    filename: Mapped[str] = mapped_column(String(140))
    size: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    comment: Mapped[str] = mapped_column(Text, default="")
    analysis: Mapped[Analysis] = mapped_column(text_enum(Analysis), default=Analysis.NONE)
    # Read by the server in sliced files and slicer projects (metadata/details.py).
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    # Measured and drawn by a browser, the only one that reads geometry (schemas/shapes.py).
    shape: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    picture: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    # The versions it was made from, by identifier: a plate gathers several meshes. One of them
    # may be deleted.
    sources: Mapped[list[str]] = mapped_column(JSON, default=list)


class Note(Base):
    """A Markdown note, also written in the library."""

    __tablename__ = "notes"

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(120))
    content: Mapped[str] = mapped_column(Text, default="")
    filename: Mapped[str] = mapped_column(String(140))
    # Grows with each change, so that nobody overwrites what they have not seen.
    revision: Mapped[int] = mapped_column(default=1)


class Photo(Base):
    """A photo, without anything the camera wrote about itself or its position."""

    __tablename__ = "photos"

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    caption: Mapped[str] = mapped_column(String(200), default="")
    filename: Mapped[str] = mapped_column(String(140))
    width: Mapped[int]
    height: Mapped[int]


class ProjectLink(Base):
    """An address kept with a project, such as the page a model comes from. Never visited."""

    __tablename__ = "project_links"

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(120))
    url: Mapped[str] = mapped_column(String(2000))


class Upload(Base):
    """A file on its way in. Its bytes are in /data until it joins a project."""

    __tablename__ = "uploads"

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    size: Mapped[int]
