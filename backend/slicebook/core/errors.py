"""Application errors and their codes.

The API answers with a stable code and an English message. The interface translates the code
through the ``errors.<code>`` key of its language files, and scripts/validate_i18n.py checks that
every code below has one.
"""

from enum import StrEnum


class ErrorCode(StrEnum):
    """Every code the API can return."""

    ALREADY_SET_UP = "already_set_up"
    ARTICLE_EXISTS = "article_exists"
    ARTICLE_USED = "article_used"
    CATEGORY_EXISTS = "category_exists"
    CHANGED_MEANWHILE = "changed_meanwhile"
    CODE_REQUIRED = "code_required"
    CONFIRM_PASSWORD = "confirm_password"  # noqa: S105 - the name of an error
    COPY_FAILED = "copy_failed"
    CSRF_FAILED = "csrf_failed"
    DISK_FULL = "disk_full"
    EXPORT_TOO_NEW = "export_too_new"
    FILE_DAMAGED = "file_damaged"
    FILE_MISSING = "file_missing"
    FORBIDDEN = "forbidden"
    INTEGRATION_FAILED = "integration_failed"
    INTERNAL = "internal"
    INVALID_REQUEST = "invalid_request"
    JOB_GONE = "job_gone"
    JOURNAL_OFF = "journal_off"
    LAST_ADMIN = "last_admin"
    LAST_OWNER = "last_owner"
    LIBRARY_UNAVAILABLE = "library_unavailable"
    LINK_UNKNOWN = "link_unknown"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    NAME_TAKEN = "name_taken"
    NOT_FOUND = "not_found"
    PASSWORD_REQUIRED = "password_required"  # noqa: S105 - the name of an error
    SHARING_OFF = "sharing_off"
    SIGNED_OUT = "signed_out"
    TOO_LARGE = "too_large"
    TOO_MANY_ATTEMPTS = "too_many_attempts"
    UNAVAILABLE = "unavailable"
    UNKNOWN_ACCOUNT = "unknown_account"
    UNREADABLE_PHOTO = "unreadable_photo"
    USERNAME_TAKEN = "username_taken"
    WRONG_CODE = "wrong_code"
    WRONG_CONTENT = "wrong_content"
    WRONG_CREDENTIALS = "wrong_credentials"
    WRONG_EXTENSION = "wrong_extension"
    WRONG_PASSWORD = "wrong_password"  # noqa: S105 - the name of an error
    WRONG_SETTINGS = "wrong_settings"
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
