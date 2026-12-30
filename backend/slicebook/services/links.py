"""One-time links: invitations, and new passwords.

Nothing is sent by e-mail: whoever creates a link passes it on. The secret comes after a ``#`` in
the address, a part that browsers never send, so it stays out of every server and proxy log.
"""

import uuid
from collections.abc import Sequence
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from slicebook.core import crypto
from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import AccountLink, AuditAction, LinkPurpose, Role, User, WebSession
from slicebook.models.base import utc_now
from slicebook.services import accounts, audit, guard, passwords, sessions

# Pages of the interface.
_PAGES = {LinkPurpose.INVITE: "/join", LinkPurpose.RESET: "/new-password"}
_LIFETIMES = {LinkPurpose.INVITE: timedelta(days=7), LinkPurpose.RESET: timedelta(days=1)}


def list_pending(db: Session) -> Sequence[AccountLink]:
    """The links that still work, most recent first."""
    return db.scalars(
        select(AccountLink)
        .where(AccountLink.expires_at > utc_now())
        .order_by(AccountLink.id.desc())
    ).all()


def invite(db: Session, actor: User, role: Role) -> tuple[AccountLink, str]:
    """Create an invitation. Returns it with its address, which cannot be read again.

    The address has no host: only the browser of the reader knows it.
    """
    with guard.by_admin(db, actor):
        return _create(db, actor, AccountLink(purpose=LinkPurpose.INVITE, role=role))


def reset(db: Session, actor: User | None, user: User) -> tuple[AccountLink, str]:
    """Create a link to choose a new password. The previous one stops working."""
    user_id = user.id
    with guard.by_admin(db, actor):
        user = accounts.get(db, user_id)
        db.execute(delete(AccountLink).where(AccountLink.user_id == user.id))
        link = AccountLink(purpose=LinkPurpose.RESET, user_id=user.id, user=user)
        return _create(db, actor, link)


def _create(db: Session, actor: User | None, link: AccountLink) -> tuple[AccountLink, str]:
    secret = crypto.new_secret()
    link.fingerprint = _fingerprint(secret)
    link.expires_at = utc_now() + _LIFETIMES[link.purpose]
    link.created_by = actor.id if actor else None
    db.add(link)
    audit.record(db, AuditAction.LINK_CREATED, actor, target=link.user, detail=link.purpose)
    db.commit()
    return link, f"{_PAGES[link.purpose]}#{secret}"


def revoke(db: Session, actor: User, link_id: uuid.UUID) -> None:
    """Withdraw a link that was not used."""
    with guard.by_admin(db, actor):
        link = db.get(AccountLink, link_id)
        if link is None:
            raise AppError(ErrorCode.NOT_FOUND, "Unknown link", 404)
        audit.record(db, AuditAction.LINK_REVOKED, actor, target=link.user, detail=link.purpose)
        db.delete(link)
        db.commit()


def find(db: Session, secret: str) -> AccountLink:
    """The link of a secret. Unknown, used and expired links give the same answer."""
    link = db.scalar(select(AccountLink).where(AccountLink.fingerprint == _fingerprint(secret)))
    if link is None or link.expires_at <= utc_now():
        raise AppError(ErrorCode.LINK_UNKNOWN, "This link does not work any more", 404)
    return link


def join(db: Session, secret: str, username: str, password: str) -> tuple[WebSession, str]:
    """Use an invitation. Returns the session of the new account, with its secret."""
    _find_for(db, secret, LinkPurpose.INVITE)
    hashed = passwords.hash_password(password)
    with guard.alone(db):
        # Once: it may have been used or withdrawn while the password was made.
        link = _find_for(db, secret, LinkPurpose.INVITE)
        user = accounts.add(db, username, hashed, link.role or Role.VIEWER, link.created_by)
        db.delete(link)
        audit.record(db, AuditAction.ACCOUNT_CREATED, user, detail=user.role)
        return sessions.open_session(db, user)


def set_password(db: Session, secret: str, password: str) -> None:
    """Use a link to choose a new password. Two-step sign-in still applies afterwards."""
    _find_for(db, secret, LinkPurpose.RESET)
    hashed = passwords.hash_password(password)
    with guard.alone(db):
        link = _find_for(db, secret, LinkPurpose.RESET)
        user = link.user
        assert user is not None  # noqa: S101 - every reset link names an account
        user.password_hash = hashed
        sessions.close_all(db, user)
        db.delete(link)
        audit.record(db, AuditAction.PASSWORD_RESET, user)
        db.commit()
        # Whoever forgot it probably tried a few.
        sessions.forget_failures(user)


def purge(db: Session) -> None:
    """Delete the expired links."""
    db.execute(delete(AccountLink).where(AccountLink.expires_at <= utc_now()))


def _find_for(db: Session, secret: str, purpose: LinkPurpose) -> AccountLink:
    link = find(db, secret)
    if link.purpose != purpose:
        raise AppError(ErrorCode.LINK_UNKNOWN, "This link is for something else", 404)
    return link


def _fingerprint(secret: str) -> str:
    return crypto.fingerprint("link", secret)
