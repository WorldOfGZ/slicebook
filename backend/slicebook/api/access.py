"""Who is calling, and what they may do.

Every route of the API sits behind ``signed_in`` unless it is in the public router
(slicebook/api/v1/__init__.py). A test checks that no other route answers a stranger.
"""

import uuid
from dataclasses import dataclass
from hmac import compare_digest
from typing import Annotated

from fastapi import Depends, Request, Response, Security
from fastapi.security import APIKeyCookie, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from slicebook.core import crypto, limits
from slicebook.core.database import get_session
from slicebook.core.errors import AppError, ErrorCode
from slicebook.core.http import client_address
from slicebook.models import ApiToken, Project, ProjectRole, Role, Scope, User, WebSession
from slicebook.services import projects, rights, sessions, tokens

COOKIE = "slicebook_session"
CSRF_HEADER = "X-CSRF-Token"
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

Db = Annotated[Session, Depends(get_session)]
Bearer = Annotated[
    HTTPAuthorizationCredentials | None,
    Security(HTTPBearer(auto_error=False, description="Personal token, sb_...")),
]
Cookie = Annotated[
    str | None,
    Security(APIKeyCookie(name=COOKIE, auto_error=False, description="Session of the interface")),
]


@dataclass(frozen=True)
class Caller:
    """The account behind a request, and how it got in."""

    user: User
    session: WebSession | None = None
    token: ApiToken | None = None


async def limit_requests(bearer: Bearer) -> None:
    """Keep one client from taking the whole server."""
    if bearer:
        limits.requests.take(crypto.fingerprint("limit", bearer.credentials))
    else:
        limits.requests.take(limits.address_key(client_address.get()))


async def limit_guesses() -> None:
    """For the routes that check a secret from a stranger."""
    limits.anonymous.take(limits.address_key(client_address.get()))


def signed_in(request: Request, db: Db, bearer: Bearer, cookie: Cookie) -> Caller:
    """The caller, or a refusal. A token wins over a cookie, even when it is wrong."""
    changes = request.method not in _SAFE_METHODS
    if bearer:
        token = tokens.find(db, bearer.credentials)
        if token is None:
            # Counted for the address: a new one for each request would never reach its own limit.
            limits.requests.take(limits.address_key(client_address.get()))
            raise AppError(ErrorCode.SIGNED_OUT, "Unknown, expired or revoked token", 401)
        if token.scope == Scope.SEND:
            raise AppError(ErrorCode.FORBIDDEN, "This token only sends files from a slicer", 403)
        if changes and token.scope == Scope.READ:
            raise AppError(ErrorCode.FORBIDDEN, "This token can only read", 403)
        if token.project_id and not _in_project(request, token.project_id):
            raise AppError(ErrorCode.FORBIDDEN, "This token is limited to one project", 403)
        return Caller(token.user, token=token)
    session = sessions.find(db, cookie) if cookie else None
    if cookie is None or session is None:
        raise AppError(ErrorCode.SIGNED_OUT, "Sign in first", 401)
    if changes:
        # Another site can make a browser send the cookie, but cannot read the token.
        sent = request.headers.get(CSRF_HEADER, "")
        if not compare_digest(sent.encode(), sessions.csrf_token(session).encode()):
            raise AppError(ErrorCode.CSRF_FAILED, f"Missing or wrong {CSRF_HEADER} header", 403)
    return Caller(session.user, session=session)


def _in_project(request: Request, project_id: uuid.UUID) -> bool:
    """Whether the address of the request is inside a project."""
    try:
        return uuid.UUID(request.path_params.get("project_id", "")) == project_id
    except ValueError:
        return False


CallerDep = Annotated[Caller, Depends(signed_in)]


def in_a_browser(caller: CallerDep) -> Caller:
    """For passwords, tokens and two-step sign-in: a stolen token must not open more doors."""
    if caller.session is None:
        raise AppError(ErrorCode.FORBIDDEN, "Only possible in the interface, not with a token", 403)
    return caller


def runs_instance(caller: Caller) -> bool:
    """Whether this is an administrator, and not one of their tokens that may do less."""
    token = caller.token
    allowed = token is None or (token.scope == Scope.ADMIN and token.project_id is None)
    return caller.user.role == Role.ADMIN and allowed


def an_admin(caller: CallerDep) -> Caller:
    """For the routes that run the instance."""
    if not runs_instance(caller):
        raise AppError(ErrorCode.FORBIDDEN, "Administrators only", 403)
    return caller


BrowserDep = Annotated[Caller, Depends(in_a_browser)]
AdminDep = Annotated[Caller, Depends(an_admin)]


def an_admin_in_a_browser(caller: AdminDep) -> Caller:
    """For what gives access to people. A link for a new password would outlive a stolen token."""
    return in_a_browser(caller)


AdminBrowserDep = Annotated[Caller, Depends(an_admin_in_a_browser)]


def just_confirmed(caller: BrowserDep) -> Caller:
    """For what lasts longer than a session, or opens one: a browser left open is not enough."""
    if caller.session is None or not sessions.confirmed(caller.session):
        raise AppError(ErrorCode.CONFIRM_PASSWORD, "Send the password to /me/confirm first", 403)
    return caller


def an_admin_just_confirmed(caller: AdminBrowserDep) -> Caller:
    """The same, for the accounts of others."""
    return just_confirmed(caller)


ConfirmedDep = Annotated[Caller, Depends(just_confirmed)]
AdminConfirmedDep = Annotated[Caller, Depends(an_admin_just_confirmed)]


@dataclass(frozen=True)
class ProjectAccess:
    """The project of a request, and what the caller may do in it."""

    project: Project
    role: ProjectRole
    user: User
    # Its token reaches no other project: what a route looks for elsewhere must stay here.
    alone: bool = False


class _Needs:
    """Let people in a project if they have a role, or more."""

    def __init__(self, role: ProjectRole) -> None:
        self._role = role

    def __call__(self, db: Db, caller: CallerDep, project_id: uuid.UUID) -> ProjectAccess:
        project, role = projects.find(db, caller.user, project_id)
        rights.require(db, project, caller.user, self._role)
        alone = caller.token is not None and caller.token.project_id is not None
        return ProjectAccess(project, role, caller.user, alone)


ViewerDep = Annotated[ProjectAccess, Depends(_Needs(ProjectRole.VIEWER))]
EditorDep = Annotated[ProjectAccess, Depends(_Needs(ProjectRole.EDITOR))]
OwnerDep = Annotated[ProjectAccess, Depends(_Needs(ProjectRole.OWNER))]


def forget_browser(response: Response) -> None:
    """Leave nothing of an account in a browser that someone else may use next."""
    response.delete_cookie(COOKIE)
    # Pictures are kept for a while by the browser.
    response.headers["Clear-Site-Data"] = '"cache"'


def set_cookie(request: Request, response: Response, secret: str, *, kept: bool) -> None:
    """Give the browser its session, out of reach of scripts and of other sites.

    Without a duration, the browser forgets it when it closes.
    """
    response.set_cookie(
        COOKIE,
        secret,
        max_age=int(sessions.KEPT[0].total_seconds()) if kept else None,
        httponly=True,
        samesite="lax",
        # Over plain HTTP the browser would drop a Secure cookie, and signing in would fail.
        secure=request.url.scheme == "https",
    )
