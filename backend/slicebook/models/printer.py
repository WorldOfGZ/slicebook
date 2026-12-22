"""Printers, and the prints that they propose to write down (docs/adr/0021)."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from slicebook.models.account import text_enum
from slicebook.models.base import Base, UtcDateTime
from slicebook.models.project import Result


class Printer(Base):
    """A printer that an integration can read. What it is doing is never kept."""

    __tablename__ = "printers"

    name: Mapped[str] = mapped_column(String(100))
    integration: Mapped[str] = mapped_column(String(40))
    # Passwords are encrypted (core/crypto.py).
    settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # The last job that was looked at, as the printer numbers them. The next ones are new.
    last_job: Mapped[str | None] = mapped_column(String(60), default=None)


class Offer(Base):
    """A job that comes from a project and ended: someone may want to write it down."""

    __tablename__ = "offers"

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    # Not a foreign key: the version may go to the trash.
    version_id: Mapped[uuid.UUID]
    file_name: Mapped[str] = mapped_column(String(120))
    number: Mapped[int]
    plate: Mapped[int | None] = mapped_column(default=None)
    # The same content, or only a name that fits.
    sure: Mapped[bool]
    printer: Mapped[str] = mapped_column(String(100))
    printed_at: Mapped[datetime] = mapped_column(UtcDateTime)
    result: Mapped[Result] = mapped_column(text_enum(Result))
    seconds: Mapped[int | None] = mapped_column(default=None)
    grams: Mapped[float | None] = mapped_column(Float, default=None)
    filament: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
