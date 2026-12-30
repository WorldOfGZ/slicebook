"""Public links, and what they show."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from slicebook.schemas.projects import Source
from slicebook.schemas.shapes import Shape


class NewShare(BaseModel):
    """Create a public link."""

    version: Source | None = Field(default=None, description="Only this version of a file")
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = Field(
        default="", description="Reminds who it is for. Never shown on the public page"
    )
    days: int | None = Field(default=30, ge=1, le=3650, description="Null for no end")
    password: Annotated[str, StringConstraints(min_length=1, max_length=256)] | None = None
    max_downloads: int | None = Field(default=None, ge=1, le=100_000)
    extras: bool = Field(default=True, description="Whether to show notes, photos and links")


class Share(BaseModel):
    """A public link, without its secret."""

    id: uuid.UUID
    project_id: uuid.UUID
    project: str
    file_name: str | None = Field(description="When it shows a single version")
    number: int | None
    name: str
    created_at: datetime
    expires_at: datetime | None
    has_password: bool
    downloads: int
    max_downloads: int | None
    extras: bool
    works: bool = Field(
        description="False once expired or used up, or when who made it may not share any more"
    )


class NewShareLink(BaseModel):
    """A link that was just created."""

    share: Share
    path: str = Field(description="Add it to the address of the instance. Cannot be read again")


class PublicPlate(BaseModel):
    """What a plate takes. The printer is not mentioned."""

    number: int
    name: str
    seconds: int | None
    grams: float | None
    filaments: list[str]
    picture: bool


class PublicFile(BaseModel):
    """A file that a link gives."""

    id: str
    name: str
    role: Literal["source", "mesh", "sliced", "other"]
    size: int
    color: str | None
    side: int = Field(description="The side that is down. 0 is as in the file")
    shape: Shape | None
    picture: bool
    light: list[int] = Field(description="Plates with a light copy. 0 is the whole object")
    plates: list[PublicPlate]
    key: str | None = Field(description="Goes with what is asked about this file, if not null")


class PublicPhoto(BaseModel):
    """A photo of the project."""

    id: str
    caption: str
    width: int
    height: int
    framing: int = Field(description="What a small picture shows of it, from 0 to 100")
    key: str | None = Field(description="Goes with this photo, if not null")


class PublicNote(BaseModel):
    """A note, in Markdown."""

    title: str
    content: str


class PublicLink(BaseModel):
    """An address."""

    title: str
    url: str


class PublicView(BaseModel):
    """What a public page shows: no account, no print, no date."""

    title: str
    description: str
    designer: str = Field(description="Who designed the model, when its owner wrote it")
    license: str
    origin: str = Field(description="The page that the model comes from, or nothing")
    first: str | None = Field(description="The file to show first, when one was chosen")
    files: list[PublicFile]
    notes: list[PublicNote]
    photos: list[PublicPhoto]
    links: list[PublicLink]
    contact: str = Field(description="Who answers for this instance, when an administrator said")
    key: str | None = Field(description="Goes with the archive of everything, if not null")


class Unlock(BaseModel):
    """The password of a link."""

    password: Annotated[str, StringConstraints(min_length=1, max_length=256)]


class Key(BaseModel):
    """Opens the page of a link that has a password, in the X-Share-Key header."""

    key: str
