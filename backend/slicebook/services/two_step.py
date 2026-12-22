"""Two-step sign-in: time-based codes (RFC 6238) and recovery codes."""

import base64
import hmac
import secrets
import time
from urllib.parse import quote

from cryptography.fernet import InvalidToken
from sqlalchemy.orm import Session

from slicebook.core import crypto
from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import AuditAction, User
from slicebook.services import audit, passwords

# What authenticator applications expect; most ignore any other value.
_PERIOD = 30
_DIGITS = 6
_RECOVERY_CODES = 10
_RECOVERY = "recovery"


def new_secret() -> str:
    """A secret for an authenticator application, in base 32."""
    return base64.b32encode(secrets.token_bytes(20)).decode()


def setup_address(user: User, secret: str) -> str:
    """The content of the QR code."""
    return (
        f"otpauth://totp/Slicebook:{quote(user.username, safe='')}?secret={secret}&issuer=Slicebook"
    )


def code_at(secret: str, step: int) -> str:
    """The code of a period of 30 seconds, counted from 1970."""
    digest = hmac.digest(base64.b32decode(secret), step.to_bytes(8), "sha1")
    offset = digest[-1] & 0x0F
    number = int.from_bytes(digest[offset : offset + 4]) & 0x7FFFFFFF
    return str(number % 10**_DIGITS).zfill(_DIGITS)


def _matching_step(secret: str, code: str, after: int) -> int | None:
    """The period of a valid code. One period of delay is accepted on both sides."""
    now = int(time.time()) // _PERIOD
    for step in (now - 1, now, now + 1):
        if step > after and hmac.compare_digest(code_at(secret, step).encode(), code.encode()):
            return step
    return None


def check(db: Session, user: User, code: str) -> bool:
    """Check a code of the application, or use up a recovery code. The caller commits."""
    typed = crypto.normalize_code(code)
    if len(typed) == _DIGITS:
        try:
            secret = crypto.decrypt(user.totp_secret or "")
        except InvalidToken:  # The instance key was lost: see services/setup.py.
            return False
        step = _matching_step(secret, typed, user.totp_last_step or 0)
        if step is not None:
            user.totp_last_step = step
        return step is not None
    fingerprint = crypto.fingerprint(_RECOVERY, typed)
    if fingerprint not in user.recovery_codes:
        return False
    user.recovery_codes = [other for other in user.recovery_codes if other != fingerprint]
    audit.record(db, AuditAction.RECOVERY_CODE_USED, user)
    return True


def turn_on(db: Session, user: User, secret: str, code: str, password: str) -> list[str]:
    """Turn two-step sign-in on, once the application shows the right code.

    Returns the recovery codes, which cannot be read again.
    """
    passwords.confirm(user, password)
    step = _matching_step(secret, crypto.normalize_code(code), 0)
    if step is None:
        raise AppError(ErrorCode.WRONG_CODE, "Wrong two-step code", 403)
    codes = [crypto.new_readable_code() for _ in range(_RECOVERY_CODES)]
    user.totp_secret = crypto.encrypt(secret)
    user.totp_last_step = step
    user.recovery_codes = [
        crypto.fingerprint(_RECOVERY, crypto.normalize_code(code)) for code in codes
    ]
    audit.record(db, AuditAction.TWO_STEP_ON, user)
    db.commit()
    return codes


def turn_off(db: Session, user: User, actor: User | None) -> None:
    """Turn two-step sign-in off, for oneself or for someone who lost their phone."""
    user.totp_secret = None
    user.totp_last_step = None
    user.recovery_codes = []
    audit.record(db, AuditAction.TWO_STEP_OFF, actor, target=None if actor is user else user)
    db.commit()
