"""SQLAlchemy models. Import every model here so that Alembic sees it."""

from slicebook.models.account import (
    AccountLink,
    ApiToken,
    LinkPurpose,
    Role,
    Scope,
    User,
    WebSession,
)
from slicebook.models.audit import AuditAction, AuditEntry
from slicebook.models.base import Base
from slicebook.models.project import (
    Analysis,
    FileRole,
    FileVersion,
    Note,
    Photo,
    Project,
    ProjectFile,
    ProjectLink,
    ProjectMember,
    ProjectRole,
    ProjectStatus,
    Upload,
)
from slicebook.models.setting import Setting
from slicebook.models.trash import TrashEntry, TrashKind

__all__ = [
    "AccountLink",
    "Analysis",
    "ApiToken",
    "AuditAction",
    "AuditEntry",
    "Base",
    "FileRole",
    "FileVersion",
    "LinkPurpose",
    "Note",
    "Photo",
    "Project",
    "ProjectFile",
    "ProjectLink",
    "ProjectMember",
    "ProjectRole",
    "ProjectStatus",
    "Role",
    "Scope",
    "Setting",
    "TrashEntry",
    "TrashKind",
    "Upload",
    "User",
    "WebSession",
]
