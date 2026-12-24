"""What was deleted, and can still come back."""

import uuid
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from slicebook.models.account import text_enum
from slicebook.models.base import Base


class TrashKind(StrEnum):
    """What an entry was."""

    PROJECT = "project"
    FILE = "file"
    VERSION = "version"
    NOTE = "note"
    PHOTO = "photo"
    LINK = "link"
    PRINT = "print"
    HARDWARE = "hardware"


class TrashEntry(Base):
    """Something deleted: its date is the one of the entry, its author who deleted it."""

    __tablename__ = "trash"

    # Where it was. Not a foreign key: the project may be in the trash too.
    project_id: Mapped[uuid.UUID]
    kind: Mapped[TrashKind] = mapped_column(text_enum(TrashKind))
    title: Mapped[str] = mapped_column(String(200))
    # Of the files, in bytes.
    size: Mapped[int]
    # The rows it was made of (services/trash.py).
    content: Mapped[dict[str, Any]] = mapped_column(JSON)
    # Its files are on their way to the trash.
    moving: Mapped[bool] = mapped_column(default=False)
