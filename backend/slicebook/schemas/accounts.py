"""Accounts, sign-in, tokens and links."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from slicebook.integrations.contract import Capability
from slicebook.models import AuditAction, LinkPurpose, ProjectRole, Role, Scope, User
from slicebook.services.contributions import Kind

Username = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        min_length=2,
        max_length=64,
        pattern=r"^[A-Za-z0-9._@+-]+$",
    ),
]
# A short minimum is enough: attempts are limited and hashes are slow. The interface shows how
# strong a password is, which helps more than a rule about digits or symbols.
NewPassword = Annotated[str, StringConstraints(min_length=8, max_length=256)]
# Bounded, so that a huge body costs nothing to hash or compare.
Typed = Annotated[str, StringConstraints(min_length=1, max_length=256)]


class Account(BaseModel):
    """An account, as its owner and the administrators see it."""

    id: uuid.UUID
    username: str
    role: Role
    active: bool
    two_step: bool = Field(description="Whether two-step sign-in is on")
    recovery_codes_left: int
    created_at: datetime

    @classmethod
    def of(cls, user: User) -> Account:
        return cls(
            id=user.id,
            username=user.username,
            role=user.role,
            active=user.active,
            two_step=user.totp_secret is not None,
            recovery_codes_left=len(user.recovery_codes),
            created_at=user.created_at,
        )


class VersionState(BaseModel):
    """The version in use, and what an administrator may want to know of the next ones."""

    installed: str
    available: str | None = Field(description="A newer one, when GitHub is asked")
    asked: bool = Field(description="Whether someone said if GitHub may be asked")
    read: str | None = Field(
        description="The last one whose changes this account read, on any device"
    )


class SessionState(BaseModel):
    """What the interface needs to know when it opens."""

    state: Literal["setup", "signed_out", "signed_in"]
    account: Account | None = None
    csrf_token: str | None = Field(
        default=None, description="Send it back in X-CSRF-Token with every change"
    )
    kept: bool = Field(default=False, description="Whether this browser stays signed in")
    alone: bool = Field(default=False, description="Whether nobody else has an account")
    journal: Literal["off", "unused", "used"] = Field(
        default="off", description="Whether prints can be written down, and whether any was"
    )
    planned: bool = Field(default=False, description="Whether something is to be printed")
    articles: bool = Field(default=False, description="Whether there is any article")
    features: list[Capability] = Field(
        default=[], description="What the integrations that are switched on can do"
    )
    public_address: str | None = Field(default=None, description="Where public links lead")
    sharing: Literal["on", "off", "unset"] = Field(
        default="unset",
        description="Whether public links can be made. Unset until an administrator says",
    )
    contact: str = Field(default="", description="Who answers for this instance")
    version: VersionState | None = Field(default=None, description="For administrators only")


class SetupRequest(BaseModel):
    """Create the first account."""

    code: Typed = Field(description="Setup code, from the container logs")
    username: Username
    password: NewPassword


class SignIn(BaseModel):
    """Open a session."""

    username: Typed
    password: Typed
    code: Typed | None = Field(
        default=None, description="Two-step code or recovery code, after a code_required error"
    )
    stay: bool = Field(
        default=False,
        description="Stay signed in for 30 days after the last visit, 90 at most. Otherwise for "
        "an hour after the last request",
    )


class AccountChange(BaseModel):
    """Change one's own account."""

    username: Username


class PasswordChange(BaseModel):
    """Replace one's password."""

    current_password: Typed
    new_password: NewPassword


class PasswordConfirmation(BaseModel):
    """Confirm a sensitive action."""

    password: Typed


class TwoStepSecret(BaseModel):
    """A secret to add to an authenticator application. Nothing is saved yet."""

    secret: str
    address: str = Field(description="otpauth:// address, shown as a QR code")


class TwoStepActivation(BaseModel):
    """Prove that the application has the secret."""

    secret: Annotated[str, StringConstraints(pattern=r"^[A-Z2-7]{32}$")]
    code: Typed
    password: Typed


class RecoveryCodes(BaseModel):
    """Each code replaces a two-step code, once. They cannot be read again."""

    recovery_codes: list[str]


class TokenRequest(BaseModel):
    """Create a personal token."""

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    scope: Scope = Scope.READ
    days: Annotated[int, Field(ge=1, le=3650)] | None = Field(
        default=90, description="Lifetime in days; null for a token that does not expire"
    )
    project_id: uuid.UUID | None = Field(
        default=None, description="Limit the token to one project; it reaches nothing else"
    )


class Token(BaseModel):
    """A personal token, without its secret."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    scope: Scope
    project_id: uuid.UUID | None
    created_at: datetime
    expires_at: datetime | None
    last_used_at: datetime | None = Field(description="To the nearest day")


class NewToken(BaseModel):
    """A token that was just created."""

    token: Token
    secret: str = Field(description="Send it as 'Authorization: Bearer'. Cannot be read again")


class LinkRequest(BaseModel):
    """Create a one-time link: an invitation, or a new password for an account."""

    role: Role | None = Field(default=None, description="Role of the account to create")
    user_id: uuid.UUID | None = Field(default=None, description="Account that gets a new password")


class Link(BaseModel):
    """A one-time link that was not used yet."""

    id: uuid.UUID
    purpose: LinkPurpose
    role: Role | None
    username: str | None
    expires_at: datetime


class NewLink(BaseModel):
    """A link that was just created."""

    link: Link
    path: str = Field(description="Add it to the address of the instance. Cannot be read again")


class LinkSecret(BaseModel):
    """The part of a link that comes after the #."""

    secret: Typed


class LinkInfo(BaseModel):
    """What a link does, for the person who opens it."""

    purpose: LinkPurpose
    username: str | None
    contact: str = Field(description="Who answers for this instance, when an administrator said")
    audit_days: int = Field(description="How long a sign-in is remembered, with its address")


class Join(LinkSecret):
    """Create an account with an invitation."""

    username: Username
    password: NewPassword


class PasswordReset(LinkSecret):
    """Choose a new password with a link."""

    password: NewPassword


class AccountUpdate(BaseModel):
    """What an administrator may change on an account."""

    role: Role | None = None
    active: bool | None = None


class Activity(BaseModel):
    """An entry of the audit log."""

    id: uuid.UUID
    created_at: datetime
    action: AuditAction
    actor: str | None = Field(description="Null when nobody signed in, or for a deleted account")
    target: str | None
    detail: str | None
    address: str | None


class Membership(BaseModel):
    """A project an account was let into."""

    title: str
    role: ProjectRole
    since: datetime


class SharedProject(BaseModel):
    """A public link that an account created. Its address cannot be read again."""

    project: str
    name: str
    created_at: datetime
    expires_at: datetime | None


class LeftFile(BaseModel):
    """A file that an account sent, and that has no project yet."""

    model_config = ConfigDict(from_attributes=True)

    name: str = Field(description="Empty in an export asked for by an administrator")
    size: int = Field(description="In bytes")
    created_at: datetime


class Contribution(BaseModel):
    """Something that has an account for its author, as it is now."""

    kind: Kind
    created_at: datetime
    project: str | None = Field(
        description="Null when it is about none, or when the account does not see it any more"
    )
    name: str = Field(description="Empty without a project")
    text: str = Field(description="A comment, a note, a caption, an address or a description")
    in_trash: bool


class SignedInBrowser(BaseModel):
    """A browser where someone is signed in. Only dates are known about it."""

    id: uuid.UUID
    here: bool = Field(description="The one that asks")
    opened_at: datetime
    last_used_at: datetime = Field(description="Within an hour")
    kept: bool = Field(description="Whether it stays signed in once closed")


class AccountExport(BaseModel):
    """Everything the instance knows about an account."""

    account: Account
    news_read: str | None = Field(
        description="The last version of Slicebook whose changes were read"
    )
    sessions: list[SignedInBrowser]
    tokens: list[Token]
    projects: list[Membership]
    shares: list[SharedProject]
    waiting: list[LeftFile]
    contributions: list[Contribution] = Field(description="What it made, the oldest first")
    activity: list[Activity] = Field(
        description="What it did, and what was done to it. Other people are not named"
    )
