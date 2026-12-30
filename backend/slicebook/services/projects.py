"""Projects, and who may do what in them."""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from typing import NamedTuple

from sqlalchemy import ColumnElement, case, func, null, or_, select, true, union_all
from sqlalchemy.orm import InstrumentedAttribute, Session, load_only

from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import (
    Analysis,
    AuditAction,
    FileVersion,
    Photo,
    Project,
    ProjectFile,
    ProjectMember,
    ProjectRole,
    ProjectStatus,
    Role,
    User,
)
from slicebook.services import audit, changes, copies, rights, trash
from slicebook.storage import kinds, library, locks, names

type Drawn = tuple[FileVersion, int | None]

_GOOD = FileVersion.number == ProjectFile.good


class Cover(NamedTuple):
    """A photo that stands for a project, and what small pictures show of it."""

    id: uuid.UUID
    framing: int


@dataclass(frozen=True)
class Overview:
    """What a list of projects shows."""

    project: Project
    role: ProjectRole
    files: int
    # Only when there is a single file: the version of several files has no meaning.
    version: int | None
    # A photo, when no object stands for it.
    cover: Cover | None
    # The last version with a picture, with the plate if it is sliced.
    object: Drawn | None


def find(db: Session, user: User, project_id: uuid.UUID) -> tuple[Project, ProjectRole]:
    """A project and the role of the account in it. A stranger does not learn that it exists."""
    project = db.get(Project, project_id)
    role = rights.role_in(project, user) if project else None
    if project is None or role is None:
        raise AppError(ErrorCode.NOT_FOUND, "Unknown project", 404)
    return project, role


def list_visible(db: Session, user: User) -> list[Overview]:
    """The projects an account can see, the last changed first."""
    counts = db.execute(
        select(
            ProjectFile.project_id,
            func.count(ProjectFile.id.distinct()),
            func.coalesce(
                func.max(case((_GOOD, FileVersion.number))), func.max(FileVersion.number)
            ),
        )
        .outerjoin(FileVersion)
        .group_by(ProjectFile.project_id)
    )
    files = {project_id: (count, version) for project_id, count, version in counts}
    objects, covers = pictures(db)
    found = []
    for project, role in _with_role(db, user):
        count, version = files.get(project.id, (0, None))
        found.append(
            Overview(
                project,
                role,
                count,
                version if count == 1 else None,
                covers.get(project.id),
                objects.get(project.id),
            )
        )
    return found


def _with_role(db: Session, user: User) -> list[tuple[Project, ProjectRole]]:
    """In one question: a project can be created or left between two."""
    query = select(Project).order_by(Project.updated_at.desc(), Project.id.desc())
    if user.role == Role.ADMIN:
        return [(project, ProjectRole.OWNER) for project in db.scalars(query)]
    rows = db.execute(
        query.add_columns(ProjectMember.role)
        .join(ProjectMember)
        .where(ProjectMember.user_id == user.id)
    )
    return [(project, rights.capped(role, user)) for project, role in rows]


def pictures(
    db: Session, *among: ColumnElement[bool]
) -> tuple[dict[uuid.UUID, Drawn], dict[uuid.UUID, Cover]]:
    """What stands for each project: an object, or a photo for those that are not in the first.

    It is what someone chose, or its first object, or its first photo. A file that was chosen
    before anyone looked at it has no picture yet: the first object stands in for it.
    """
    of, chosen = ProjectFile.project_id, select(Project.cover).where(Project.cover.is_not(None))
    objects = drawn(db, of, *among) | drawn(db, of, ProjectFile.id.in_(chosen), *among)
    about = select(Photo.project_id, Photo.id, Photo.framing)
    first = select(func.min(Photo.id)).group_by(Photo.project_id)
    photos = {
        owner: Cover(photo_id, framing)
        for owner, photo_id, framing in db.execute(about.where(Photo.id.in_(first)))
    }
    for owner, photo_id, framing in db.execute(about.where(Photo.id.in_(chosen))):
        photos[owner] = Cover(photo_id, framing)
        objects.pop(owner, None)
    return objects, photos


def drawn(
    db: Session, of: InstrumentedAttribute[uuid.UUID], *among: ColumnElement[bool]
) -> dict[uuid.UUID, Drawn]:
    """What there is to show of each project or file: an object before a plate, then the first file.

    A file shows its good version, or the last one. A version has no picture until someone looks at
    it: the one before stands in for it. The database chooses: a library has thousands of versions,
    and shows one for each project.
    """
    about = (of.label("owner"), FileVersion.id.label("version_id"))
    last_first = (ProjectFile.id, case((_GOOD, 0), else_=1), FileVersion.number.desc())
    objects = (
        select(
            *about,
            null().label("plate"),
            func.row_number().over(partition_by=of, order_by=last_first).label("rank"),
        )
        .join(FileVersion, FileVersion.file_id == ProjectFile.id)
        .where(func.json_type(FileVersion.picture) == "object", *among)
        .subquery()
    )
    each = func.json_each(FileVersion.details, "$.plates").table_valued("key", "value")
    plates = (
        select(
            *about,
            func.json_extract(each.c.value, "$.number").label("plate"),
            func.row_number()
            .over(partition_by=of, order_by=(*last_first, each.c.key))
            .label("rank"),
        )
        .join(FileVersion, FileVersion.file_id == ProjectFile.id)
        .join(each, true())
        .where(
            func.json_extract(each.c.value, "$.picture") == 1,
            of.not_in(select(objects.c.owner)),
            *among,
        )
        .subquery()
    )
    chosen = union_all(*(select(one).where(one.c.rank == 1) for one in (objects, plates)))
    first = chosen.subquery()
    rows = db.execute(
        select(first.c.owner, FileVersion, first.c.plate)
        .join(first, FileVersion.id == first.c.version_id)
        .options(load_only(FileVersion.file_id, FileVersion.number, FileVersion.picture))
    )
    return {owner: (version, plate) for owner, version, plate in rows}


def undrawn(db: Session, user: User) -> list[tuple[FileVersion, ProjectFile, Project]]:
    """The files that have a shape and no picture yet, in the projects that someone may change.

    Only the version that stands for the file. The server does not read geometry: a browser has to
    draw them (docs/adr/0016).
    """
    if user.role == Role.VIEWER:
        return []
    first = func.row_number().over(
        partition_by=ProjectFile.id, order_by=(case((_GOOD, 0), else_=1), FileVersion.number.desc())
    )
    standing = (
        select(FileVersion.id.label("version_id"), first.label("rank"))
        .join(ProjectFile, FileVersion.file_id == ProjectFile.id)
        .where(or_(*(ProjectFile.name.iendswith(one) for one in kinds.DRAWN)))
        .subquery()
    )
    rows = db.execute(
        select(FileVersion, ProjectFile, Project)
        .join(standing, FileVersion.id == standing.c.version_id)
        .join(ProjectFile, FileVersion.file_id == ProjectFile.id)
        .join(Project, ProjectFile.project_id == Project.id)
        .where(
            standing.c.rank == 1,
            # Nothing is written as a JSON null.
            func.coalesce(func.json_type(FileVersion.picture), "null") == "null",
            # A 3MF may have the pictures of its slicer, once it is read.
            FileVersion.analysis.not_in((Analysis.PENDING, Analysis.AWAY)),
            copies.open_to(user, ProjectRole.EDITOR, ProjectRole.OWNER),
        )
        .order_by(Project.updated_at.desc(), ProjectFile.id)
    )
    return [
        (version, file, project)
        for version, file, project in rows
        if names.split(file.name)[1].lower() in kinds.DRAWN
        and not any(plate["picture"] for plate in (version.details or {}).get("plates", []))
    ]


@dataclass(frozen=True)
class Credit:
    """Who designed a model, its licence and its page. None of them is known from a file alone."""

    designer: str | None = None
    license: str | None = None
    origin: str | None = None


def create(db: Session, user: User, title: str, description: str, status: ProjectStatus) -> Project:
    """Create a project and its folder."""
    if user.role == Role.VIEWER:
        raise AppError(ErrorCode.FORBIDDEN, "This account can only view projects", 403)
    with locks.held(locks.LIBRARY):
        if db.scalar(select(Project.id).limit(1)) is not None:
            library.check_present()
        project = Project(
            title=title,
            description=description,
            status=status,
            folder=changes.free_folder(db, title),
            created_by=user.id,
            members=[ProjectMember(user_id=user.id, role=ProjectRole.OWNER, created_by=user.id)],
        )
        library.create_folder(project.folder)
        db.add(project)
        db.commit()
    changes.write_copies(db, project)
    return project


def clean_tags(tags: Iterable[str]) -> list[str]:
    """In lower case, each one once, in the order they were given."""
    return list(dict.fromkeys(" ".join(tag.lower().split()) for tag in tags if tag.strip()))


def change(  # noqa: PLR0913 - the fields of a project
    db: Session,
    project_id: uuid.UUID,
    *,
    title: str | None = None,
    description: str | None = None,
    status: ProjectStatus | None = None,
    tags: list[str] | None = None,
    credit: Credit | None = None,
) -> Project:
    """Change what is said about a project. A new title renames its folder."""
    with changes.to(db, project_id) as project:
        if title is not None and title != project.title:
            _rename(db, project, title)
        if description is not None:
            project.description = description
        if status is not None:
            project.status = status
        if tags is not None:
            project.tags = clean_tags(tags)
        if credit is not None:
            name(project, credit)
    return project


def name(project: Project, credit: Credit) -> None:
    """Write who designed a model. What is absent stays as it is."""
    if credit.designer is not None:
        project.designer = credit.designer
    if credit.license is not None:
        project.license = credit.license
    if credit.origin is not None:
        project.origin = credit.origin


def choose_cover(db: Session, project_id: uuid.UUID, item_id: uuid.UUID | None) -> Project:
    """Choose the file or the photo that stands for a project. Nothing is the first object."""
    with changes.to(db, project_id) as project:
        if item_id is not None:
            changes.child([*project.files, *project.photos], item_id)
        project.cover = item_id
    return project


def cover_of(project: Project) -> uuid.UUID | None:
    """What was chosen to stand for a project, while it is there."""
    there = {item.id for item in (*project.files, *project.photos)}
    return project.cover if project.cover in there else None


def _rename(db: Session, project: Project, title: str) -> None:
    if changes.folder_name(title) == changes.folder_name(project.title):
        project.title = title
        return
    with locks.held(locks.LIBRARY):
        before, folder = (project.title, project.folder), changes.free_folder(db, title)
        project.moving_from = project.folder
        project.title, project.folder = title, folder
        # Written down first: if the server stops now, the next start finishes the job.
        db.commit()
        try:
            library.move((before[1],), (folder,))
        except AppError:
            project.title, project.folder = before
            project.moving_from = None
            db.commit()
            raise
        project.moving_from = None


def delete(db: Session, project_id: uuid.UUID, actor: User) -> None:
    """Move a project to the trash. What the application did not put in its folder stays."""
    with changes.alone(db, project_id) as project:
        trash.put_project(db, project, actor)


def give_access(
    db: Session, project_id: uuid.UUID, actor: User, username: str, role: ProjectRole
) -> Project:
    """Let someone in, or change what they may do."""
    user = db.scalar(select(User).where(User.username == username))
    if user is None:
        raise AppError(ErrorCode.UNKNOWN_ACCOUNT, "No account has this username", 404)
    with changes.to(db, project_id) as project:
        member = _member(project, user.id)
        if member is None:
            project.members.append(
                ProjectMember(user_id=user.id, user=user, role=role, created_by=actor.id)
            )
        else:
            if role != ProjectRole.OWNER:
                _keep_an_owner(project, member)
            member.role = role
        audit.record(
            db, AuditAction.ACCESS_GIVEN, actor, target=user, detail=f"{project.title}: {role}"
        )
    return project


def remove_access(db: Session, project_id: uuid.UUID, actor: User, user_id: uuid.UUID) -> None:
    """Take someone out of a project. Anyone can leave by themselves."""
    with changes.to(db, project_id) as project:
        if user_id != actor.id:
            rights.require(db, project, actor, ProjectRole.OWNER)
        member = _member(project, user_id)
        if member is None:
            raise AppError(ErrorCode.NOT_FOUND, "This account is not in the project", 404)
        _keep_an_owner(project, member)
        audit.record(
            db, AuditAction.ACCESS_REMOVED, actor, target=member.user, detail=project.title
        )
        project.members.remove(member)


def memberships(db: Session, user: User) -> list[tuple[Project, ProjectMember]]:
    """The projects someone was let into, for the export of an account."""
    query = (
        select(Project, ProjectMember)
        .join(ProjectMember, ProjectMember.project_id == Project.id)
        .where(ProjectMember.user_id == user.id)
        .order_by(Project.id)
    )
    return [(project, member) for project, member in db.execute(query)]


def _member(project: Project, user_id: uuid.UUID) -> ProjectMember | None:
    return next((member for member in project.members if member.user_id == user_id), None)


def _keep_an_owner(project: Project, leaving: ProjectMember) -> None:
    others = (member for member in project.members if member is not leaving)
    if leaving.role == ProjectRole.OWNER and all(
        member.role != ProjectRole.OWNER for member in others
    ):
        raise AppError(ErrorCode.LAST_OWNER, "The project must keep an owner", 409)
