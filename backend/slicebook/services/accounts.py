"""Creating, changing and deleting accounts."""

import uuid
from collections.abc import Sequence
from collections.abc import Set as AbstractSet

from sqlalchemy import delete as sql_delete
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import AccountLink, AuditAction, Role, User, WebSession
from slicebook.services import (
    audit,
    guard,
    passwords,
    sessions,
    shares,
    tokens,
    two_step,
    waiting,
)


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
    db: Session, username: str, hashed: str, role: Role, invited_by: uuid.UUID | None = None
) -> User:
    """Create an account, with the hash of its password. The caller records why, and commits."""
    user = User(
        username=username,
        password_hash=hashed,
        role=role,
        created_by=invited_by,
    )
    db.add(user)
    _flush_username(db)
    return user


def rename(db: Session, user: User, username: str) -> None:
    """Change the name an account signs in with."""
    before = user.username
    if username == before:
        return
    user.username = username
    _flush_username(db)
    # The log shows the name of today: without the one before, nobody knows who did the rest.
    audit.record(db, AuditAction.USERNAME_CHANGED, user, detail=before)
    db.commit()


def _flush_username(db: Session) -> None:
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(ErrorCode.USERNAME_TAKEN, "This username is already used", 409) from exc


def change_password(db: Session, user: User, current: str, new: str, session: WebSession) -> str:
    """Replace the password, and sign every other browser out. Returns the new secret of this one.

    A link for a new password that is on its way stops working: it may be in the wrong hands.
    """
    passwords.confirm(user, current)
    checked, hashed = user.password_hash, passwords.hash_password(new)
    with passwords.unchanged(db, user, checked):
        user.password_hash = hashed
        secret = sessions.close_others(db, user, session)
        _withdraw_password_links(db, user)
        audit.record(db, AuditAction.PASSWORD_CHANGED, user)
        db.commit()
    return secret


def turn_two_step_on(  # noqa: PLR0913, PLR0917 - the fields of the form
    db: Session, user: User, secret: str, code: str, password: str, session: WebSession
) -> tuple[list[str], str]:
    """Turn two-step sign-in on, or change the application that gives the codes.

    Browsers that got in without it are signed out. Returns the recovery codes, and the new secret
    of this browser.
    """
    with passwords.proven(db, user, password):
        codes = two_step.turn_on(db, user, secret, code)
        key = sessions.close_others(db, user, session)
        db.commit()
    return codes, key


def turn_two_step_off(db: Session, user: User, password: str) -> None:
    """Turn one's own two-step sign-in off."""
    with passwords.proven(db, user, password):
        two_step.turn_off(db, user, user)
        db.commit()


def give_up_two_step(db: Session, user: User, actor: User | None) -> None:
    """Turn it off for someone who lost their phone: an administrator, or a command."""
    user_id = user.id
    with guard.by_admin(db, actor):
        two_step.turn_off(db, get(db, user_id), actor)
        db.commit()


def change(db: Session, user: User, actor: User, role: Role | None, active: bool | None) -> None:
    """Change the role of an account, or disable it without deleting anything."""
    user_id = user.id
    with guard.by_admin(db, actor):
        user = get(db, user_id)
        if (role or user.role) != Role.ADMIN or active is False:
            _keep_an_admin(db, user)
        if role is not None and role != user.role:
            user.role = role
            _withdraw_links(db, user)
            tokens.lower(db, user)
            audit.record(db, AuditAction.ROLE_CHANGED, actor, target=user, detail=role)
        if active is not None and active != user.active:
            user.active = active
            action = AuditAction.ACCOUNT_ENABLED if active else AuditAction.ACCOUNT_DISABLED
            audit.record(db, action, actor, target=user)
            if not active:
                sessions.close_all(db, user)
                _withdraw_links(db, user)
                _withdraw_password_links(db, user)
        db.commit()


def hand_over(db: Session, user: User, actor: User) -> None:
    """Record that an administrator asks for what is known about someone who cannot get in."""
    user_id = user.id
    with guard.by_admin(db, actor):
        user = get(db, user_id)
        if user.active:
            raise AppError(ErrorCode.FORBIDDEN, "Only for a disabled account", 403)
        audit.record(db, AuditAction.ACCOUNT_EXPORTED, actor, target=user)
        db.commit()


def delete(db: Session, user: User, actor: User) -> None:
    """Delete the account of someone else."""
    user_id = user.id
    with guard.by_admin(db, actor):
        _delete(db, get(db, user_id), actor)


def leave(db: Session, user: User, password: str) -> None:
    """Delete one's own account."""
    with passwords.proven(db, user, password):
        _delete(db, user, user)


def _delete(db: Session, user: User, actor: User) -> None:
    """Delete an account with its sessions, tokens and links, and its traces in the log.

    So do the files that it left without a project: nobody else sees them.
    """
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


def _withdraw_password_links(db: Session, user: User) -> None:
    """Whoever holds one could take the account back from who has just secured it."""
    db.execute(sql_delete(AccountLink).where(AccountLink.user_id == user.id))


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
