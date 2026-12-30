"""What an account may do in a project."""

import uuid

from sqlalchemy import Select
from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import Project, ProjectMember, ProjectRole, Role, User

_LEVEL = {role: level for level, role in enumerate(ProjectRole)}
_ASKED = "rights"


def role_in(project: Project, user: User) -> ProjectRole | None:
    """The role of an account in a project, or nothing when it cannot even see it."""
    if user.role == Role.ADMIN:
        return ProjectRole.OWNER
    for member in project.members:
        if member.user_id == user.id:
            return capped(member.role, user)
    return None


def visible[*Columns](query: Select[*Columns], user: User) -> Select[*Columns]:
    """Of a query that has the projects in it, only what the account can see."""
    if user.role == Role.ADMIN:
        return query
    return query.join(ProjectMember, ProjectMember.project_id == Project.id).where(
        ProjectMember.user_id == user.id
    )


def capped(role: ProjectRole, user: User) -> ProjectRole:
    """An account that can only view never does more, whatever the project says."""
    return ProjectRole.VIEWER if user.role == Role.VIEWER else role


def can_edit(project: Project, user: User) -> bool:
    """Whether an account may change what is in a project."""
    return allows(role_in(project, user), ProjectRole.EDITOR)


def require(db: Session, project: Project | None, user: User, needed: ProjectRole) -> Project:
    """Refuse an account without this role. A stranger does not learn that the project exists.

    The session remembers what was asked: see ``check_again``.
    """
    role = role_in(project, user) if project and user.active else None
    if project is None or role is None:
        raise AppError(ErrorCode.NOT_FOUND, "Unknown project", 404)
    if not allows(role, needed):
        raise AppError(ErrorCode.FORBIDDEN, f"Only for a project {needed}", 403)
    asked = _asked(db)
    if project.id not in asked or not allows(asked[project.id][1], needed):
        asked[project.id] = (user.id, needed)
    return project


def check_again(db: Session, project: Project) -> None:
    """Refuse who lost their role between the start of a request and their turn (docs/adr/0051).

    Called alone with the project, on fresh data. Nothing was asked for what the application does by
    itself, nor for a project that the request has just created.
    """
    asked = _asked(db)
    if project.id in asked:
        user_id, needed = asked[project.id]
        user = db.get(User, user_id)
        if user is None:
            raise AppError(ErrorCode.NOT_FOUND, "Unknown project", 404)
        require(db, project, user, needed)


def _asked(db: Session) -> dict[uuid.UUID, tuple[uuid.UUID, ProjectRole]]:
    """What the request behind a session needs, for each project."""
    return db.info.setdefault(_ASKED, {})


def allows(role: ProjectRole | None, needed: ProjectRole) -> bool:
    """Whether a role includes another."""
    return role is not None and _LEVEL[role] >= _LEVEL[needed]
