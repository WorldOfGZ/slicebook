"""Settings of the instance, edited by administrators."""

from collections.abc import Sequence
from typing import Annotated

from pydantic import BaseModel, Field, IPvAnyNetwork, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.core.http import trust_proxies
from slicebook.core.logging import Level, set_level
from slicebook.models import AuditAction, Setting, User
from slicebook.services import audit

# An origin: Slicebook cannot live in a folder of a site.
_ADDRESS = r"^https?://[^\s/?#@]+$"
_ONE_LINE = r"^[^\x00-\x1f]*$"


class InstanceSettings(BaseModel):
    """Every setting, with its default. Each one is a row of the settings table."""

    trusted_proxies: list[IPvAnyNetwork] = Field(
        default=[], max_length=50, description="Proxies believed about the address of clients"
    )
    audit_days: int = Field(default=90, ge=1, le=3650, description="Life of the audit log")
    trash_days: int = Field(default=30, ge=1, le=365, description="Life of what is deleted")
    print_journal: bool = Field(default=True, description="Whether prints can be written down")
    public_address: Annotated[str, StringConstraints(pattern=_ADDRESS, max_length=300)] | None = (
        Field(
            default=None, description="Where visitors reach Slicebook. Public links start with it"
        )
    )
    public_sharing: bool | None = Field(
        default=None,
        description="Whether projects can be shared with public links. Null until an administrator "
        "says: the links that are there still work, and nobody makes a new one. False stops them "
        "all, until it is true again",
    )
    contact: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=200, pattern=_ONE_LINE)
    ] = Field(
        default="",
        description="Who answers for this instance, and how to reach them. Shown to every account, "
        "to whoever is invited, and on public pages",
    )
    max_upload_mb: int = Field(default=500, ge=1, le=100_000, description="Largest file accepted")
    check_updates: bool | None = Field(
        default=None,
        description="Whether GitHub is asked once a day for a new version. Null until someone says",
    )
    daily_copy: bool = Field(
        default=True, description="Whether the database is copied every day, with its key"
    )
    log_level: Level = Field(default=Level.INFO, description="How much the logs say")


def _rows(db: Session) -> Sequence[Setting]:
    return db.scalars(select(Setting)).all()


def read(db: Session) -> InstanceSettings:
    """The settings in force."""
    return InstanceSettings.model_validate({row.key: row.value for row in _rows(db)})


def check_journal(db: Session) -> None:
    """Refuse when the print journal is switched off."""
    if not read(db).print_journal:
        raise AppError(ErrorCode.JOURNAL_OFF, "The print journal is switched off", 409)


def write(db: Session, actor: User, settings: InstanceSettings) -> None:
    """Save the settings and apply them at once."""
    old, new = read(db).model_dump(mode="json"), settings.model_dump(mode="json")
    changed = sorted(key for key in new if new[key] != old[key])
    rows = {row.key: row for row in _rows(db)}
    for key in changed:
        if key in rows:
            rows[key].value = new[key]
        else:
            db.add(Setting(key=key, value=new[key], created_by=actor.id))
    if changed:
        audit.record(db, AuditAction.SETTINGS_CHANGED, actor, detail=", ".join(changed))
    db.commit()
    apply(settings)


def apply(settings: InstanceSettings) -> None:
    """Hand the settings to the parts of the application that keep them in memory."""
    trust_proxies(settings.trusted_proxies)
    set_level(settings.log_level)
