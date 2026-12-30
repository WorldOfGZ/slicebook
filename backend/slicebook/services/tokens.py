"""Personal API tokens."""

import uuid
from collections.abc import Sequence
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from slicebook.core import crypto
from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import ApiToken, AuditAction, Role, Scope, User
from slicebook.models.base import utc_now
from slicebook.services import audit, projects

# Recognisable in a file or a log, by people and by secret scanners.
PREFIX = "sb_"
# Enough to spot an unused token, without following what a script does.
_TOUCH = timedelta(days=1)


def list_own(db: Session, user: User) -> Sequence[ApiToken]:
    """The tokens of an account, most recent first."""
    return db.scalars(
        select(ApiToken).where(ApiToken.user_id == user.id).order_by(ApiToken.id.desc())
    ).all()


def create(  # noqa: PLR0913 - the choices of the form
    db: Session,
    user: User,
    *,
    name: str,
    scope: Scope,
    days: int | None,
    project_id: uuid.UUID | None = None,
) -> tuple[ApiToken, str]:
    """Create a token. Returns it with its secret, which cannot be read again."""
    if scope == Scope.ADMIN and user.role != Role.ADMIN:
        # It would do nothing today, and open everything the day the account runs the instance.
        raise AppError(ErrorCode.FORBIDDEN, "Only an administrator can make this token", 403)
    if project_id:
        projects.find(db, user, project_id)
    secret = PREFIX + crypto.new_secret()
    token = ApiToken(
        user_id=user.id,
        name=name,
        scope=scope,
        project_id=project_id,
        fingerprint=_fingerprint(secret),
        expires_at=utc_now() + timedelta(days=days) if days else None,
    )
    db.add(token)
    audit.record(db, AuditAction.TOKEN_CREATED, user, detail=name)
    db.commit()
    return token, secret


def find(db: Session, secret: str) -> ApiToken | None:
    """The token of a request, if it still counts."""
    found = db.scalar(select(ApiToken).where(ApiToken.fingerprint == _fingerprint(secret)))
    if found is None or not works(found):
        return None
    now = utc_now()
    if found.last_used_at is None or found.last_used_at < now - _TOUCH:
        found.last_used_at = now
        db.commit()
    return found


def works(token: ApiToken) -> bool:
    """Whether a token still counts."""
    return token.user.active and (token.expires_at is None or token.expires_at > utc_now())


def lower(db: Session, user: User) -> None:
    """Keep the tokens of an account whose role changes away from the instance.

    One that was made in another role would otherwise run it later, unseen. The caller commits.
    """
    db.execute(
        update(ApiToken)
        .where(ApiToken.user_id == user.id, ApiToken.scope == Scope.ADMIN)
        .values(scope=Scope.WRITE)
    )


def revoke(db: Session, user: User, token_id: uuid.UUID) -> None:
    """Delete one of the account's tokens."""
    token = db.get(ApiToken, token_id)
    if token is None or token.user_id != user.id:
        raise AppError(ErrorCode.NOT_FOUND, "Unknown token", 404)
    audit.record(db, AuditAction.TOKEN_REVOKED, user, detail=token.name)
    db.delete(token)
    db.commit()


def _fingerprint(secret: str) -> str:
    return crypto.fingerprint("token", secret)
