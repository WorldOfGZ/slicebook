"""Accounts and one-time links, for administrators."""

import uuid

from fastapi import APIRouter, status

from slicebook.api.access import AdminConfirmedDep, AdminDep, Db
from slicebook.api.v1 import exports
from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import AccountLink
from slicebook.schemas.accounts import (
    Account,
    AccountExport,
    AccountUpdate,
    Link,
    LinkRequest,
    NewLink,
)
from slicebook.services import accounts, links, two_step

router = APIRouter(tags=["users"])
_DONE = status.HTTP_204_NO_CONTENT


def _describe(link: AccountLink) -> Link:
    return Link(
        id=link.id,
        purpose=link.purpose,
        role=link.role,
        username=link.user.username if link.user else None,
        expires_at=link.expires_at,
    )


@router.get("/users", operation_id="listUsers")
def list_users(db: Db, _caller: AdminDep) -> list[Account]:
    """Every account."""
    return [Account.of(user) for user in accounts.list_all(db)]


@router.patch("/users/{user_id}", operation_id="updateUser")
def update_user(
    db: Db, caller: AdminConfirmedDep, user_id: uuid.UUID, body: AccountUpdate
) -> Account:
    """Change a role, or disable an account: it keeps its data but cannot get in."""
    user = accounts.get(db, user_id)
    accounts.change(db, user, caller.user, body.role, body.active)
    return Account.of(user)


@router.delete("/users/{user_id}", operation_id="deleteUser", status_code=_DONE)
def delete_user(db: Db, caller: AdminConfirmedDep, user_id: uuid.UUID) -> None:
    """Delete an account."""
    accounts.delete(db, accounts.get(db, user_id), caller.user)


@router.post("/users/{user_id}/export", operation_id="exportUser")
def export_user(db: Db, caller: AdminConfirmedDep, user_id: uuid.UUID) -> AccountExport:
    """Everything the instance knows about someone who cannot sign in any more, to hand it over.

    Only for a disabled account: the others do it themselves.
    """
    user = accounts.get(db, user_id)
    accounts.hand_over(db, user, caller.user)
    return exports.of(db, user, [], by_admin=True)


@router.delete("/users/{user_id}/two-step", operation_id="turnUserTwoStepOff", status_code=_DONE)
def turn_user_two_step_off(db: Db, caller: AdminConfirmedDep, user_id: uuid.UUID) -> None:
    """Turn two-step sign-in off for someone who lost their phone and their recovery codes."""
    two_step.turn_off(db, accounts.get(db, user_id), caller.user)


@router.get("/links", operation_id="listLinks")
def list_links(db: Db, _caller: AdminDep) -> list[Link]:
    """One-time links that were not used yet."""
    return [_describe(link) for link in links.list_pending(db)]


@router.post("/links", operation_id="createLink", status_code=status.HTTP_201_CREATED)
def create_link(db: Db, caller: AdminConfirmedDep, body: LinkRequest) -> NewLink:
    """Create an invitation (with a role) or a link for a new password (with an account)."""
    if body.role and not body.user_id:
        link, path = links.invite(db, caller.user, body.role)
    elif body.user_id and not body.role:
        link, path = links.reset(db, caller.user, accounts.get(db, body.user_id))
    else:
        raise AppError(ErrorCode.INVALID_REQUEST, "Give either a role or an account", 422)
    return NewLink(link=_describe(link), path=path)


@router.delete("/links/{link_id}", operation_id="revokeLink", status_code=_DONE)
def revoke_link(db: Db, caller: AdminDep, link_id: uuid.UUID) -> None:
    """Withdraw a link."""
    links.revoke(db, caller.user, link_id)
