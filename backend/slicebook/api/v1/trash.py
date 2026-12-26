"""What was deleted: bring it back, or erase it for good."""

import uuid
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, status

from slicebook.api.access import CallerDep, Db
from slicebook.models import TrashEntry, TrashKind
from slicebook.schemas.projects import Restored, TrashItem
from slicebook.services import accounts, changes, instance, trash

router = APIRouter(prefix="/trash", tags=["trash"])
_DONE = status.HTTP_204_NO_CONTENT


def _title(entry: TrashEntry) -> str:
    """Its name. A print is named after its date as well, which depends on where the reader is."""
    if entry.kind != TrashKind.PRINT:
        return entry.title
    printed = entry.content["prints"][0]
    return f"{printed['file_name']}, v{printed['number']}" if printed["file_name"] else ""


@router.get("", operation_id="listTrash")
def list_trash(db: Db, caller: CallerDep) -> list[TrashItem]:
    """What the caller can bring back, the last deleted first."""
    found = trash.list_visible(db, caller.user)
    people = accounts.names(db, {entry.created_by for entry, _project in found})
    life = timedelta(days=instance.read(db).trash_days)
    return [
        TrashItem(
            id=entry.id,
            kind=entry.kind,
            title=_title(entry),
            printed_at=entry.content["prints"][0]["printed_at"]
            if entry.kind == TrashKind.PRINT
            else None,
            project=project,
            size=entry.size,
            deleted_at=entry.created_at,
            deleted_by=people.get(entry.created_by),
            erased_at=entry.created_at + life,
        )
        for entry, project in found
    ]


@router.post("/{entry_id}/restore", operation_id="restoreTrash")
def restore_trash(
    db: Db, caller: CallerDep, entry_id: uuid.UUID, tasks: BackgroundTasks
) -> Restored:
    """Put something back where it was."""
    project_id = trash.restore(db, caller.user, entry_id)
    # A price that nobody had given may be the one of other projects.
    tasks.add_task(changes.catch_up_later)
    return Restored(project_id=project_id)


@router.delete("/{entry_id}", operation_id="eraseTrash", status_code=_DONE)
def erase_trash(db: Db, caller: CallerDep, entry_id: uuid.UUID) -> None:
    """Erase something for good."""
    trash.erase(db, caller.user, entry_id)


@router.delete("", operation_id="emptyTrash", status_code=_DONE)
def empty_trash(db: Db, caller: CallerDep) -> None:
    """Erase everything the caller sees in the trash."""
    trash.empty(db, caller.user)
