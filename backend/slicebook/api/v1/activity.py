"""Audit log, for administrators."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from slicebook.api.access import AdminDep, Db
from slicebook.models import AuditEntry
from slicebook.schemas.accounts import Activity
from slicebook.services import audit

router = APIRouter(prefix="/activity", tags=["instance"])


def describe(entry: AuditEntry) -> Activity:
    """An entry with the current names of the accounts."""
    return Activity(
        id=entry.id,
        created_at=entry.created_at,
        action=entry.action,
        actor=entry.actor.username if entry.actor else None,
        target=entry.target.username if entry.target else None,
        detail=entry.detail,
        address=entry.address,
    )


@router.get("", operation_id="listActivity")
def list_activity(
    db: Db,
    _caller: AdminDep,
    before: Annotated[uuid.UUID | None, Query(description="Last entry already read")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[Activity]:
    """Entries of the audit log, most recent first."""
    return [describe(entry) for entry in audit.page(db, before, limit)]
