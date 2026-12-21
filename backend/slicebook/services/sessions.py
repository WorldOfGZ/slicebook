"""Signing in and out in a browser."""

import uuid
from datetime import timedelta
from typing import NoReturn

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from slicebook.core import crypto, limits
from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import AuditAction, User, WebSession
from slicebook.models.base import utc_now
from slicebook.services import audit, passwords, two_step

# A browser stays signed in as long as it is used within this time.
LIFETIME = timedelta(days=30)
# Precision of the last use: writing at every request would be useless work.
_TOUCH = timedelta(hours=1)


def sign_in(db: Session, username: str, password: str, code: str | None) -> tuple[User, str]:
    """Check the credentials and open a session. Returns the account and the session secret.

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
    limits.accounts.reset(f"sign-in:{username}")
    audit.record(db, AuditAction.SIGNED_IN, user)
    return user, open_session(db, user)


def _refuse(db: Session, user: User | None, code: ErrorCode, message: str) -> NoReturn:
    # The typed name is not recorded: people sometimes type their password there.
    audit.record(db, AuditAction.SIGN_IN_FAILED, user)
    db.commit()
    raise AppError(code, message, 401)


def open_session(db: Session, user: User) -> str:
    """Open a session and return its secret, which is not kept."""
    secret = crypto.new_secret()
    db.add(WebSession(user_id=user.id, fingerprint=_fingerprint(secret)))
    db.commit()
    return secret


def find(db: Session, secret: str) -> WebSession | None:
    """The session of a cookie, if it still counts."""
    found = db.scalar(select(WebSession).where(WebSession.fingerprint == _fingerprint(secret)))
    now = utc_now()
    if found is None or not found.user.active or found.last_used_at < now - LIFETIME:
        return None
    if found.last_used_at < now - _TOUCH:
        found.last_used_at = now
        db.commit()
    return found


def csrf_token(secret: str) -> str:
    """Proof that a request comes from our own pages: other sites cannot read it."""
    return crypto.fingerprint("csrf", secret)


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
    db.execute(delete(WebSession).where(WebSession.last_used_at < utc_now() - LIFETIME))


def _fingerprint(secret: str) -> str:
    return crypto.fingerprint("session", secret)
