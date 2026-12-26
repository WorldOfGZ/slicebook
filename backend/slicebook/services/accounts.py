"""Creating, changing and deleting accounts."""

import uuid
from collections.abc import Iterator, Sequence
from collections.abc import Set as AbstractSet
from contextlib import contextmanager

from sqlalchemy import delete as sql_delete
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import AccountLink, AuditAction, Role, User, WebSession
from slicebook.services import audit, passwords, sessions, shares, waiting
from slicebook.storage import locks


def any_account(db: Session) -> bool:
    """Whether the instance has an owner."""
    return db.scalar(select(User.id).limit(1)) is not None


def only_one(db: Session) -> bool:
    """Whether nobody else has an account, which is how most instances are."""
    return len(db.scalars(select(User.id).limit(2)).all()) == 1


def list_all(db: Session) -> Sequence[User]:
    """Every account, by name."""
    return db.scalars(select(User).order_by(User.username)).all()


def get(db: Session, user_id: uuid.UUID) -> User:
    """One account, or a "not found" error."""
    user = db.get(User, user_id)
    if user is None:
        raise AppError(ErrorCode.NOT_FOUND, "Unknown account", 404)
    return user


def names(db: Session, user_ids: AbstractSet[uuid.UUID | None]) -> dict[uuid.UUID | None, str]:
    """The current usernames of some accounts. A deleted one is not in the answer."""
    query = select(User.id, User.username).where(User.id.in_(user_ids - {None}))
    return {user_id: username for user_id, username in db.execute(query)}


def add(
    db: Session, username: str, password: str, role: Role, invited_by: uuid.UUID | None = None
) -> User:
    """Create an account. The caller records why, and commits."""
    user = User(
        username=username,
        password_hash=passwords.hash_password(password),
        role=role,
        created_by=invited_by,
    )
    db.add(user)
    _flush_username(db)
    return user


def rename(db: Session, user: User, username: str) -> None:
    """Change the name an account signs in with."""
    user.username = username
    _flush_username(db)
    db.commit()


def _flush_username(db: Session) -> None:
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(ErrorCode.USERNAME_TAKEN, "This username is already used", 409) from exc


def change_password(
    db: Session, user: User, current: str, new: str, session: WebSession | None
) -> None:
    """Replace the password, and sign every other browser out."""
    passwords.confirm(user, current)
    user.password_hash = passwords.hash_password(new)
    sessions.close_others(db, user, session)
    audit.record(db, AuditAction.PASSWORD_CHANGED, user)
    db.commit()


def change(db: Session, user: User, actor: User, role: Role | None, active: bool | None) -> None:
    """Change the role of an account, or disable it without deleting anything."""
    with _alone(db):
        if (role or user.role) != Role.ADMIN or active is False:
            _keep_an_admin(db, user)
        if role is not None and role != user.role:
            user.role = role
            _withdraw_links(db, user)
            audit.record(db, AuditAction.ROLE_CHANGED, actor, target=user, detail=role)
        if active is not None and active != user.active:
            user.active = active
            action = AuditAction.ACCOUNT_ENABLED if active else AuditAction.ACCOUNT_DISABLED
            audit.record(db, action, actor, target=user)
            if not active:
                sessions.close_others(db, user, None)
                _withdraw_links(db, user)
        db.commit()


def hand_over(db: Session, user: User, actor: User) -> None:
    """Record that an administrator asks for what is known about someone who cannot get in."""
    if user.active:
        raise AppError(ErrorCode.FORBIDDEN, "Only for a disabled account", 403)
    audit.record(db, AuditAction.ACCOUNT_EXPORTED, actor, target=user)
    db.commit()


def delete(db: Session, user: User, actor: User) -> None:
    """Delete an account with its sessions, tokens and links, and its traces in the log.

    So do the files that it left without a project: nobody else sees them.
    """
    with _alone(db):
        _keep_an_admin(db, user)
        audit.record(db, AuditAction.ACCOUNT_DELETED, actor)
        # After the last entry: someone who leaves by themselves is in that one too.
        audit.forget_account(db, user)
        _withdraw_links(db, user)
        shares.forget_account(db, user)
        waiting.forget_account(db, user)
        db.flush()
        db.delete(user)
        db.commit()


@contextmanager
def _alone(db: Session) -> Iterator[None]:
    """Two administrators who send each other away at once would leave nobody."""
    with locks.held(locks.ACCOUNTS):
        db.expire_all()
        yield


def _withdraw_links(db: Session, user: User) -> None:
    """An administrator who leaves must not come back through a link of their own."""
    db.execute(sql_delete(AccountLink).where(AccountLink.created_by == user.id))


def _keep_an_admin(db: Session, user: User) -> None:
    """Refuse to leave the instance without anyone to run it."""
    if user.role != Role.ADMIN or not user.active:
        return
    admins = db.scalar(select(func.count()).where(User.role == Role.ADMIN, User.active))
    if admins == 1:
        raise AppError(ErrorCode.LAST_ADMIN, "The last administrator must stay", 409)
