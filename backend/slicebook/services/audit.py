"""Audit log. ``record`` joins the transaction of the caller, which commits."""

import uuid
from collections.abc import Sequence
from datetime import timedelta

from sqlalchemy import ColumnElement, delete, select, update
from sqlalchemy.orm import Session

from slicebook.core.http import client_address
from slicebook.models import AuditAction, AuditEntry, User
from slicebook.models.base import utc_now

# Length of the column: the names of a project and of a file together can be longer.
_DETAIL = 200


def record(
    db: Session,
    action: AuditAction,
    actor: User | None,
    *,
    target: User | None = None,
    detail: str | None = None,
) -> None:
    """Add an entry, with the address of the current request."""
    db.add(
        AuditEntry(
            action=action,
            actor_id=actor.id if actor else None,
            target_id=target.id if target else None,
            detail=detail[:_DETAIL] if detail else None,
            address=client_address.get(),
        )
    )


def page(db: Session, before: uuid.UUID | None, limit: int) -> Sequence[AuditEntry]:
    """Entries from the most recent, older than ``before`` when given."""
    query = select(AuditEntry).order_by(AuditEntry.id.desc()).limit(limit)
    if before:
        query = query.where(AuditEntry.id < before)
    return db.scalars(query).all()


def of_account(db: Session, user: User) -> Sequence[AuditEntry]:
    """Everything one account did, and what others did to it."""
    return db.scalars(select(AuditEntry).where(_about(user)).order_by(AuditEntry.id)).all()


def forget_account(db: Session, user: User) -> None:
    """Remove what could still identify an account about to be deleted."""
    db.flush()
    db.execute(update(AuditEntry).where(_about(user)).values(address=None, detail=None))


def _about(user: User) -> ColumnElement[bool]:
    return (AuditEntry.actor_id == user.id) | (AuditEntry.target_id == user.id)


def purge(db: Session, days: int) -> None:
    """Delete the entries older than ``days``, addresses included."""
    db.execute(delete(AuditEntry).where(AuditEntry.created_at < utc_now() - timedelta(days=days)))
