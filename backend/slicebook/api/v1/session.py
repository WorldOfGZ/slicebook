"""Opening the application: first account, sign-in, one-time links."""

from typing import Literal

from fastapi import APIRouter, Depends, Request, Response, status

from slicebook import __version__
from slicebook.api.access import COOKIE, CallerDep, Cookie, Db, limit_guesses, set_cookie
from slicebook.models import Role, User, WebSession
from slicebook.schemas.accounts import (
    Account,
    Join,
    LinkInfo,
    LinkSecret,
    PasswordReset,
    SessionState,
    SetupRequest,
    SignIn,
    VersionState,
)
from slicebook.services import (
    accounts,
    articles,
    instance,
    integrations,
    links,
    planned,
    prints,
    sessions,
    setup,
    updates,
)
from slicebook.services.instance import InstanceSettings

# Open to strangers. The second one checks secrets, so its use is limited.
public = APIRouter(tags=["session"])
guarded = APIRouter(tags=["session"], dependencies=[Depends(limit_guesses)])
private = APIRouter(tags=["session"])
_SHARING: dict[bool | None, Literal["on", "off", "unset"]] = {
    True: "on",
    False: "off",
    None: "unset",
}


def _signed_in(
    request: Request, response: Response, db: Db, session: WebSession, secret: str | None
) -> SessionState:
    user = session.user
    if secret:
        set_cookie(request, response, secret, kept=session.kept)
    settings = instance.read(db)
    journal, wanted = "off", False
    if settings.print_journal:
        journal = "used" if prints.any_visible(db, user) else "unused"
        wanted = planned.any_visible(db, user)
    return SessionState(
        state="signed_in",
        account=Account.of(user),
        csrf_token=sessions.csrf_token(session),
        kept=session.kept,
        alone=accounts.only_one(db),
        journal=journal,
        planned=wanted,
        articles=articles.any_known(db),
        features=integrations.features(db),
        public_address=settings.public_address,
        sharing=_SHARING[settings.public_sharing],
        contact=settings.contact,
        version=_version(settings, user) if user.role == Role.ADMIN else None,
    )


def _version(settings: InstanceSettings, user: User) -> VersionState:
    found = updates.available()
    return VersionState(
        installed=__version__,
        available=found.version if found else None,
        asked=settings.check_updates is not None,
        read=user.news_read,
    )


@public.get("/session", operation_id="getSession")
def get_session_state(request: Request, response: Response, db: Db, cookie: Cookie) -> SessionState:
    """Tell the interface what to show. Never an error: being signed out is not a failure."""
    session = sessions.find(db, cookie) if cookie else None
    if cookie and session:
        # A browser in regular use stays signed in, with a cookie that changes. The one it has is
        # not sent again: a late answer would put it back after the new one.
        return _signed_in(request, response, db, session, sessions.renew(db, session, cookie))
    if cookie:
        response.delete_cookie(COOKIE)
    return SessionState(state="signed_out" if accounts.any_account(db) else "setup")


@guarded.post("/setup", operation_id="setUp", status_code=status.HTTP_201_CREATED)
def set_up(request: Request, response: Response, db: Db, body: SetupRequest) -> SessionState:
    """Create the first account, with the code from the container logs."""
    session, secret = setup.complete(db, body.code, body.username, body.password)
    return _signed_in(request, response, db, session, secret)


@guarded.post("/session", operation_id="signIn")
def sign_in(request: Request, response: Response, db: Db, body: SignIn) -> SessionState:
    """Sign in. Answers code_required when the account also needs a two-step code."""
    session, secret = sessions.sign_in(db, body.username, body.password, body.code, kept=body.stay)
    return _signed_in(request, response, db, session, secret)


@private.delete("/session", operation_id="signOut", status_code=status.HTTP_204_NO_CONTENT)
def sign_out(response: Response, db: Db, caller: CallerDep) -> None:
    """Sign this browser out."""
    if caller.session:
        sessions.close(db, caller.session)
    response.delete_cookie(COOKIE)
    # Pictures are kept for a while by the browser, which someone else may use next.
    response.headers["Clear-Site-Data"] = '"cache"'


@guarded.post("/links/read", operation_id="readLink")
def read_link(db: Db, body: LinkSecret) -> LinkInfo:
    """Tell what a one-time link does, without using it."""
    link, settings = links.find(db, body.secret), instance.read(db)
    return LinkInfo(
        purpose=link.purpose,
        username=link.user.username if link.user else None,
        contact=settings.contact,
        audit_days=settings.audit_days,
    )


@guarded.post("/links/join", operation_id="join", status_code=status.HTTP_201_CREATED)
def join(request: Request, response: Response, db: Db, body: Join) -> SessionState:
    """Create an account with an invitation, and sign in."""
    session, secret = links.join(db, body.secret, body.username, body.password)
    return _signed_in(request, response, db, session, secret)


@guarded.post(
    "/links/password", operation_id="resetPassword", status_code=status.HTTP_204_NO_CONTENT
)
def reset_password(db: Db, body: PasswordReset) -> None:
    """Choose a new password with a link. Signing in comes next, two-step code included."""
    links.set_password(db, body.secret, body.password)
