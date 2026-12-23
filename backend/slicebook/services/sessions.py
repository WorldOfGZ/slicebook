"""Signing in and out in a browser."""

import uuid
from datetime import datetime, timedelta
from typing import Any, NoReturn, cast

from sqlalchemy import CursorResult, delete, or_, select, update
from sqlalchemy.orm import Session

from slicebook.core import crypto, limits
from slicebook.core.errors import AppError, ErrorCode
from slicebook.core.logging import get_logger
from slicebook.models import AuditAction, User, WebSession
from slicebook.models.base import utc_now
from slicebook.services import audit, passwords, two_step

logger = get_logger(__name__)

# A browser that stays signed in: how long without a visit, and how long in all.
KEPT = (timedelta(days=30), timedelta(days=90))
# The others end when the last page is closed, which the interface tells. A page that is open says
# so every 5 minutes: without news, it crashed or the computer was switched off.
SHORT = (timedelta(hours=1), timedelta(days=7))
# Precision of the last use, for both: writing at every request would be useless work.
_TOUCH = (timedelta(hours=1), timedelta(minutes=2))
_RENEWED = timedelta(days=1)
# Requests that were already on their way when the secret changed.
_GRACE = timedelta(minutes=2)
# How long a password counts for what gives access to people or to scripts.
_CONFIRMED = timedelta(minutes=15)


def sign_in(
    db: Session, username: str, password: str, code: str | None, *, kept: bool = False
) -> tuple[WebSession, str]:
    """Check the credentials and open a session. Returns it with its secret.

    A wrong name, a wrong password and a disabled account give the same answer in the same time.
    """
    username = username.strip().lower()
    limits.accounts.take(f"sign-in:{username}")
    user = db.scalar(select(User).where(User.username == username))
    right = passwords.matches(password, user.password_hash if user else None)
    if user is None or not user.active or not right:
        _refuse(db, user, ErrorCode.WRONG_CREDENTIALS, "Wrong username or password")
    if user.totp_secret:
        if not code:
            raise AppError(ErrorCode.CODE_REQUIRED, "Two-step code required", 401)
        if not two_step.check(db, user, code):
            _refuse(db, user, ErrorCode.WRONG_CODE, "Wrong two-step code")
    forget_failures(username)
    audit.record(db, AuditAction.SIGNED_IN, user)
    return open_session(db, user, kept=kept)


def forget_failures(username: str) -> None:
    """Let someone in who proved who they are in another way, without the wait."""
    limits.accounts.reset(f"sign-in:{username}")


def _refuse(db: Session, user: User | None, code: ErrorCode, message: str) -> NoReturn:
    # The typed name is not recorded: people sometimes type their password there.
    audit.record(db, AuditAction.SIGN_IN_FAILED, user)
    db.commit()
    raise AppError(code, message, 401)


def open_session(db: Session, user: User, *, kept: bool = False) -> tuple[WebSession, str]:
    """Open a session and return it with its secret, which is not kept."""
    secret = crypto.new_secret()
    session = WebSession(user=user, fingerprint=_fingerprint(secret), kept=kept)
    db.add(session)
    db.commit()
    return session, secret


def find(db: Session, secret: str) -> WebSession | None:
    """The session of a cookie, if it still counts."""
    given = _fingerprint(secret)
    known = (WebSession.fingerprint, WebSession.next_fingerprint, WebSession.old_fingerprint)
    found = db.scalar(select(WebSession).where(or_(*(one == given for one in known))))
    now = utc_now()
    if found is None or not found.user.active or _over(found, now):
        return None
    if given == found.next_fingerprint:
        # The browser has it: the one before is worth nothing any more.
        found.old_fingerprint, found.replaced_at = found.fingerprint, now
        found.fingerprint, found.next_fingerprint = given, None
        db.commit()
    elif given == found.old_fingerprint and (found.replaced_at or now) < now - _GRACE:
        # Two browsers share this session: one of them has a copy, and nothing says which one.
        logger.warning("a session was closed: a key that was replaced was used again")
        audit.record(db, AuditAction.SESSION_COPIED, found.user)
        close(db, found)
        return None
    if found.last_used_at < now - _TOUCH[0 if found.kept else 1]:
        found.last_used_at = now
        db.commit()
    return found


def _over(session: WebSession, now: datetime) -> bool:
    unused, whole = KEPT if session.kept else SHORT
    return session.last_used_at < now - unused or session.created_at < now - whole


def renew(db: Session, session: WebSession, secret: str) -> str | None:
    """Another secret for a browser that stays signed in, once a day.

    A copy of the cookie then stops working, or shows itself. The answer may get lost: the secret
    in use stays good until the browser comes with the new one.
    """
    before = session.renewed_at
    in_use = session.fingerprint == _fingerprint(secret)
    if not session.kept or not in_use or before > utc_now() - _RENEWED:
        return None
    new = crypto.new_secret()
    # Two pages may be opening at once: only one of them gets it.
    given = db.execute(
        update(WebSession)
        .where(WebSession.id == session.id, WebSession.renewed_at == before)
        .values(next_fingerprint=_fingerprint(new), renewed_at=utc_now())
    )
    db.commit()
    return new if cast("CursorResult[Any]", given).rowcount else None


def csrf_token(session: WebSession) -> str:
    """Proof that a request comes from our own pages: other sites cannot read it.

    The same for every page of a session, also when its secret changes.
    """
    return crypto.fingerprint("csrf", str(session.id))


def confirmed(session: WebSession) -> bool:
    """Whether the password was typed a moment ago."""
    return session.confirmed_at > utc_now() - _CONFIRMED


def confirm(db: Session, session: WebSession, password: str) -> None:
    """Type the password again, for what a browser left open must not do."""
    passwords.confirm(session.user, password)
    session.confirmed_at = utc_now()
    db.commit()


def list_own(db: Session, user: User) -> list[WebSession]:
    """The browsers where an account is signed in, the last used first."""
    query = select(WebSession).where(WebSession.user_id == user.id)
    found = db.scalars(query.order_by(WebSession.last_used_at.desc(), WebSession.id.desc()))
    return [session for session in found if not _over(session, utc_now())]


def close_one(db: Session, user: User, session_id: uuid.UUID) -> None:
    """Sign one browser of an account out."""
    session = db.get(WebSession, session_id)
    if session is None or session.user_id != user.id:
        raise AppError(ErrorCode.NOT_FOUND, "Unknown session", 404)
    close(db, session)


def close(db: Session, session: WebSession) -> None:
    """Sign this browser out."""
    db.delete(session)
    db.commit()


def close_others(db: Session, user: User, kept: WebSession | None) -> None:
    """Sign every other browser of an account out. The caller commits."""
    kept_id = kept.id if kept else uuid.UUID(int=0)
    db.execute(delete(WebSession).where(WebSession.user_id == user.id, WebSession.id != kept_id))


def purge(db: Session) -> None:
    """Delete the sessions that no longer count."""
    now = utc_now()
    for kept, (unused, whole) in ((True, KEPT), (False, SHORT)):
        over = or_(WebSession.last_used_at < now - unused, WebSession.created_at < now - whole)
        db.execute(delete(WebSession).where(WebSession.kept.is_(kept), over))


def _fingerprint(secret: str) -> str:
    return crypto.fingerprint("session", secret)
