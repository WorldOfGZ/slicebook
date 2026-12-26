"""Accounts, and everything that lets someone act as one of them."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import JSON, Enum, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from slicebook.models.base import Base, UtcDateTime, utc_now


class Role(StrEnum):
    """What an account may do in general. Rights on a project come on top of it."""

    ADMIN = "admin"
    MEMBER = "member"
    VIEWER = "viewer"


class Scope(StrEnum):
    """What an API token may do, each level after the first including the previous one."""

    # Files from a slicer (services/sending.py), and nothing else: it cannot even read.
    SEND = "send"
    READ = "read"
    WRITE = "write"
    ADMIN = "admin"


class LinkPurpose(StrEnum):
    """What a one-time link is for."""

    INVITE = "invite"
    RESET = "reset"


def text_enum(kind: type[StrEnum]) -> Enum:
    """Store an enumeration as text, so that a new value needs no migration."""
    return Enum(
        kind,
        native_enum=False,
        create_constraint=False,
        length=40,
        values_callable=lambda members: [member.value for member in members],
    )


class User(Base):
    """An account. No e-mail address and no real name: nothing here needs one."""

    __tablename__ = "users"

    # In lower case: names that only differ by their case would be a trap.
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[Role] = mapped_column(text_enum(Role))
    active: Mapped[bool] = mapped_column(default=True)
    # Two-step sign-in is on when this is set. Encrypted.
    totp_secret: Mapped[str | None] = mapped_column(String(300), default=None)
    # Period of the last accepted code: a code works once.
    totp_last_step: Mapped[int | None] = mapped_column(default=None)
    # Fingerprints of the unused recovery codes.
    recovery_codes: Mapped[list[str]] = mapped_column(JSON, default=list)
    # The last version of Slicebook whose changes an administrator read, on any device.
    news_read: Mapped[str | None] = mapped_column(String(40), default=None)


class WebSession(Base):
    """A signed-in browser. Only what is needed to recognise it: no address, no device name.

    One that stays signed in gets a new secret every day. The next one is on its way until the
    browser uses it, and the one before is remembered: whoever uses it later has a copy.
    """

    __tablename__ = "sessions"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    last_used_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)
    # Whether it lasts longer than the browser is open, which people ask for when they sign in.
    kept: Mapped[bool] = mapped_column(default=False)
    # When the password was typed for the last time.
    confirmed_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)
    renewed_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)
    next_fingerprint: Mapped[str | None] = mapped_column(String(64), default=None)
    old_fingerprint: Mapped[str | None] = mapped_column(String(64), default=None)
    replaced_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)

    user: Mapped[User] = relationship(lazy="joined")


class ApiToken(Base):
    """A personal token, for a script or another application."""

    __tablename__ = "api_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(100))
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    scope: Mapped[Scope] = mapped_column(text_enum(Scope))
    # When set, the token reaches this project and nothing else. It goes away with the project:
    # an empty column would give it more rights, not fewer.
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), default=None
    )
    expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    last_used_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)

    user: Mapped[User] = relationship(lazy="joined")


class AccountLink(Base):
    """A link that works once: it creates an account, or sets a new password. Deleted once used."""

    __tablename__ = "account_links"

    purpose: Mapped[LinkPurpose] = mapped_column(text_enum(LinkPurpose))
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime)
    # Role of the account to create.
    role: Mapped[Role | None] = mapped_column(text_enum(Role), default=None)
    # Account whose password is replaced.
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), default=None
    )

    user: Mapped[User | None] = relationship(lazy="joined")
