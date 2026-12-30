"""Random secrets, and the instance key that protects those kept in the database.

The key is generated in ``/data`` at the first start. A copy of the database alone is then not
enough to use a session, a token or a two-step secret (docs/adr/0009).
"""

import hashlib
import hmac
import os
import secrets
from functools import lru_cache
from pathlib import Path
from threading import Lock

from cryptography.fernet import Fernet, InvalidToken

from slicebook.core.config import get_settings

__all__ = [
    "InvalidToken",
    "decrypt",
    "encrypt",
    "fingerprint",
    "following",
    "new_readable_code",
    "new_secret",
    "normalize_code",
]


_one_by_one = Lock()


@lru_cache
def _key() -> bytes:
    with _one_by_one:
        # Two first requests at once: the second one must not read a file that is still empty.
        return _made_or_read(get_settings().key_path)


def _made_or_read(path: Path) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        if key := path.read_bytes().strip():
            return key
        # A stop or a full disk, just before it was written. Everyone knows an empty key.
        path.unlink()
        return _made_or_read(path)
    key = Fernet.generate_key()
    try:
        with os.fdopen(descriptor, "wb") as file:
            file.write(key)
    except OSError:
        path.unlink(missing_ok=True)
        raise
    return key


def encrypt(value: str) -> str:
    """Encrypt a secret that must be read again, such as a password of an integration."""
    return Fernet(_key()).encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    """Reverse ``encrypt``. Raises ``InvalidToken`` with another key."""
    return Fernet(_key()).decrypt(value.encode()).decode()


def fingerprint(purpose: str, secret: str) -> str:
    """Digest of a secret that only needs to be recognised: session, token, link, code."""
    key = hashlib.sha256(b"fingerprint" + _key()).digest()
    return hmac.new(key, f"{purpose}:{secret}".encode(), "sha256").hexdigest()


def following(secret: str, moment: str) -> str:
    """The secret that comes after another one, the same for everyone who asks with it.

    Nothing that is kept gives it: it takes the one before, and the key of the instance.
    """
    key = hashlib.sha256(b"following" + _key()).digest()
    return hmac.new(key, f"{moment}:{secret}".encode(), "sha256").hexdigest()


def new_secret() -> str:
    """256 random bits, safe in a header, a cookie or an address."""
    return secrets.token_urlsafe(32)


# Without the characters that look alike: 0 O 1 I L.
_READABLE = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


def new_readable_code() -> str:
    """A code that a person copies by hand, 59 bits: ``K7QF-93MX-TDRA``."""
    return "-".join("".join(secrets.choice(_READABLE) for _ in range(4)) for _ in range(3))


def normalize_code(code: str) -> str:
    """Accept a code typed in lower case, or with other separators."""
    return "".join(character for character in code.upper() if character.isalnum())
