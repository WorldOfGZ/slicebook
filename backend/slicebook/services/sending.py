"""Files that a slicer sends by itself (docs/adr/0044).

They wait for a project, as those that someone drops on the home page. A token that is limited to a
project already says which one, so nothing has to be sorted then.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import ApiToken, Project, ProjectRole, Scope, Upload, User
from slicebook.services import copies, files, rights, tokens, uploads, waiting
from slicebook.storage import names


@dataclass(frozen=True)
class Sender:
    """Who a slicer sends for, and the only project where it can."""

    user: User
    project_id: uuid.UUID | None
    token_id: uuid.UUID


def sender(db: Session, token: ApiToken) -> Sender:
    """Whether a token lets a slicer send files. Said before a large one is on its way."""
    if token.scope == Scope.READ:
        raise AppError(ErrorCode.FORBIDDEN, "This token can only read", 403)
    if token.project_id is None:
        waiting.check(token.user)
    else:
        rights.require(db, db.get(Project, token.project_id), token.user, ProjectRole.EDITOR)
    return Sender(token.user, token.project_id, token.id)


def _still(db: Session, by: Sender) -> None:
    """A file can take hours to arrive. What let it in may have been withdrawn meanwhile."""
    db.expire_all()
    token = db.get(ApiToken, by.token_id)
    if token is None or not tokens.works(token):
        raise AppError(ErrorCode.SIGNED_OUT, "This token does not work any more", 401)
    sender(db, token)


def start(db: Session, by: Sender, size: int) -> Upload:
    """Announce a file, and learn at once whether it can be taken."""
    if by.project_id is None:
        return waiting.start(db, by.user, size)
    return uploads.start(db, by.project_id, by.user, size)


def finish(db: Session, by: Sender, upload: Upload, name: str) -> None:
    """Put a file that has fully arrived where it goes."""
    _still(db, by)
    name = names.clean(name, "file")
    uploads.settle(db, upload)
    if by.project_id is None:
        waiting.add(db, by.user, upload.id, name)
        return
    known = copies.of_upload(db, by.project_id, by.user, upload.id)
    if known and known.project.id == by.project_id:
        # Sent twice: the project has it already, and nobody is there to be asked.
        uploads.cancel(db, upload)
        return
    file_id = waiting.version_of(db, by.user, by.project_id, name)
    label = files.Label(name, "", file_id=file_id)
    files.add_version(db, by.project_id, by.user, upload.id, label)
