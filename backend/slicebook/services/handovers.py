"""Files that a slicer on the computer comes to fetch, without a session (docs/adr/0022).

A slicer opens an address, and has neither the cookie of the browser nor an account. It gets one
that gives a single version, for a few minutes. Nothing of it is saved: a restart forgets them all.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from threading import Lock

from sqlalchemy.orm import Session

from slicebook.core import crypto
from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import Project, User
from slicebook.models.base import utc_now
from slicebook.services import files, projects, rights
from slicebook.storage import names

# Time to answer the question of the browser, and to wait for a slicer that starts.
LASTS = timedelta(minutes=5)
# Far more than people open: only so that a script cannot fill the memory.
_MOST = 1000


@dataclass(frozen=True)
class _Waiting:
    user_id: uuid.UUID
    project_id: uuid.UUID
    file_id: uuid.UUID
    number: int
    until: datetime


@dataclass(frozen=True)
class Handover:
    """What the slicer has to be told."""

    secret: str
    name: str
    until: datetime


_waiting: dict[str, _Waiting] = {}
_lock = Lock()


def offer(
    db: Session, user: User, project_id: uuid.UUID, file_id: uuid.UUID, number: int
) -> Handover:
    """Make an address for a version. It can be asked several times: slicers try again."""
    project, _role = projects.find(db, user, project_id)
    _path, name = files.content(project, file_id, number)
    now = utc_now()
    secret = crypto.new_secret()
    waiting = _Waiting(user.id, project_id, file_id, number, now + LASTS)
    with _lock:
        for key in [key for key, one in _waiting.items() if one.until <= now]:
            del _waiting[key]
        while len(_waiting) >= _MOST:
            del _waiting[next(iter(_waiting))]
        _waiting[_fingerprint(secret)] = waiting
    return Handover(secret, names.ascii_only(name), waiting.until)


def collect(db: Session, secret: str) -> tuple[Path, str]:
    """The file, as long as whoever asked for it may still see it."""
    with _lock:
        waiting = _waiting.get(_fingerprint(secret))
    if waiting and waiting.until > utc_now():
        user = db.get(User, waiting.user_id)
        project = db.get(Project, waiting.project_id)
        if user and user.active and project and rights.role_in(project, user):
            path, name = files.content(project, waiting.file_id, waiting.number)
            return path, names.ascii_only(name)
    raise AppError(ErrorCode.LINK_UNKNOWN, "Unknown or expired link", 404)


def forget() -> None:
    """Drop every address."""
    with _lock:
        _waiting.clear()


def _fingerprint(secret: str) -> str:
    return crypto.fingerprint("handover", secret)
