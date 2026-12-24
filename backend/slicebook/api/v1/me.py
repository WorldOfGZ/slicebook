"""One's own account."""

import uuid

from fastapi import APIRouter, Response, status

from slicebook.api.access import COOKIE, BrowserDep, Caller, CallerDep, ConfirmedDep, Db
from slicebook.api.v1.activity import describe
from slicebook.schemas.accounts import (
    Account,
    AccountChange,
    AccountExport,
    LeftFile,
    Membership,
    NewToken,
    PasswordChange,
    PasswordConfirmation,
    RecoveryCodes,
    SharedProject,
    SignedInBrowser,
    Token,
    TokenRequest,
    TwoStepActivation,
    TwoStepSecret,
)
from slicebook.services import (
    accounts,
    audit,
    passwords,
    projects,
    sessions,
    shares,
    tokens,
    two_step,
    waiting,
)

router = APIRouter(prefix="/me", tags=["me"])
_DONE = status.HTTP_204_NO_CONTENT


@router.get("", operation_id="getMe")
def get_me(caller: CallerDep) -> Account:
    """The account of the caller."""
    return Account.of(caller.user)


@router.patch("", operation_id="updateMe")
def update_me(db: Db, caller: BrowserDep, body: AccountChange) -> Account:
    """Change one's username."""
    accounts.rename(db, caller.user, body.username)
    return Account.of(caller.user)


@router.post("/password", operation_id="changePassword", status_code=_DONE)
def change_password(db: Db, caller: BrowserDep, body: PasswordChange) -> None:
    """Change one's password. Every other browser is signed out."""
    accounts.change_password(
        db, caller.user, body.current_password, body.new_password, caller.session
    )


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
def sign_out_elsewhere(db: Db, caller: BrowserDep) -> None:
    """Sign every other browser out."""
    sessions.close_others(db, caller.user, caller.session)
    db.commit()


@router.post("/two-step/secret", operation_id="prepareTwoStep")
def prepare_two_step(caller: BrowserDep) -> TwoStepSecret:
    """Make a secret for an authenticator application. Nothing changes until it is confirmed."""
    secret = two_step.new_secret()
    return TwoStepSecret(secret=secret, address=two_step.setup_address(caller.user, secret))


@router.post("/two-step", operation_id="turnTwoStepOn")
def turn_two_step_on(db: Db, caller: BrowserDep, body: TwoStepActivation) -> RecoveryCodes:
    """Turn two-step sign-in on, or replace the application in use."""
    codes = two_step.turn_on(db, caller.user, body.secret, body.code, body.password)
    return RecoveryCodes(recovery_codes=codes)


@router.post("/two-step/off", operation_id="turnTwoStepOff", status_code=_DONE)
def turn_two_step_off(db: Db, caller: BrowserDep, body: PasswordConfirmation) -> None:
    """Turn two-step sign-in off."""
    passwords.confirm(caller.user, body.password)
    two_step.turn_off(db, caller.user, caller.user)


@router.get("/export", operation_id="exportMe")
def export_me(db: Db, caller: BrowserDep) -> AccountExport:
    """Everything the instance knows about the caller."""
    return AccountExport(
        account=Account.of(caller.user),
        news_read=caller.user.news_read,
        sessions=_own_sessions(db, caller),
        tokens=[Token.model_validate(token) for token in tokens.list_own(db, caller.user)],
        projects=[
            Membership(title=project.title, role=member.role, since=member.created_at)
            for project, member in projects.memberships(db, caller.user)
        ],
        shares=[
            SharedProject(
                project=project.title,
                name=share.name,
                created_at=share.created_at,
                expires_at=share.expires_at,
            )
            for project, share in shares.created_by(db, caller.user)
        ],
        waiting=[LeftFile.model_validate(file) for file in waiting.own(db, caller.user)],
        activity=[describe(entry) for entry in audit.of_account(db, caller.user)],
    )


@router.post("/delete", operation_id="deleteMe", status_code=_DONE)
def delete_me(response: Response, db: Db, caller: BrowserDep, body: PasswordConfirmation) -> None:
    """Delete one's account, with its sessions and tokens."""
    passwords.confirm(caller.user, body.password)
    accounts.delete(db, caller.user, caller.user)
    response.delete_cookie(COOKIE)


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
