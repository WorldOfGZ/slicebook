"""One's own account."""

import uuid

from fastapi import APIRouter, Request, Response, status

from slicebook.api.access import (
    BrowserDep,
    Caller,
    CallerDep,
    ConfirmedDep,
    Db,
    forget_browser,
    set_cookie,
)
from slicebook.api.v1 import exports
from slicebook.schemas.accounts import (
    Account,
    AccountChange,
    AccountExport,
    NewToken,
    PasswordChange,
    PasswordConfirmation,
    RecoveryCodes,
    SignedInBrowser,
    Token,
    TokenRequest,
    TwoStepActivation,
    TwoStepSecret,
)
from slicebook.services import accounts, sessions, tokens, two_step

router = APIRouter(prefix="/me", tags=["me"])
_DONE = status.HTTP_204_NO_CONTENT


@router.get("", operation_id="getMe")
def get_me(caller: CallerDep) -> Account:
    """The account of the caller."""
    return Account.of(caller.user)


@router.patch("", operation_id="updateMe")
def update_me(db: Db, caller: ConfirmedDep, body: AccountChange) -> Account:
    """Change one's username. Signing in takes the new one."""
    accounts.rename(db, caller.user, body.username)
    return Account.of(caller.user)


@router.post("/password", operation_id="changePassword", status_code=_DONE)
def change_password(
    request: Request, response: Response, db: Db, caller: BrowserDep, body: PasswordChange
) -> None:
    """Change one's password. Every other browser is signed out."""
    if here := caller.session:
        secret = accounts.change_password(
            db, caller.user, body.current_password, body.new_password, here
        )
        set_cookie(request, response, secret, kept=here.kept)


@router.post("/confirm", operation_id="confirmPassword", status_code=_DONE)
def confirm_password(db: Db, caller: BrowserDep, body: PasswordConfirmation) -> None:
    """Type the password again, after a confirm_password error. It counts for 15 minutes."""
    if caller.session:
        sessions.confirm(db, caller.session, body.password)


def _own_sessions(db: Db, caller: Caller) -> list[SignedInBrowser]:
    here = caller.session.id if caller.session else None
    return [
        SignedInBrowser(
            id=session.id,
            here=session.id == here,
            opened_at=session.created_at,
            last_used_at=session.last_used_at,
            kept=session.kept,
        )
        for session in sessions.list_own(db, caller.user)
    ]


@router.get("/sessions", operation_id="listSessions")
def list_sessions(db: Db, caller: BrowserDep) -> list[SignedInBrowser]:
    """The browsers where one is signed in. Neither their name nor their address is known."""
    return _own_sessions(db, caller)


@router.delete("/sessions/{session_id}", operation_id="closeSession", status_code=_DONE)
def close_session(db: Db, caller: BrowserDep, session_id: uuid.UUID) -> None:
    """Sign one of them out."""
    sessions.close_one(db, caller.user, session_id)


@router.delete("/other-sessions", operation_id="signOutElsewhere", status_code=_DONE)
def sign_out_elsewhere(request: Request, response: Response, db: Db, caller: BrowserDep) -> None:
    """Sign every other browser out."""
    if here := caller.session:
        secret = sessions.sign_out_elsewhere(db, caller.user, here)
        set_cookie(request, response, secret, kept=here.kept)


@router.post("/two-step/secret", operation_id="prepareTwoStep")
def prepare_two_step(caller: BrowserDep) -> TwoStepSecret:
    """Make a secret for an authenticator application. Nothing changes until it is confirmed."""
    secret = two_step.new_secret()
    return TwoStepSecret(secret=secret, address=two_step.setup_address(caller.user, secret))


@router.post("/two-step", operation_id="turnTwoStepOn")
def turn_two_step_on(
    request: Request, response: Response, db: Db, caller: BrowserDep, body: TwoStepActivation
) -> RecoveryCodes:
    """Turn two-step sign-in on, or replace the application. Every other browser is signed out."""
    codes: list[str] = []
    if here := caller.session:
        codes, secret = accounts.turn_two_step_on(
            db, caller.user, body.secret, body.code, body.password, here
        )
        set_cookie(request, response, secret, kept=here.kept)
    return RecoveryCodes(recovery_codes=codes)


@router.post("/two-step/off", operation_id="turnTwoStepOff", status_code=_DONE)
def turn_two_step_off(db: Db, caller: BrowserDep, body: PasswordConfirmation) -> None:
    """Turn two-step sign-in off."""
    accounts.turn_two_step_off(db, caller.user, body.password)


@router.get("/export", operation_id="exportMe")
def export_me(db: Db, caller: BrowserDep) -> AccountExport:
    """Everything the instance knows about the caller."""
    return exports.of(db, caller.user, _own_sessions(db, caller))


@router.post("/delete", operation_id="deleteMe", status_code=_DONE)
def delete_me(response: Response, db: Db, caller: BrowserDep, body: PasswordConfirmation) -> None:
    """Delete one's account, with its sessions and tokens."""
    accounts.leave(db, caller.user, body.password)
    forget_browser(response)


@router.get("/tokens", operation_id="listTokens")
def list_tokens(db: Db, caller: BrowserDep) -> list[Token]:
    """One's personal tokens."""
    return [Token.model_validate(token) for token in tokens.list_own(db, caller.user)]


@router.post("/tokens", operation_id="createToken", status_code=status.HTTP_201_CREATED)
def create_token(db: Db, caller: ConfirmedDep, body: TokenRequest) -> NewToken:
    """Create a personal token. It can never do more than its owner."""
    token, secret = tokens.create(
        db,
        caller.user,
        name=body.name,
        scope=body.scope,
        days=body.days,
        project_id=body.project_id,
    )
    return NewToken(token=Token.model_validate(token), secret=secret)


@router.delete("/tokens/{token_id}", operation_id="revokeToken", status_code=_DONE)
def revoke_token(db: Db, caller: BrowserDep, token_id: uuid.UUID) -> None:
    """Revoke a token. It stops working at once."""
    tokens.revoke(db, caller.user, token_id)
