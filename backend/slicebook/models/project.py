"""Projects, what they contain, and who may work on them."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, Float, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from slicebook.models.account import User, text_enum
from slicebook.models.article import Article
from slicebook.models.base import Base, UtcDateTime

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
    # The disk did not give it when it was to be read. It is asked for again later.
    AWAY = "away"


class Result(StrEnum):
    """How a print went."""

    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"


class Cause(StrEnum):
    """Why a print failed, as far as one can tell."""

    ADHESION = "adhesion"
    SUPPORTS = "supports"
    CLOG = "clog"
    SHIFT = "shift"
    FILAMENT = "filament"
    POWER = "power"
    MODEL = "model"
    OTHER = "other"


class Project(Base):
    """What someone wants to print, with everything needed to print it again."""

    __tablename__ = "projects"

    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[ProjectStatus] = mapped_column(text_enum(ProjectStatus))
    # In lower case, in the order they were given.
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    # Who designed the model, which is not always who prints it, and what its licence is. Only what
    # someone chose to write, empty otherwise: a file that names a person is not enough.
    designer: Mapped[str] = mapped_column(String(120), default="")
    license: Mapped[str] = mapped_column(String(80), default="")
    # The page that it comes from.
    origin: Mapped[str] = mapped_column(String(2000), default="")
    # The file or the photo that stands for it, also while it is in the trash: it may come back.
    cover: Mapped[uuid.UUID | None] = mapped_column(default=None)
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
    prints: Mapped[list[Print]] = relationship(
        cascade="all, delete-orphan", order_by="Print.printed_at, Print.id"
    )
    hardware: Mapped[list[Hardware]] = relationship(
        cascade="all, delete-orphan", order_by="Hardware.id"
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
    # The number of the version to share and to print (docs/adr/0032). Without one, the last. It
    # stays while that version is in the trash: it may come back.
    good: Mapped[int | None] = mapped_column(default=None)
    # How many of it make one complete object (docs/adr/0035). 0: it is not a part of it.
    quantity: Mapped[int] = mapped_column(default=1)
    # The other way round (docs/adr/0039): how many complete objects one print of it makes. More
    # than 1 only goes with a quantity of 1.
    yields: Mapped[int] = mapped_column(default=1)

    versions: Mapped[list[FileVersion]] = relationship(
        cascade="all, delete-orphan", order_by="FileVersion.number"
    )

    @property
    def chosen(self) -> FileVersion | None:
        """The version that someone chose as the good one, if it is still there."""
        return next((one for one in self.versions if one.number == self.good), None)

    @property
    def shown(self) -> FileVersion:
        """The version that stands for the file."""
        return self.chosen or self.versions[-1]


class FileVersion(Base):
    """The content of a file at one point. Never modified (docs/adr/0010)."""

    __tablename__ = "file_versions"
    __table_args__ = (UniqueConstraint("file_id", "number"),)

    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("files.id", ondelete="CASCADE"))
    number: Mapped[int]
    # Its name in the folder of the file. Stays the same when the file is renamed.
    filename: Mapped[str] = mapped_column(String(140))
    # The name it was sent with, when it is another one: a new version often has a name of its own.
    sent_as: Mapped[str | None] = mapped_column(String(120), default=None)
    size: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    comment: Mapped[str] = mapped_column(Text, default="")
    analysis: Mapped[Analysis] = mapped_column(text_enum(Analysis), default=Analysis.NONE)
    # Read by the server in sliced files and slicer projects (metadata/details.py).
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    # What it said before it was read again, and does not say any more (metadata/said.py).
    lost: Mapped[list[tuple[str, int | None]] | None] = mapped_column(
        JSON(none_as_null=True), default=None
    )
    # Measured and drawn by a browser, the only one that reads geometry (schemas/shapes.py).
    shape: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    picture: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    # Which side of the object is down: 0 as in the file, then those of frontend/src/three/turn.ts.
    # Of each version: the next one may be exported the right way up.
    side: Mapped[int] = mapped_column(default=0)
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

    history: Mapped[list[OldNote]] = relationship(
        cascade="all, delete-orphan", order_by="OldNote.id"
    )


class OldNote(Base):
    """What a note said before it was changed (docs/adr/0036). Kept as long as the note."""

    __tablename__ = "old_notes"

    note_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("notes.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(120))
    content: Mapped[str] = mapped_column(Text)
    written_at: Mapped[datetime] = mapped_column(UtcDateTime)


# The middle of a photo.
CENTRED = 50


class Photo(Base):
    """A photo, without anything the camera wrote about itself or its position."""

    __tablename__ = "photos"

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    caption: Mapped[str] = mapped_column(String(200), default="")
    filename: Mapped[str] = mapped_column(String(140))
    width: Mapped[int]
    height: Mapped[int]
    # In bytes. Unknown for a photo of before v0.4 until services/photos.py has looked at it.
    size: Mapped[int | None] = mapped_column(default=None)
    # What small pictures show of it when they cut it: from 0, its top or its left, to 100.
    framing: Mapped[int] = mapped_column(default=CENTRED)
    # The print it shows. Not a foreign key: one can be in the trash without the other.
    print_id: Mapped[uuid.UUID | None] = mapped_column(default=None)


class Print(Base):
    """A print that someone wrote down because it was worth it (docs/adr/0012)."""

    __tablename__ = "prints"

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    printed_at: Mapped[datetime] = mapped_column(UtcDateTime)
    result: Mapped[Result] = mapped_column(text_enum(Result))
    cause: Mapped[Cause | None] = mapped_column(text_enum(Cause), default=None)
    # What was printed. The version may be in the trash, or erased: its name and number stay.
    version_id: Mapped[uuid.UUID | None] = mapped_column(default=None)
    file_name: Mapped[str | None] = mapped_column(_FOLDER, default=None)
    number: Mapped[int | None] = mapped_column(default=None)
    plate: Mapped[int | None] = mapped_column(default=None)
    printer: Mapped[str] = mapped_column(String(100), default="")
    seconds: Mapped[int | None] = mapped_column(default=None)
    grams: Mapped[float | None] = mapped_column(Float, default=None)
    # Of a partial print (docs/adr/0038): the objects that failed, as {label, name}, and how much
    # of ``grams`` is lost. None when nobody said it: all of it then counts as lost.
    failed_pieces: Mapped[list[dict[str, str]]] = mapped_column(JSON, default=list)
    lost: Mapped[float | None] = mapped_column(Float, default=None)
    # Where the filament came from (services/spools.py), and what it cost (integrations/cost).
    spools: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    cost: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    notes: Mapped[str] = mapped_column(Text, default="")


class Planned(Base):
    """A version that someone wants to print, and how many times (docs/adr/0045).

    It goes with its version, also when that one is only in the trash: nobody prints what they
    have just deleted.
    """

    __tablename__ = "planned_prints"

    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("file_versions.id", ondelete="CASCADE")
    )
    # When the version has several.
    plate: Mapped[int | None] = mapped_column(default=None)
    copies: Mapped[int]


class Sheet(Base):
    """What is ticked of the objects that someone is making of a project (docs/adr/0049).

    Nobody is written in it. Without one, it is for a single object and nothing was ticked by hand.
    """

    __tablename__ = "sheets"

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), unique=True
    )
    objects: Mapped[int] = mapped_column(default=1)
    # What was printed before everything was unticked is for other objects.
    since: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    # By file and plate (services/sheets.py): the boxes that are ticked, and the prints of the
    # journal that do not count because someone unticked theirs.
    prints: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # How many of each article one has, and how many grams of each filament.
    articles: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    filaments: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)


class ProjectLink(Base):
    """An address kept with a project, such as the page a model comes from. Never visited."""

    __tablename__ = "project_links"

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(120))
    url: Mapped[str] = mapped_column(String(2000))


class Hardware(Base):
    """How many of an article the object takes (docs/adr/0035). The article says the rest."""

    __tablename__ = "hardware"
    __table_args__ = (UniqueConstraint("project_id", "article_id"),)

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    article_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("articles.id"))
    quantity: Mapped[int]

    article: Mapped[Article] = relationship(lazy="joined", innerjoin=True)

    @property
    def name(self) -> str:
        """What it is."""
        return self.article.name

    @property
    def price(self) -> float | None:
        """Of one."""
        return self.article.each

    @property
    def reference(self) -> str:
        """As the shop or the standard calls it."""
        return self.article.reference

    @property
    def link(self) -> str:
        """Where it is bought."""
        return self.article.link


class Share(Base):
    """A public link to a project, or to one version of a file."""

    __tablename__ = "shares"

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    # The only version it shows. Not a foreign key: while it is in the trash, the link is dead.
    version_id: Mapped[uuid.UUID | None] = mapped_column(default=None)
    # What reminds its owner who it is for. Never shown on the public page.
    name: Mapped[str] = mapped_column(String(100), default="")
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(200), default=None)
    expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    max_downloads: Mapped[int | None] = mapped_column(default=None)
    downloads: Mapped[int] = mapped_column(default=0)
    # Whether notes, photos and links are shown with the files.
    extras: Mapped[bool] = mapped_column(default=True)


class WaitingFile(Base):
    """A file that is in the library, and in no project yet (docs/adr/0034).

    Only who sent it sees it. Once it has a project, it becomes a version with the same identifier.
    """

    __tablename__ = "waiting_files"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(_FOLDER)
    # In the folder of what waits, where two files cannot have the same name.
    filename: Mapped[str] = mapped_column(String(140), unique=True)
    size: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    # As for a version, which gets them.
    analysis: Mapped[Analysis] = mapped_column(text_enum(Analysis))
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    shape: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    picture: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)


class Upload(Base):
    """A file on its way in. Its bytes are in /data until it is in the library."""

    __tablename__ = "uploads"

    # Without one, it will wait for its project.
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), default=None
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    size: Mapped[int]
