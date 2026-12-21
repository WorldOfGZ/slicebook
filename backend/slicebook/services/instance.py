"""Settings of the instance, edited by administrators."""

from collections.abc import Sequence

from pydantic import BaseModel, Field, IPvAnyNetwork
from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.core.http import trust_proxies
from slicebook.models import AuditAction, Setting, User
from slicebook.services import audit


class InstanceSettings(BaseModel):
    """Every setting, with its default. Each one is a row of the settings table."""

    trusted_proxies: list[IPvAnyNetwork] = Field(
        default=[], max_length=50, description="Proxies believed about the address of clients"
    )
    audit_days: int = Field(default=90, ge=1, le=3650, description="Life of the audit log")
    trash_days: int = Field(default=30, ge=1, le=365, description="Life of what is deleted")
    print_journal: bool = Field(default=True, description="Whether prints can be written down")
    max_upload_mb: int = Field(default=500, ge=1, le=100_000, description="Largest file accepted")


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
