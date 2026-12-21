"""Projects and what they contain."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from slicebook.models import FileRole, ProjectRole, ProjectStatus, TrashKind
from slicebook.schemas.accounts import Username

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]
Comment = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
Caption = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Content = Annotated[str, StringConstraints(max_length=200_000)]
# Longer than what is kept: the server cuts names itself, so that no file is refused for that.
FileName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
# Nothing that a click could run, such as javascript:.
Url = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=2000, pattern=r"^https?://[^\s]+$")
]


class NewProject(BaseModel):
    """Create a project."""

    title: Title
    description: Description = ""
    status: ProjectStatus = ProjectStatus.ACTIVE


class ProjectUpdate(BaseModel):
    """Change a project. What is absent stays as it is."""

    title: Title | None = None
    description: Description | None = None
    status: ProjectStatus | None = None


class ProjectSummary(BaseModel):
    """A project in a list."""

    id: uuid.UUID
    title: str
    status: ProjectStatus
    role: ProjectRole = Field(description="What the caller may do in it")
    updated_at: datetime
    files: int
    version: int | None = Field(description="Current version, when the project has a single file")
    cover: uuid.UUID | None = Field(description="Photo that stands for the project")


class Member(BaseModel):
    """Someone who can see a project."""

    user_id: uuid.UUID
    username: str
    role: ProjectRole


class NewMember(BaseModel):
    """Let someone in, or change what they may do."""

    username: Username
    role: ProjectRole


class Version(BaseModel):
    """A version of a file. Its content never changes."""

    number: int
    size: int = Field(description="In bytes")
    sha256: str
    comment: str
    created_at: datetime
    author: str | None = Field(description="Null when the account was deleted")


class File(BaseModel):
    """A file and its versions, the current one last."""

    id: uuid.UUID
    name: str
    role: FileRole
    versions: list[Version]


class FileUpdate(BaseModel):
    """Rename a file, or correct its role."""

    name: FileName | None = None
    role: FileRole | None = None


class NewUpload(BaseModel):
    """Announce a file that will come in pieces."""

    size: int = Field(ge=1, description="In bytes")


class UploadState(BaseModel):
    """How far an upload is."""

    id: uuid.UUID
    size: int
    received: int = Field(description="Where the next piece starts")


class NewVersion(BaseModel):
    """Turn a complete upload into a version."""

    upload_id: uuid.UUID
    name: FileName = Field(description="Characters that some systems refuse are replaced")
    file_id: uuid.UUID | None = Field(
        default=None,
        description="File that gets the version. Without it, the one with the same name, or a "
        "new file",
    )
    comment: Comment = ""


class VersionUpdate(BaseModel):
    """Say what a version is about."""

    comment: Comment


class NewPhoto(BaseModel):
    """Turn a complete upload into a photo."""

    upload_id: uuid.UUID
    caption: Caption = ""


class Photo(BaseModel):
    """A photo, without its metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    caption: str
    width: int
    height: int


class PhotoUpdate(BaseModel):
    """Change the caption of a photo."""

    caption: Caption


class NewNote(BaseModel):
    """Write a note."""

    title: Title
    content: Content = Field(default="", description="Markdown")


class NoteUpdate(NewNote):
    """Replace a note."""

    revision: int = Field(description="Revision that was read. Refused if the note changed since")


class Note(BaseModel):
    """A Markdown note."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    content: str
    revision: int
    updated_at: datetime


class NewProjectLink(BaseModel):
    """Keep an address."""

    title: Title
    url: Url


class ProjectLink(BaseModel):
    """An address kept with a project. The server never visits it."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    url: str


class ProjectView(BaseModel):
    """A project with everything it contains."""

    id: uuid.UUID
    title: str
    description: str
    status: ProjectStatus
    role: ProjectRole = Field(description="What the caller may do in it")
    folder: str = Field(description="Name of its folder in the library")
    created_at: datetime
    updated_at: datetime
    files: list[File]
    notes: list[Note]
    photos: list[Photo]
    links: list[ProjectLink]
    members: list[Member]


class TrashItem(BaseModel):
    """Something deleted, that can still come back."""

    id: uuid.UUID
    kind: TrashKind
    title: str
    project: str | None = Field(description="Title of the project it was in")
    size: int = Field(description="Of its files, in bytes")
    deleted_at: datetime
    deleted_by: str | None = Field(description="Null when the account was deleted")
    erased_at: datetime = Field(description="When it goes for good")


class Restored(BaseModel):
    """Where something went back."""

    project_id: uuid.UUID
