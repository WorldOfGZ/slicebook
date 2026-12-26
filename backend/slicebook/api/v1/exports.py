"""Everything the instance knows about an account, for whoever asks for it."""

from sqlalchemy.orm import Session

from slicebook.api.v1.activity import describe
from slicebook.models import AuditEntry, User
from slicebook.schemas.accounts import (
    Account,
    AccountExport,
    Activity,
    Contribution,
    LeftFile,
    Membership,
    SharedProject,
    SignedInBrowser,
    Token,
)
from slicebook.services import audit, contributions, projects, shares, tokens, waiting


def of(
    db: Session, user: User, sessions: list[SignedInBrowser], *, by_admin: bool = False
) -> AccountExport:
    """The export of an account, asked for by its owner or by an administrator."""
    return AccountExport(
        account=Account.of(user),
        news_read=user.news_read,
        sessions=sessions,
        tokens=[Token.model_validate(token) for token in tokens.list_own(db, user)],
        projects=[
            Membership(title=project.title, role=member.role, since=member.created_at)
            for project, member in projects.memberships(db, user)
        ],
        shares=[
            SharedProject(
                project=project.title,
                name=share.name,
                created_at=share.created_at,
                expires_at=share.expires_at,
            )
            for project, share in shares.created_by(db, user)
        ],
        waiting=[
            # Administrators know that files wait, never which ones (docs/adr/0034).
            LeftFile(name="" if by_admin else one.name, size=one.size, created_at=one.created_at)
            for one in waiting.own(db, user)
        ],
        contributions=[
            Contribution.model_validate(one, from_attributes=True)
            for one in contributions.of(db, user)
        ],
        activity=[_told(entry, user) for entry in audit.of_account(db, user)],
    )


def _told(entry: AuditEntry, user: User) -> Activity:
    """An entry, without who else it is about: their name and their address are theirs."""
    whole = describe(entry)
    mine = entry.actor_id == user.id
    return whole.model_copy(
        update={
            "actor": whole.actor if mine else None,
            "address": whole.address if mine else None,
            "target": whole.target if entry.target_id == user.id else None,
        }
    )
