"""First start: the setup code and the first account.

Whoever creates the first account owns the instance. The code proves that they can read the logs
or the files of the container, which nobody else can (docs/adr/0007).
"""

import hmac
import os
from contextlib import suppress
from threading import Lock

from sqlalchemy.orm import Session

from slicebook.core import crypto
from slicebook.core.config import get_settings
from slicebook.core.errors import AppError, ErrorCode
from slicebook.core.logging import get_logger
from slicebook.models import AuditAction, Role, WebSession
from slicebook.services import accounts, audit, guard, passwords, sessions

logger = get_logger(__name__)

_one_by_one = Lock()


def setup_code() -> str:
    """The code of an instance without an account. It stays the same after a restart."""
    path = get_settings().setup_code_path
    with _one_by_one:
        with suppress(FileNotFoundError):
            if code := path.read_text(encoding="ascii").strip():
                return code
        # In one step. A stop or a full disk in the middle would leave an empty file, and an empty
        # code that anyone can type.
        code, draft = crypto.new_readable_code(), path.with_suffix(".part")
        draft.unlink(missing_ok=True)
        descriptor = os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="ascii") as file:
            file.write(code)
        draft.replace(path)
    return code


def announce(db: Session) -> None:
    """Write the setup code to the container logs while there is no account.

    The only secret that is ever logged: it is worth nothing once the first account exists.
    """
    if not accounts.any_account(db):
        logger.warning(
            "no account yet, open Slicebook and enter this code", setup_code=setup_code()
        )
    elif not get_settings().key_path.exists():
        logger.error(
            "secret.key is missing from the data folder: restore it from a backup, or everyone "
            "has to sign in again, tokens stop working and two-step sign-in has to be reset"
        )


def complete(db: Session, code: str, username: str, password: str) -> tuple[WebSession, str]:
    """Create the first account, an administrator. Returns its session, with its secret."""
    _nobody_yet(db)
    typed, expected = (crypto.normalize_code(text) for text in (code, setup_code()))
    if not hmac.compare_digest(typed.encode(), expected.encode()):
        raise AppError(ErrorCode.WRONG_SETUP_CODE, "Wrong setup code", 403)
    hashed = passwords.hash_password(password)
    with guard.alone(db):
        # Once: another request may have come with the same code.
        _nobody_yet(db)
        user = accounts.add(db, username, hashed, Role.ADMIN)
        audit.record(db, AuditAction.INSTANCE_SET_UP, user)
        opened = sessions.open_session(db, user)
        get_settings().setup_code_path.unlink(missing_ok=True)
    return opened


def _nobody_yet(db: Session) -> None:
    if accounts.any_account(db):
        raise AppError(ErrorCode.ALREADY_SET_UP, "This instance already has an account", 409)
