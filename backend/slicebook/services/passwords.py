"""Password hashing, with Argon2id."""

import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from threading import BoundedSemaphore

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from sqlalchemy.orm import Session

from slicebook.core import limits
from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import User
from slicebook.services import guard

# The library's defaults follow RFC 9106 for a machine with little memory: 64 MiB per hash.
_hasher = PasswordHasher()
# A burst of sign-ins must not fill the memory of a small server.
_slots = BoundedSemaphore(2)


def _normalize(password: str) -> str:
    # The same accent may be typed as one character or two, depending on the keyboard.
    return unicodedata.normalize("NFKC", password)


def hash_password(password: str) -> str:
    """Hash a password for storage."""
    with _slots:
        return _hasher.hash(_normalize(password))


_NO_ACCOUNT = hash_password("no account has this password")


def matches(password: str, password_hash: str | None) -> bool:
    """Check a password. Without a hash, take as long as usual and answer no."""
    with _slots:
        try:
            _hasher.verify(password_hash or _NO_ACCOUNT, _normalize(password))
        except VerificationError:
            return False
    return password_hash is not None


def confirm(user: User, password: str) -> None:
    """Ask for the password again before a sensitive change, or refuse it."""
    key = f"confirm:{user.id}"
    limits.accounts.take(key)
    if not matches(password, user.password_hash):
        raise AppError(ErrorCode.WRONG_PASSWORD, "Wrong password", 403)
    limits.accounts.reset(key)


@contextmanager
def proven(db: Session, user: User, password: str) -> Iterator[None]:
    """Ask for the password again, then change the account alone."""
    confirm(user, password)
    with unchanged(db, user, user.password_hash):
        yield


@contextmanager
def unchanged(db: Session, user: User, checked: str) -> Iterator[None]:
    """Change an account alone, if its password is still the one that was checked.

    Checking takes a while. The one that was typed is worth nothing once it was replaced: someone
    may just have taken their account back.
    """
    user_id = user.id
    with guard.alone(db):
        found = db.get(User, user_id)
        if found is None or not found.active or found.password_hash != checked:
            raise AppError(ErrorCode.WRONG_PASSWORD, "The password changed meanwhile", 403)
        yield
