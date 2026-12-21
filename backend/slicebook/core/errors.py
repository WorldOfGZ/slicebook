"""Application errors and their codes.

The API answers with a stable code and an English message. The interface translates the code
through the ``errors.<code>`` key of its language files; scripts/validate_i18n.py checks that
every code below has one.
"""

from enum import StrEnum


class ErrorCode(StrEnum):
    """Every code the API can return."""

    INTERNAL = "internal"
    INVALID_REQUEST = "invalid_request"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    NOT_FOUND = "not_found"
    UNAVAILABLE = "unavailable"


class AppError(Exception):
    """An expected failure, reported to the client with its code."""

    def __init__(self, code: ErrorCode, message: str, status_code: int) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
