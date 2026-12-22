"""Photos. Only the picture is kept: no position, no date, no camera (docs/adr/0011)."""

import io
import uuid
from contextlib import suppress
from pathlib import Path

from PIL import Image, ImageCms, ImageOps
from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import Photo, Project, TrashKind, Upload, User
from slicebook.services import changes, trash, uploads
from slicebook.storage import disk, library, locks, names, previews, staging

# Enough to look closely at a print. The original is never kept.
_LARGEST = (2560, 2560)
_PREVIEW = (800, 800)
_LARGEST_DRAWING = 1600
_QUALITY = 88
# A small file can hide a picture that fills the memory. Checked here, before anything is decoded.
_MAX_PIXELS = 50_000_000
Image.MAX_IMAGE_PIXELS = None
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


def adopt(db: Session, project_id: uuid.UUID, user: User, source: Path, caption: str) -> Photo:
    """Make a photo from a file that is on the server already."""
    return _keep(db, project_id, user, source, uuid.uuid7(), caption, None)


def _keep(  # noqa: PLR0913, PLR0917 - a photo and what it shows
    db: Session,
    project_id: uuid.UUID,
    user: User,
    source: Path,
    photo_id: uuid.UUID,
    caption: str,
    print_id: uuid.UUID | None,
) -> Photo:
    picture = _clean(source)
    encoded = _encode(picture)
    with changes.to(db, project_id) as project:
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
            width=picture.width,
            height=picture.height,
            print_id=print_id,
            created_by=user.id,
        )
        library.write(encoded, project.folder, library.PHOTOS, photo.filename)
        project.photos.append(photo)
        upload = db.get(Upload, photo_id)
        if upload is not None:
            db.delete(upload)
    return photo


def _clean(path: Path) -> Image.Image:
    """The picture alone, upright, at a reasonable size, in the usual colours."""
    with locks.held(_ONE_BY_ONE):
        try:
            with Image.open(path, formats=("JPEG", "PNG", "WEBP")) as sent:
                # A JPEG can be decoded at a smaller size from the start.
                sent.draft("RGB", _LARGEST)
                if sent.width * sent.height > _MAX_PIXELS:
                    raise _unreadable()
                upright = ImageOps.exif_transpose(sent)
                upright.thumbnail(_LARGEST)
                return _flatten(upright)
        except (OSError, SyntaxError, ValueError) as exc:
            raise _unreadable() from exc


def _flatten(picture: Image.Image) -> Image.Image:
    """Copy the pixels on a new picture, which leaves everything else behind."""
    profile = picture.info.get("icc_profile")
    if profile and picture.mode == "RGB":
        # Phones use wider colours, which look dull once the profile is gone.
        with suppress(ImageCms.PyCMSError, OSError):
            source = ImageCms.ImageCmsProfile(io.BytesIO(profile))
            converted = ImageCms.profileToProfile(picture, source, ImageCms.createProfile("sRGB"))
            picture = converted or picture
    flat = Image.new("RGB", picture.size, "white")
    if picture.has_transparency_data:
        layer = picture.convert("RGBA")
        flat.paste(layer, mask=layer)
    else:
        flat.paste(picture.convert("RGB"))
    return flat


def _encode(picture: Image.Image) -> bytes:
    content = io.BytesIO()
    picture.save(content, "JPEG", quality=_QUALITY, optimize=True, progressive=True)
    return content.getvalue()


def save_drawing(content: bytes, path: Path) -> tuple[int, int]:
    """Write the drawing of a browser again, transparent parts included. Returns its size."""
    try:
        with (
            locks.held(_ONE_BY_ONE),
            Image.open(io.BytesIO(content), formats=("WEBP", "PNG")) as sent,
        ):
            if max(sent.size) > _LARGEST_DRAWING:
                raise _unreadable()
            pixels = Image.new("RGBA", sent.size)
            pixels.paste(sent.convert("RGBA"))
    except (OSError, SyntaxError, ValueError) as exc:
        raise _unreadable() from exc
    draft = path.with_suffix(".part")
    with disk.reported():
        pixels.save(draft, "WEBP", quality=_QUALITY)
        draft.replace(path)
    return pixels.size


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
        draft.write_bytes(_encode(picture))
        draft.replace(path)
    return path


def change(db: Session, project_id: uuid.UUID, photo_id: uuid.UUID, caption: str) -> Photo:
    """Change the caption of a photo."""
    with changes.to(db, project_id) as project:
        photo = changes.child(project.photos, photo_id)
        photo.caption = caption
    return photo


def delete(db: Session, project_id: uuid.UUID, actor: User, photo_id: uuid.UUID) -> None:
    """Move a photo to the trash."""
    with changes.to(db, project_id) as project:
        photo = changes.child(project.photos, photo_id)
        title = photo.caption or photo.filename
        content = trash.content_of(photos=[photo])
        trash.put(db, project, actor, kind=TrashKind.PHOTO, title=title, content=content)


def _unreadable() -> AppError:
    return AppError(ErrorCode.UNREADABLE_PHOTO, "Not a JPEG, PNG or WebP photo", 422)
