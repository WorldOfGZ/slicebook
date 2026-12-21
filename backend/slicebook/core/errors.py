"""Application errors and their codes.

The API answers with a stable code and an English message. The interface translates the code
through the ``errors.<code>`` key of its language files; scripts/validate_i18n.py checks that
every code below has one.
"""

from enum import StrEnum


class ErrorCode(StrEnum):
    """Every code the API can return."""

    ALREADY_SET_UP = "already_set_up"
    CODE_REQUIRED = "code_required"
    CSRF_FAILED = "csrf_failed"
    FORBIDDEN = "forbidden"
    INTERNAL = "internal"
    INVALID_REQUEST = "invalid_request"
    LAST_ADMIN = "last_admin"
    LINK_UNKNOWN = "link_unknown"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    NOT_FOUND = "not_found"
    SIGNED_OUT = "signed_out"
    TOO_MANY_ATTEMPTS = "too_many_attempts"
    UNAVAILABLE = "unavailable"
    USERNAME_TAKEN = "username_taken"
    WRONG_CODE = "wrong_code"
    WRONG_CREDENTIALS = "wrong_credentials"
    WRONG_PASSWORD = "wrong_password"  # noqa: S105 - the name of an error
    WRONG_SETUP_CODE = "wrong_setup_code"


class AppError(Exception):
    """An expected failure, reported to the client with its code."""

    def __init__(
        self, code: ErrorCode, message: str, status_code: int, *, retry_after: int | None = None
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.headers = {"Retry-After": str(retry_after)} if retry_after else None
