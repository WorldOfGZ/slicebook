"""What an account may do in a project."""

from sqlalchemy import Select

from slicebook.models import Project, ProjectMember, ProjectRole, Role, User

_LEVEL = {role: level for level, role in enumerate(ProjectRole)}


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


def allows(role: ProjectRole | None, needed: ProjectRole) -> bool:
    """Whether a role includes another."""
    return role is not None and _LEVEL[role] >= _LEVEL[needed]
