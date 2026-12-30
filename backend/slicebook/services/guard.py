"""Changes to who may get in, one at a time and on fresh data (docs/adr/0051).

Checking a password takes a while, and a request may wait for the one before it. Someone who lost
their rights meanwhile must not go on with what was read when they still had them.
"""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import Role, User
from slicebook.storage import locks


@contextmanager
def alone(db: Session) -> Iterator[None]:
    """Change an account, a session or a one-time link while nobody else does."""
    with locks.held(locks.ACCOUNTS):
        # What was read before waiting may be out of date.
        db.expire_all()
        yield


@contextmanager
def by_admin(db: Session, actor: User | None) -> Iterator[None]:
    """The same for what only an administrator does, or a command on the server: no ``actor``."""
    actor_id = actor.id if actor else None
    with alone(db):
        if actor_id is not None:
            found = db.get(User, actor_id)
            if found is None or not found.active or found.role != Role.ADMIN:
                raise AppError(ErrorCode.FORBIDDEN, "Administrators only", 403)
        yield
