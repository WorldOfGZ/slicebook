"""Settings of the instance, edited by administrators, and the daily clean-up."""

from collections.abc import Sequence

from pydantic import BaseModel, Field, IPvAnyNetwork
from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.core.http import trust_proxies
from slicebook.models import AuditAction, Setting, User
from slicebook.services import audit, links, sessions


class InstanceSettings(BaseModel):
    """Every setting, with its default. Each one is a row of the settings table."""

    trusted_proxies: list[IPvAnyNetwork] = Field(
        default=[], max_length=50, description="Proxies believed about the address of clients"
    )
    audit_days: int = Field(default=90, ge=1, le=3650, description="Life of the audit log")


def _rows(db: Session) -> Sequence[Setting]:
    return db.scalars(select(Setting)).all()


def read(db: Session) -> InstanceSettings:
    """The settings in force."""
    return InstanceSettings.model_validate({row.key: row.value for row in _rows(db)})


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


def clean_up(db: Session) -> None:
    """Delete what has outlived its use. Runs at startup, then every day."""
    audit.purge(db, read(db).audit_days)
    sessions.purge(db)
    links.purge(db)
    db.commit()
