"""Projects, their members, their notes and their links."""

import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Body, Query, status
from fastapi.responses import StreamingResponse

from slicebook.api.access import CallerDep, ConfirmedDep, Db, EditorDep, OwnerDep, ViewerDep
from slicebook.api.v1.files import describe_files, describe_picture, disposition
from slicebook.api.v1.planned import describe_planned
from slicebook.api.v1.prints import describe_prints
from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import CENTRED, Project, ProjectRole, ProjectStatus, Role, User
from slicebook.models import Note as NoteRow
from slicebook.schemas.projects import (
    Complete,
    CountedFile,
    CreditProposal,
    Hardware,
    HardwareCount,
    KnownHardware,
    Made,
    Member,
    NeededArticle,
    NewHardware,
    NewMember,
    NewNote,
    NewProject,
    NewProjectLink,
    Note,
    NoteUpdate,
    OldNote,
    Photo,
    ProjectCover,
    ProjectLink,
    ProjectSize,
    ProjectSummary,
    ProjectUpdate,
    ProjectView,
)
from slicebook.services import (
    archives,
    articles,
    changes,
    costs,
    credits,
    hardware,
    instance,
    made,
    notes,
    projects,
    rights,
    sizes,
)

router = APIRouter(prefix="/projects", tags=["projects"])
known = APIRouter(prefix="/hardware", tags=["projects"])
_CREATED = status.HTTP_201_CREATED
_DONE = status.HTTP_204_NO_CONTENT


def _describe(db: Db, project: Project, user: User) -> ProjectView:
    """A project as the caller sees it, also after a change that moved their own rights."""
    role = rights.role_in(project, user)
    if role is None:
        raise AppError(ErrorCode.NOT_FOUND, "Unknown project", 404)
    estimate = costs.estimator(db)
    journal = instance.read(db).print_journal
    gave = made.of(project) if journal and costs.shown(db) else None
    # What was taken out of a note may have been for a reason: only editors are told of it.
    older = notes.counts(db, project) if rights.allows(role, ProjectRole.EDITOR) else {}
    return ProjectView(
        id=project.id,
        title=project.title,
        description=project.description,
        status=project.status,
        tags=project.tags,
        designer=project.designer,
        license=project.license,
        origin=project.origin,
        cover=projects.cover_of(project),
        role=role,
        folder=project.folder if user.role == Role.ADMIN else None,
        size=ProjectSize.model_validate(sizes.of(db, project)),
        created_at=project.created_at,
        updated_at=project.updated_at,
        files=describe_files(db, project.files, estimate),
        notes=[_describe_note(note, older.get(note.id, 0)) for note in project.notes],
        photos=[Photo.model_validate(photo) for photo in project.photos],
        links=[ProjectLink.model_validate(link) for link in project.links],
        hardware=[Hardware.model_validate(one) for one in project.hardware],
        complete=_count(costs.complete(db, project, estimate)),
        prints=describe_prints(db, project.prints) if journal else [],
        planned=describe_planned(db, project) if journal else [],
        made=Made.model_validate(gave) if gave else None,
        members=[
            Member(
                user_id=member.user_id,
                username=member.user.username,
                role=rights.capped(member.role, member.user),
            )
            for member in project.members
        ],
    )


def _describe_note(note: NoteRow, older: int) -> Note:
    return Note.model_validate(note).model_copy(update={"older": older})


def _count(found: costs.Complete) -> Complete:
    return Complete(
        files=[
            CountedFile(
                file_id=one.file.id,
                number=one.version.number,
                seconds=one.seconds,
                grams=one.grams,
                total=one.total,
            )
            for one in found.files
        ],
        hardware=found.hardware,
        total=found.total,
        price=found.price,
        currency=found.currency,
    )


@router.get("", operation_id="listProjects")
def list_projects(
    db: Db,
    caller: CallerDep,
    status: Annotated[ProjectStatus | None, Query(description="Only this status")] = None,
) -> list[ProjectSummary]:
    """The projects the caller can see, the last changed first."""
    return [
        ProjectSummary(
            id=found.project.id,
            title=found.project.title,
            status=found.project.status,
            tags=found.project.tags,
            role=found.role,
            created_at=found.project.created_at,
            updated_at=found.project.updated_at,
            files=found.files,
            version=found.version,
            cover=found.cover.id if found.cover else None,
            cover_framing=found.cover.framing if found.cover else CENTRED,
            object=describe_picture(*found.object) if found.object else None,
        )
        for found in projects.list_visible(db, caller.user)
        if status is None or found.project.status == status
    ]


@router.get("/sizes", operation_id="listProjectSizes")
def list_project_sizes(db: Db, caller: CallerDep) -> dict[uuid.UUID, int]:
    """What each project that the caller can see takes in all, in bytes, by its identifier.

    Apart from the list of projects, which does not wait for the disk. An empty one is left out.
    """
    return sizes.visible(db, caller.user)


@router.post("", operation_id="createProject", status_code=_CREATED)
def create_project(db: Db, caller: CallerDep, body: NewProject) -> ProjectView:
    """Create a project, and its folder in the library."""
    project = projects.create(db, caller.user, body.title, body.description, body.status)
    credit = projects.Credit(body.designer, body.license, body.origin)
    if body.tags or credit != projects.Credit("", "", ""):
        project = projects.change(db, project.id, tags=body.tags, credit=credit)
    return _describe(db, project, caller.user)


@router.get("/{project_id}", operation_id="getProject")
def get_project(db: Db, access: ViewerDep) -> ProjectView:
    """A project with everything it contains."""
    return _describe(db, access.project, access.user)


@router.patch("/{project_id}", operation_id="updateProject")
def update_project(db: Db, access: EditorDep, body: ProjectUpdate) -> ProjectView:
    """Change a project. A new title renames its folder."""
    project = projects.change(
        db,
        access.project.id,
        title=body.title,
        description=body.description,
        status=body.status,
        tags=body.tags,
        credit=projects.Credit(body.designer, body.license, body.origin),
    )
    return _describe(db, project, access.user)


@router.get("/{project_id}/credits", operation_id="listCreditProposals")
def list_credit_proposals(access: EditorDep) -> list[CreditProposal]:
    """What the 3MF files of a project say of who designed them, to fill in what is empty.

    They are read each time, and what they say is not kept.
    """
    return [CreditProposal.model_validate(one) for one in credits.proposed(access.project)]


@router.put("/{project_id}/cover", operation_id="chooseCover")
def choose_cover(db: Db, access: EditorDep, body: ProjectCover) -> ProjectView:
    """Choose the file or the photo that stands for a project in lists, and that opens first."""
    project = projects.choose_cover(db, access.project.id, body.item_id)
    return _describe(db, project, access.user)


@router.delete("/{project_id}", operation_id="deleteProject", status_code=_DONE)
def delete_project(db: Db, access: OwnerDep) -> None:
    """Move a project to the trash, with all it contains."""
    projects.delete(db, access.project.id, access.user)


@router.get("/{project_id}/export", operation_id="exportProject", response_class=StreamingResponse)
def export_project(access: ViewerDep) -> StreamingResponse:
    """Everything about a project in one archive, laid out like the library.

    It can be imported again, here or in another instance, with its history.
    """
    # Looked for before the first byte is sent: one that is missing is then an error, and not an
    # archive that stops in the middle, which some browsers keep as if it were whole.
    contents = list(archives.of_project(access.project))
    name = f"{changes.folder_name(access.project.title)}.zip"
    return StreamingResponse(
        archives.stream(contents),
        media_type="application/zip",
        headers={"Content-Disposition": disposition(name)},
    )


@router.put("/{project_id}/members", operation_id="setMember")
def set_member(db: Db, access: OwnerDep, _caller: ConfirmedDep, body: NewMember) -> ProjectView:
    """Let someone in, or change what they may do."""
    project = projects.give_access(db, access.project.id, access.user, body.username, body.role)
    return _describe(db, project, access.user)


@router.delete("/{project_id}/members/{user_id}", operation_id="removeMember", status_code=_DONE)
def remove_member(db: Db, access: ViewerDep, user_id: uuid.UUID) -> None:
    """Take someone out of a project. Anyone can leave by themselves."""
    projects.remove_access(db, access.project.id, access.user, user_id)


@router.post("/{project_id}/notes", operation_id="createNote", status_code=_CREATED)
def create_note(db: Db, access: EditorDep, body: NewNote) -> Note:
    """Write a note. The library also gets it, as a Markdown file."""
    note = notes.add(db, access.project.id, access.user, body.title, body.content)
    return _describe_note(note, 0)


@router.put("/{project_id}/notes/{note_id}", operation_id="updateNote")
def update_note(db: Db, access: EditorDep, note_id: uuid.UUID, body: NoteUpdate) -> Note:
    """Replace a note, unless it changed since it was read. What it said joins its history."""
    note = notes.change(
        db,
        access.project.id,
        note_id,
        title=body.title,
        content=body.content,
        revision=body.revision,
    )
    return _describe_note(note, len(note.history))


@router.get("/{project_id}/notes/{note_id}/history", operation_id="getNoteHistory")
def get_note_history(access: EditorDep, note_id: uuid.UUID) -> list[OldNote]:
    """What a note said before each change, the last one first."""
    return [OldNote.model_validate(old) for old in notes.history(access.project, note_id)]


@router.post(
    "/{project_id}/notes/{note_id}/history/{old_id}/restore", operation_id="restoreOldNote"
)
def restore_old_note(db: Db, access: EditorDep, note_id: uuid.UUID, old_id: uuid.UUID) -> Note:
    """Make a note say again what it said. What it says now joins its history."""
    note = notes.restore(db, access.project.id, note_id, old_id)
    return _describe_note(note, len(note.history))


@router.delete(
    "/{project_id}/notes/{note_id}/history", operation_id="clearNoteHistory", status_code=_DONE
)
def clear_note_history(db: Db, access: EditorDep, note_id: uuid.UUID) -> None:
    """Erase for good what a note said before. What it says now stays."""
    notes.forget_history(db, access.project.id, note_id)


@router.delete("/{project_id}/notes/{note_id}", operation_id="deleteNote", status_code=_DONE)
def delete_note(db: Db, access: EditorDep, note_id: uuid.UUID) -> None:
    """Move a note to the trash."""
    notes.delete(db, access.project.id, access.user, note_id)


@router.post("/{project_id}/links", operation_id="createProjectLink", status_code=_CREATED)
def create_project_link(db: Db, access: EditorDep, body: NewProjectLink) -> ProjectLink:
    """Keep an address with a project. The server never visits it."""
    link = notes.add_link(db, access.project.id, access.user, body.title, body.url)
    return ProjectLink.model_validate(link)


@router.put("/{project_id}/links/{link_id}", operation_id="updateProjectLink")
def update_project_link(
    db: Db, access: EditorDep, link_id: uuid.UUID, body: NewProjectLink
) -> ProjectLink:
    """Correct a link."""
    link = notes.change_link(db, access.project.id, link_id, body.title, body.url)
    return ProjectLink.model_validate(link)


@router.delete("/{project_id}/links/{link_id}", operation_id="deleteProjectLink", status_code=_DONE)
def delete_project_link(db: Db, access: EditorDep, link_id: uuid.UUID) -> None:
    """Move a link to the trash."""
    notes.delete_link(db, access.project.id, access.user, link_id)


@router.post("/{project_id}/hardware", operation_id="addHardware", status_code=_CREATED)
def add_hardware(db: Db, access: EditorDep, body: NewHardware, tasks: BackgroundTasks) -> Hardware:
    """Add something bought ready made, such as screws, by its name.

    What the project has already is needed more times.
    """
    named = hardware.Named(body.name, body.quantity, body.price, alone=access.alone)
    line = hardware.add_named(db, access.project.id, access.user, named)
    tasks.add_task(changes.catch_up_later)
    return Hardware.model_validate(line)


@router.post("/{project_id}/articles", operation_id="takeArticles", status_code=_CREATED)
def take_articles(
    db: Db,
    access: EditorDep,
    body: Annotated[list[NeededArticle], Body(min_length=1, max_length=200)],
) -> list[Hardware]:
    """Add articles of the list. What the project has already is needed more times."""
    wanted = [(one.article_id, one.quantity) for one in body]
    lines = hardware.add(db, access.project.id, access.user, wanted)
    return [Hardware.model_validate(line) for line in lines]


@router.put("/{project_id}/hardware/{hardware_id}", operation_id="updateHardware")
def update_hardware(
    db: Db, access: EditorDep, hardware_id: uuid.UUID, body: NewHardware, tasks: BackgroundTasks
) -> Hardware:
    """Take the article that has this name instead. To rename an article, change the article."""
    named = hardware.Named(body.name, body.quantity, body.price, alone=access.alone)
    line = hardware.change(db, access.project.id, access.user, hardware_id, named)
    tasks.add_task(changes.catch_up_later)
    return Hardware.model_validate(line)


@router.patch("/{project_id}/hardware/{hardware_id}", operation_id="countHardware")
def count_hardware(
    db: Db, access: EditorDep, hardware_id: uuid.UUID, body: HardwareCount
) -> Hardware:
    """Say how many the object takes."""
    line = hardware.count(db, access.project.id, hardware_id, body.quantity)
    return Hardware.model_validate(line)


@router.delete(
    "/{project_id}/hardware/{hardware_id}", operation_id="deleteHardware", status_code=_DONE
)
def delete_hardware(db: Db, access: EditorDep, hardware_id: uuid.UUID) -> None:
    """Move it to the trash. The article stays on the list."""
    hardware.delete(db, access.project.id, access.user, hardware_id)


@known.get("", operation_id="listKnownHardware")
def list_known_hardware(db: Db) -> list[KnownHardware]:
    """The names of the articles, and the price of one."""
    return [KnownHardware(name=one.name, price=one.each) for one in articles.by_name(db)]
