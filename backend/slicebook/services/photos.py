"""Photos. Only the picture is kept: no position, no date, no camera (docs/adr/0011)."""

import tempfile
import uuid
from pathlib import Path

from PIL import Image
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.metadata.pixels import QUALITY
from slicebook.models import CENTRED, Photo, Project, TrashKind, Upload, User
from slicebook.services import changes, isolated, trash, uploads
from slicebook.storage import disk, library, locks, names, previews, staging

_PREVIEW = (800, 800)
_SECONDS = 60
# Decoding takes memory: one photo at a time, whoever sends them.
_ONE_BY_ONE = uuid.UUID(int=1)


def add(  # noqa: PLR0913 - a photo and what it shows
    db: Session,
    project_id: uuid.UUID,
    user: User,
    upload_id: uuid.UUID,
    *,
    caption: str,
    print_id: uuid.UUID | None = None,
) -> Photo:
    """Turn a complete upload into a photo of the project."""
    with locks.held(upload_id):
        # Asked again after a lost answer: see files.add_version.
        done = db.get(Photo, upload_id)
        if done is not None and done.project_id == project_id:
            return done
        _upload, source = uploads.complete(db, project_id, user, upload_id)
        photo = _keep(db, project_id, user, source, upload_id, caption, print_id)
        staging.delete(upload_id)
    return photo


def adopt(  # noqa: PLR0913 - a photo and what it shows
    db: Session,
    project_id: uuid.UUID,
    user: User,
    source: Path,
    caption: str,
    *,
    framing: int = CENTRED,
    once: bool = False,
) -> Photo:
    """Make a photo from a file that is on the server already.

    With ``once``, a project that has this very photo keeps the one it has.
    """
    return _keep(
        db, project_id, user, source, uuid.uuid7(), caption, None, framing=framing, once=once
    )


def _keep(  # noqa: PLR0913, PLR0917 - a photo and what it shows
    db: Session,
    project_id: uuid.UUID,
    user: User,
    source: Path,
    photo_id: uuid.UUID,
    caption: str,
    print_id: uuid.UUID | None,
    *,
    framing: int = CENTRED,
    once: bool = False,
) -> Photo:
    encoded, (width, height) = _again("photo", source)
    with changes.to(db, project_id) as project:
        for known in project.photos if once else ():
            # The same pixels are always written the same way.
            if (known.width, known.height) == (width, height) and encoded == library.read(
                project.folder, library.PHOTOS, known.filename
            ):
                return known
        if print_id is not None:
            changes.child(project.prints, print_id)
        photo = Photo(
            id=photo_id,
            caption=caption,
            # Not the name it was sent with: phones write the date and the time in it.
            filename=names.free(
                "photo.jpg",
                lambda name: library.exists(project.folder, library.PHOTOS, name),
            ),
            width=width,
            height=height,
            size=len(encoded),
            framing=framing,
            print_id=print_id,
            created_by=user.id,
        )
        library.write(encoded, project.folder, library.PHOTOS, photo.filename)
        project.photos.append(photo)
        upload = db.get(Upload, photo_id)
        if upload is not None:
            db.delete(upload)
    return photo


def _again(kind: str, source: Path) -> tuple[bytes, tuple[int, int]]:
    """A picture written again from its pixels alone (metadata/pixels.py), and its size."""
    with locks.held(_ONE_BY_ONE), tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "copy"
        try:
            printed = isolated.run(
                ".pixels", kind, str(source), str(copy), seconds=_SECONDS, kind=kind
            )
        except isolated.Failed as exc:
            raise AppError(
                ErrorCode.UNREADABLE_PHOTO, "Not a JPEG, PNG or WebP photo", 422
            ) from exc
        width, height = map(int, printed.split())
        return copy.read_bytes(), (width, height)


def save_drawing(sent: bytes, path: Path) -> tuple[int, int]:
    """Write the drawing of a browser again, transparent parts included. Returns its size."""
    draft = path.with_suffix(".part")
    with disk.reported():
        draft.write_bytes(sent)
        content, size = _again("drawing", draft)
        draft.write_bytes(content)
        draft.replace(path)
    return size


def content(project: Project, photo_id: uuid.UUID) -> Path:
    """Where a photo is on the disk."""
    photo = changes.child(project.photos, photo_id)
    return library.existing(project.folder, library.PHOTOS, photo.filename)


def preview(project: Project, photo_id: uuid.UUID) -> Path:
    """A small copy for lists, made the first time someone needs it."""
    path = previews.path(photo_id)
    if path.exists():
        # Still checks that the photo is in this project.
        changes.child(project.photos, photo_id)
        return path
    original = content(project, photo_id)
    with locks.held(_ONE_BY_ONE), disk.reported(), Image.open(original) as picture:
        picture.draft("RGB", _PREVIEW)
        picture.thumbnail(_PREVIEW)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        draft = path.with_suffix(".part")
        # One that we wrote ourselves: nothing else is in it.
        picture.save(draft, "JPEG", quality=QUALITY, optimize=True, progressive=True)
        draft.replace(path)
    return path


def weigh(db: Session) -> None:
    """Write down the size of the photos that came before it was kept."""
    rows = db.execute(
        select(Photo.id, Project.folder, Photo.filename)
        .join(Project, Photo.project_id == Project.id)
        .where(Photo.size.is_(None))
    ).all()
    # The library may be slow: nothing waits for the database meanwhile.
    db.rollback()
    if not rows:
        return
    library.check_present()
    sizes = {
        photo_id: library.size(folder, library.PHOTOS, name) for photo_id, folder, name in rows
    }
    for photo_id, size in sizes.items():
        # Not a change that someone made: its date stays.
        db.execute(
            update(Photo).where(Photo.id == photo_id).values(size=size, updated_at=Photo.updated_at)
        )
    db.commit()


def change(
    db: Session,
    project_id: uuid.UUID,
    photo_id: uuid.UUID,
    *,
    caption: str | None = None,
    framing: int | None = None,
) -> Photo:
    """Change the caption of a photo, or what small pictures show of it."""
    with changes.to(db, project_id) as project:
        photo = changes.child(project.photos, photo_id)
        photo.caption = photo.caption if caption is None else caption
        photo.framing = photo.framing if framing is None else framing
    return photo


def delete(db: Session, project_id: uuid.UUID, actor: User, photo_id: uuid.UUID) -> None:
    """Move a photo to the trash."""
    with changes.to(db, project_id) as project:
        photo = changes.child(project.photos, photo_id)
        title = photo.caption or photo.filename
        content = trash.content_of(photos=[photo])
        trash.put(db, project, actor, kind=TrashKind.PHOTO, title=title, content=content)
