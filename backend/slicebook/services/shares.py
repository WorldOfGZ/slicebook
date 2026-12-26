"""Public links. Whoever has one sees a project, or one version, without an account.

Nobody makes one until an administrator allows it (docs/adr/0047).

An unknown, expired, revoked or used up link gives one and the same answer. Files are always copies
without what they say about people, and nothing tells about prints, printers or accounts.
"""

import hmac
import time
import uuid
from collections.abc import Iterator, Sequence
from datetime import timedelta
from pathlib import Path
from threading import BoundedSemaphore

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from slicebook.core import crypto, limits
from slicebook.core.errors import AppError, ErrorCode
from slicebook.core.http import client_address
from slicebook.metadata.clean import EXTENSIONS
from slicebook.models import (
    AuditAction,
    FileVersion,
    Photo,
    Project,
    ProjectFile,
    ProjectMember,
    ProjectRole,
    Role,
    Share,
    User,
)
from slicebook.models.base import utc_now
from slicebook.services import audit, changes, instance, isolated, passwords, rights
from slicebook.storage import disk, library, locks, names, pictures

# A visitor types the password again after this.
_UNLOCKED = 12 * 60 * 60
_CLEANING = 300
# Requests that may wait for a copy, each one with a thread of the server: the others are needed by
# everyone else, whatever a visitor asks for.
_WAITING = 6
_places = BoundedSemaphore(_WAITING)
# Copies are made again when they are needed.
_COPY_LIFE = timedelta(days=7)

type Shown = tuple[ProjectFile, FileVersion]


# For the owner of a project


def list_owned(db: Session, user: User, project_id: uuid.UUID | None = None) -> list[Share]:
    """The links to one project, or to all those that the account owns, the last ones first."""
    query = select(Share).order_by(Share.id.desc())
    if project_id:
        query = query.where(Share.project_id == project_id)
    elif user.role != Role.ADMIN:
        query = query.join(ProjectMember, ProjectMember.project_id == Share.project_id).where(
            ProjectMember.user_id == user.id, ProjectMember.role == ProjectRole.OWNER
        )
    return list(db.scalars(query))


def created_by(db: Session, user: User) -> list[tuple[Project, Share]]:
    """The links that someone created, for the export of an account."""
    query = (
        select(Project, Share)
        .join(Share, Share.project_id == Project.id)
        .where(Share.created_by == user.id)
        .order_by(Share.id)
    )
    return [(project, share) for project, share in db.execute(query)]


def create(  # noqa: PLR0913 - the choices of the form
    db: Session,
    project: Project,
    user: User,
    *,
    version: tuple[uuid.UUID, int] | None,
    name: str,
    days: int | None,
    password: str | None,
    max_downloads: int | None,
    extras: bool,
) -> tuple[Share, str]:
    """Create a link. Returns it with its address, which cannot be read again."""
    if not instance.read(db).public_sharing:
        raise AppError(
            ErrorCode.SHARING_OFF, "An administrator has to allow public links first", 409
        )
    version_id = None
    if version:
        file = changes.child(project.files, version[0])
        version_id = next((one.id for one in file.versions if one.number == version[1]), None)
        if version_id is None:
            raise AppError(ErrorCode.NOT_FOUND, "Unknown version", 404)
    secret = crypto.new_secret()
    share = Share(
        project_id=project.id,
        version_id=version_id,
        name=name,
        fingerprint=_fingerprint(secret),
        password_hash=passwords.hash_password(password) if password else None,
        expires_at=utc_now() + timedelta(days=days) if days else None,
        max_downloads=max_downloads,
        extras=extras,
        created_by=user.id,
    )
    db.add(share)
    audit.record(db, AuditAction.SHARE_CREATED, user, detail=project.title)
    db.commit()
    return share, f"/s/{secret}"


def revoke(db: Session, project: Project, user: User, share_id: uuid.UUID) -> None:
    """Withdraw a link. It stops working at once."""
    share = db.get(Share, share_id)
    if share is None or share.project_id != project.id:
        raise AppError(ErrorCode.NOT_FOUND, "Unknown link", 404)
    audit.record(db, AuditAction.SHARE_REVOKED, user, detail=project.title)
    db.delete(share)
    db.commit()


def forget_account(db: Session, user: User) -> None:
    """Withdraw what someone shared, when their account is deleted."""
    db.execute(delete(Share).where(Share.created_by == user.id))


def works(db: Session, share: Share, project: Project) -> bool:
    """Whether a link still works."""
    return (
        (share.expires_at is None or share.expires_at > utc_now())
        and (share.max_downloads is None or share.downloads < share.max_downloads)
        # Those made before anyone was asked still work.
        and instance.read(db).public_sharing is not False
        and _still_theirs(db, share, project)
    )


def _still_theirs(db: Session, share: Share, project: Project) -> bool:
    """Whether who made a link may still share the project.

    Someone who is sent away would otherwise keep a way in. The link comes back with their rights.
    """
    maker = db.get(User, share.created_by) if share.created_by else None
    if maker is None or not maker.active:
        return False
    return rights.allows(rights.role_in(project, maker), ProjectRole.OWNER)


def cleaned(name: str) -> bool:
    """Whether personal data can be removed from a file of this format."""
    return names.split(name)[1].lower() in EXTENSIONS


# For whoever has the link


def find(db: Session, secret: str) -> tuple[Share, Project, list[Shown]]:
    """What a link shows, or the same refusal in every other case."""
    share = db.scalar(select(Share).where(Share.fingerprint == _fingerprint(secret)))
    project = db.get(Project, share.project_id) if share else None
    if share is None or project is None or not works(db, share, project):
        raise _nowhere()
    if share.version_id is None:
        return share, project, [(file, file.shown) for file in project.files]
    shown = [
        (file, version)
        for file in project.files
        for version in file.versions
        if version.id == share.version_id
    ]
    if not shown:
        raise _nowhere()
    return share, project, shown


def check_key(share: Share, key: str | None) -> None:
    """Refuse a visitor who did not type the password."""
    if share.password_hash is None:
        return
    until, _, proof = (key or "").partition(".")
    # The proof first: the date is then one that we wrote.
    right = hmac.compare_digest(proof.encode(), _proof(share, until).encode())
    if not right or int(until) < time.time():
        raise AppError(ErrorCode.PASSWORD_REQUIRED, "This link has a password", 401)


def unlock(share: Share, password: str) -> str:
    """Exchange the password for a key that goes with every request, since nothing is stored."""
    attempts = f"share:{share.id}:{limits.address_key(client_address.get())}"
    limits.accounts.take(attempts)
    if not passwords.matches(password, share.password_hash):
        raise AppError(ErrorCode.WRONG_PASSWORD, "Wrong password", 403)
    limits.accounts.reset(attempts)
    until = str(int(time.time()) + _UNLOCKED)
    return f"{until}.{_proof(share, until)}"


def _proof(share: Share, until: str) -> str:
    return crypto.fingerprint("unlock", f"{share.id}:{until}:{share.password_hash}")


def label(share: Share, item_id: uuid.UUID) -> str:
    """The public name of a file or a photo. Its own identifier tells when it was created."""
    return crypto.fingerprint("shared", f"{share.id}:{item_id}")[:24]


def pick(share: Share, shown: Sequence[Shown], wanted: str) -> Shown:
    """The file with this public name."""
    for file, version in shown:
        if label(share, file.id) == wanted:
            return file, version
    raise _nowhere()


def photos_of(share: Share, project: Project) -> list[Photo]:
    """The photos that a link shows: never those of a print."""
    if share.version_id or not share.extras:
        return []
    return [photo for photo in project.photos if photo.print_id is None]


def count_download(db: Session, share: Share) -> None:
    """Count one, unless none was left."""
    counted = db.execute(
        update(Share)
        .where(
            Share.id == share.id,
            Share.max_downloads.is_(None) | (Share.downloads < Share.max_downloads),
        )
        .values(downloads=Share.downloads + 1)
        .returning(Share.id)
    ).first()
    if counted is None:
        raise _nowhere()
    db.commit()


def copy_of(project: Project, file: ProjectFile, version: FileVersion) -> Path:
    """The copy to give away: without personal data when the format allows it."""
    original = library.existing(project.folder, file.name, version.filename)
    if not cleaned(file.name):
        return original
    copy = pictures.public(version.id)
    if copy.is_file():
        return copy
    if not _places.acquire(blocking=False):
        raise AppError(
            ErrorCode.TOO_MANY_ATTEMPTS, "Too many copies are being made", 429, retry_after=30
        )
    try:
        _clean(version, original, names.split(file.name)[1].lower(), copy)
    finally:
        _places.release()
    return copy


def _clean(version: FileVersion, original: Path, extension: str, copy: Path) -> None:
    """Make a copy, once: those who come meanwhile wait for it."""
    with locks.held(version.id):
        if not copy.is_file():
            draft = pictures.prepare(version.id) / "public.part"
            try:
                isolated.run(
                    ".clean",
                    str(original),
                    extension,
                    str(draft),
                    seconds=_CLEANING,
                    kind=extension,
                )
            except isolated.Failed as exc:
                draft.unlink(missing_ok=True)
                # Never the original instead: it may say who made it.
                raise AppError(ErrorCode.FILE_MISSING, "This file cannot be given", 404) from exc
            with disk.reported():
                draft.replace(copy)


def purge() -> None:
    """Delete the copies that nobody asked for lately."""
    oldest = time.time() - _COPY_LIFE.total_seconds()
    for copy in pictures.all_public():
        if copy.stat().st_mtime < oldest:
            copy.unlink(missing_ok=True)


def everything(project: Project, shown: Sequence[Shown]) -> Iterator[tuple[str, Path]]:
    """Every file of a link, for one archive."""
    for file, version in shown:
        yield file.name, copy_of(project, file, version)


def _nowhere() -> AppError:
    return AppError(ErrorCode.NOT_FOUND, "This link leads nowhere", 404)


def _fingerprint(secret: str) -> str:
    return crypto.fingerprint("share", secret)
