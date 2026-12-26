"""Files sent in pieces, so that a large one survives a proxy with a limit or a lost connection."""

import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import Upload, User
from slicebook.services import instance
from slicebook.storage import locks, staging

_MB = 1024 * 1024


def start(db: Session, project_id: uuid.UUID | None, user: User, size: int) -> Upload:
    """Announce a file, and learn at once whether it can be taken.

    Without a project, it is for a file that will wait for one (services/waiting.py).
    """
    if size > instance.read(db).max_upload_mb * _MB:
        raise AppError(ErrorCode.TOO_LARGE, "Larger than the limit set for this server", 413)
    upload = Upload(
        id=uuid.uuid7(), project_id=project_id, user_id=user.id, size=size, created_by=user.id
    )
    staging.start(upload.id, size)
    db.add(upload)
    db.commit()
    return upload


def find(db: Session, project_id: uuid.UUID | None, user: User, upload_id: uuid.UUID) -> Upload:
    """One's own upload. Nobody else can touch it."""
    upload = db.get(Upload, upload_id)
    if (
        upload is None
        or (upload.project_id, upload.user_id) != (project_id, user.id)
        or not staging.exists(upload_id)
    ):
        raise AppError(ErrorCode.NOT_FOUND, "Unknown upload, or stopped for too long", 404)
    return upload


def received(upload: Upload) -> int:
    """How much of an upload is here."""
    return staging.received(upload.id)


def append(upload: Upload, offset: int, piece: bytes) -> None:
    """Add a piece, unless it does not start where the last one ended: the sender lost track."""
    with locks.held(upload.id):
        here = staging.received(upload.id)
        if offset != here:
            return
        if here + len(piece) > upload.size:
            raise AppError(ErrorCode.INVALID_REQUEST, "More bytes than announced", 422)
        staging.append(upload.id, piece)


def settle(db: Session, upload: Upload) -> None:
    """Take what is here for the whole file: the size of one in a form is only known at its end."""
    upload.size = staging.received(upload.id)
    db.commit()


def complete(
    db: Session, project_id: uuid.UUID | None, user: User, upload_id: uuid.UUID
) -> tuple[Upload, Path]:
    """An upload whose every byte is here."""
    upload = find(db, project_id, user, upload_id)
    if staging.received(upload_id) != upload.size:
        raise AppError(ErrorCode.INVALID_REQUEST, "This upload is not complete", 422)
    return upload, staging.path(upload_id)


def cancel(db: Session, upload: Upload) -> None:
    """Give up on an upload."""
    db.delete(upload)
    db.commit()
    staging.delete(upload.id)


def purge(db: Session) -> None:
    """Forget the uploads that stopped for too long."""
    staging.purge()
    for upload in db.scalars(select(Upload)):
        if not staging.exists(upload.id):
            db.delete(upload)
