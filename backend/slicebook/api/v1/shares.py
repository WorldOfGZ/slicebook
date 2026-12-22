"""Public links, for the owners of projects."""

import uuid

from fastapi import APIRouter, status

from slicebook.api.access import CallerDep, Db, OwnerDep
from slicebook.models import Project
from slicebook.models import Share as Entry
from slicebook.schemas.shares import NewShare, NewShareLink, Share
from slicebook.services import shares

router = APIRouter(tags=["shares"])
_OF_PROJECT = "/projects/{project_id}/shares"


def _describe(db: Db, share: Entry, project: Project) -> Share:
    found = next(
        (
            (file.name, version.number)
            for file in project.files
            for version in file.versions
            if version.id == share.version_id
        ),
        None,
    )
    return Share(
        id=share.id,
        project_id=project.id,
        project=project.title,
        file_name=found[0] if found else None,
        number=found[1] if found else None,
        name=share.name,
        created_at=share.created_at,
        expires_at=share.expires_at,
        has_password=share.password_hash is not None,
        downloads=share.downloads,
        max_downloads=share.max_downloads,
        extras=share.extras,
        works=shares.works(db, share, project) and (share.version_id is None or found is not None),
    )


@router.get("/shares", operation_id="listShares")
def list_shares(db: Db, caller: CallerDep) -> list[Share]:
    """Every link to the projects that the caller owns, to withdraw those that are not needed."""
    return [
        _describe(db, share, db.get_one(Project, share.project_id))
        for share in shares.list_owned(db, caller.user)
    ]


@router.get(_OF_PROJECT, operation_id="listProjectShares")
def list_project_shares(db: Db, access: OwnerDep) -> list[Share]:
    """The links to one project."""
    found = shares.list_owned(db, access.user, access.project.id)
    return [_describe(db, share, access.project) for share in found]


@router.post(_OF_PROJECT, operation_id="createShare", status_code=status.HTTP_201_CREATED)
def create_share(db: Db, access: OwnerDep, body: NewShare) -> NewShareLink:
    """Create a public link. Whoever has it sees the project, without an account."""
    share, path = shares.create(
        db,
        access.project,
        access.user,
        version=(body.version.file_id, body.version.number) if body.version else None,
        name=body.name,
        days=body.days,
        password=body.password,
        max_downloads=body.max_downloads,
        extras=body.extras,
    )
    return NewShareLink(share=_describe(db, share, access.project), path=path)


@router.delete(
    _OF_PROJECT + "/{share_id}",
    operation_id="revokeShare",
    status_code=status.HTTP_204_NO_CONTENT,
)
def revoke_share(db: Db, access: OwnerDep, share_id: uuid.UUID) -> None:
    """Withdraw a link. It stops working at once."""
    shares.revoke(db, access.project, access.user, share_id)
