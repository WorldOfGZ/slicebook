"""Audit log: who did what to the accounts and to the instance, and what was deleted."""

import uuid
from enum import StrEnum

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from slicebook.models.account import User, text_enum
from slicebook.models.base import Base


class AuditAction(StrEnum):
    """Every recorded action. The interface translates it: ``activity.actions.<action>``."""

    ACCESS_GIVEN = "access_given"
    ACCESS_REMOVED = "access_removed"
    ACCOUNT_CREATED = "account_created"
    ACCOUNT_DELETED = "account_deleted"
    ACCOUNT_DISABLED = "account_disabled"
    ACCOUNT_ENABLED = "account_enabled"
    ACCOUNT_EXPORTED = "account_exported"
    BACKUP_DOWNLOADED = "backup_downloaded"
    INSTANCE_SET_UP = "instance_set_up"
    INTEGRATION_CHANGED = "integration_changed"
    ITEM_DELETED = "item_deleted"
    ITEM_ERASED = "item_erased"
    ITEM_RESTORED = "item_restored"
    LINK_CREATED = "link_created"
    LINK_REVOKED = "link_revoked"
    LOGS_CLEARED = "logs_cleared"
    PASSWORD_CHANGED = "password_changed"  # noqa: S105 - the name of an action
    PASSWORD_RESET = "password_reset"  # noqa: S105
    PROJECT_DELETED = "project_deleted"
    RECOVERY_CODE_USED = "recovery_code_used"
    ROLE_CHANGED = "role_changed"
    SESSION_COPIED = "session_copied"
    SETTINGS_CHANGED = "settings_changed"
    SHARE_CREATED = "share_created"
    SHARE_REVOKED = "share_revoked"
    SIGNED_IN = "signed_in"
    SIGN_IN_FAILED = "sign_in_failed"
    TOKEN_CREATED = "token_created"  # noqa: S105
    TOKEN_REVOKED = "token_revoked"  # noqa: S105
    TWO_STEP_OFF = "two_step_off"
    TWO_STEP_ON = "two_step_on"
    USERNAME_CHANGED = "username_changed"


class AuditEntry(Base):
    """One action. Names are read from the accounts, so a deleted account leaves none behind."""

    __tablename__ = "audit_log"

    action: Mapped[AuditAction] = mapped_column(text_enum(AuditAction))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    # The account the action was done to, when it is not the actor's own.
    target_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    # A new role, a former username, the name of a token, the settings changed, what was deleted.
    detail: Mapped[str | None] = mapped_column(String(200), default=None)
    address: Mapped[str | None] = mapped_column(String(45), default=None)

    actor: Mapped[User | None] = relationship(foreign_keys=[actor_id], lazy="joined")
    target: Mapped[User | None] = relationship(foreign_keys=[target_id], lazy="joined")
