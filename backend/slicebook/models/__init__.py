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
from slicebook.models.integration import IntegrationConfig
from slicebook.models.printer import Clue, Offer, Printer
from slicebook.models.project import (
    CENTRED,
    Analysis,
    Cause,
    FileRole,
    FileVersion,
    Hardware,
    Note,
    OldNote,
    Photo,
    Print,
    Project,
    ProjectFile,
    ProjectLink,
    ProjectMember,
    ProjectRole,
    ProjectStatus,
    Result,
    Share,
    Upload,
    WaitingFile,
)
from slicebook.models.setting import Setting
from slicebook.models.trash import TrashEntry, TrashKind

__all__ = [
    "CENTRED",
    "AccountLink",
    "Analysis",
    "ApiToken",
    "AuditAction",
    "AuditEntry",
    "Base",
    "Cause",
    "Clue",
    "FileRole",
    "FileVersion",
    "Hardware",
    "IntegrationConfig",
    "LinkPurpose",
    "Note",
    "Offer",
    "OldNote",
    "Photo",
    "Print",
    "Printer",
    "Project",
    "ProjectFile",
    "ProjectLink",
    "ProjectMember",
    "ProjectRole",
    "ProjectStatus",
    "Result",
    "Role",
    "Scope",
    "Setting",
    "Share",
    "TrashEntry",
    "TrashKind",
    "Upload",
    "User",
    "WaitingFile",
    "WebSession",
]
