"""Files and their versions. A version is only ever added or deleted (docs/adr/0010)."""

import hashlib
import uuid
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.metadata import light
from slicebook.models import (
    FileRole,
    FileVersion,
    Photo,
    Project,
    ProjectFile,
    TrashKind,
    Upload,
    User,
    WaitingFile,
)
from slicebook.models.base import utc_now
from slicebook.schemas.shapes import Drawing, Picture, Shape
from slicebook.services import analysis, changes, photos, trash, uploads
from slicebook.storage import disk, kinds, library, locks, names, pictures, staging

_FALLBACK = "file"


@dataclass(frozen=True)
class Label:
    """What comes with the content of a version."""

    name: str
    comment: str
    # The file that gets the version, when it is already known.
    file_id: uuid.UUID | None = None
    # Known when an older library is imported.
    number: int | None = None
    created_at: datetime | None = None
    sent_as: str | None = None
    # The side that is down. Without it, the same as for the version before.
    side: int | None = None


def add_version(
    db: Session,
    project_id: uuid.UUID,
    user: User,
    upload_id: uuid.UUID,
    label: Label,
) -> ProjectFile:
    """Turn a complete upload into a version.

    Without ``label.file_id``, a file of the same name gets the version, or a new file is created.
    """
    # Copying can take longer than a connection holds: asking again must not add it twice. The
    # version takes the identifier of the upload, which tells that it is done.
    with locks.held(upload_id):
        done = db.get(FileVersion, upload_id)
        if done is not None:
            return changes.child(_project(db, project_id).files, done.file_id)
        _upload, source = uploads.complete(db, project_id, user, upload_id)
        label = replace(label, name=names.clean(label.name, _FALLBACK))
        # Refused before the copy, and checked again once alone on the project.
        _target(_project(db, project_id), label)
        kinds.check(source, label.name)
        with library.parcel(source, upload_id) as sent:
            file = join(db, project_id, user, sent, label)
        staging.delete(upload_id)
    return file


def adopt(
    db: Session, project_id: uuid.UUID, user: User, source: Path, label: Label
) -> ProjectFile:
    """Make a version from a file that is on the server already."""
    label = replace(label, name=names.clean(label.name, _FALLBACK))
    kinds.check(source, label.name)
    with library.parcel(source, uuid.uuid7()) as sent:
        return join(db, project_id, user, sent, label)


def restore(
    db: Session, project_id: uuid.UUID, user: User, file_id: uuid.UUID, number: int
) -> ProjectFile:
    """Make an old version the current one again: a new version gets its content."""
    project = _project(db, project_id)
    file, version = _version(project, file_id, number)
    source = library.existing(project.folder, file.name, version.filename)
    with library.parcel(source, uuid.uuid7()) as sent:
        if sent.sha256 != version.sha256:
            raise AppError(ErrorCode.FILE_DAMAGED, "The file changed since it was sent", 409)
        return join(db, project_id, user, sent, _again(file, version))


def join(
    db: Session,
    project_id: uuid.UUID,
    user: User,
    sent: library.Parcel,
    label: Label,
) -> ProjectFile:
    """Make a version from a parcel."""
    with changes.to(db, project_id) as project:
        file = _target(project, label)
        if file is None:
            file = ProjectFile(
                name=label.name,
                role=kinds.role_of(label.name),
                last_number=0,
                created_by=user.id,
            )
            project.files.append(file)
        number = max(label.number or 0, file.last_number + 1)
        while library.exists(project.folder, file.name, _filename(number, file.name)):
            # Left by a sudden stop, or put there by hand: it stays, and the number is skipped.
            number += 1
        library.place(sent, project.folder, file.name, _filename(number, file.name))
        file.last_number = number
        # The same program writes them the same way.
        side = file.versions[-1].side if file.versions and label.side is None else label.side or 0
        file.versions.append(
            FileVersion(
                id=sent.key,
                number=number,
                filename=_filename(number, file.name),
                sent_as=_other_name(file, label),
                size=sent.size,
                sha256=sent.sha256,
                comment=label.comment,
                analysis=analysis.needed(file.name),
                side=side,
                sources=[],
                created_by=user.id,
                created_at=label.created_at or utc_now(),
            )
        )
        waited = db.get(WaitingFile, sent.key)
        if waited is not None:
            _take_over(file.versions[-1], waited)
            db.delete(waited)
        upload = db.get(Upload, sent.key)
        if upload is not None:
            db.delete(upload)
    analysis.wake()
    return file


def _take_over(version: FileVersion, waited: WaitingFile) -> None:
    """Keep what was read and drawn while the file waited. The pictures have the same place."""
    version.analysis, version.details = waited.analysis, waited.details
    version.shape, version.picture = waited.shape, waited.picture


def _again(file: ProjectFile, version: FileVersion) -> Label:
    return Label(
        file.name, version.comment, file_id=file.id, sent_as=version.sent_as, side=version.side
    )


def _other_name(file: ProjectFile, label: Label) -> str | None:
    """The name of a version, when the one of its file does not say it."""
    name = names.clean(label.sent_as or label.name, _FALLBACK)
    return None if names.key(name) == names.key(file.name) else name


def _filename(number: int, name: str) -> str:
    return f"v{number:03}_{name}"


def _target(project: Project, label: Label) -> ProjectFile | None:
    """The file that gets the version, if it exists already."""
    if label.file_id is None:
        return _named(project, label.name)
    file = changes.child(project.files, label.file_id)
    _same_extension(file.name, label.name)
    return file


def _named(project: Project, name: str) -> ProjectFile | None:
    wanted = names.key(name)
    return next((file for file in project.files if names.key(file.name) == wanted), None)


def _same_extension(old: str, new: str) -> None:
    if names.split(old)[1].lower() != names.split(new)[1].lower():
        raise AppError(ErrorCode.WRONG_EXTENSION, "The extension of a file cannot change", 409)


def change(  # noqa: PLR0913 - the fields of a file
    db: Session,
    project_id: uuid.UUID,
    file_id: uuid.UUID,
    *,
    name: str | None = None,
    role: FileRole | None = None,
    quantity: int | None = None,
    yields: int | None = None,
) -> ProjectFile:
    """Rename a file, correct its role, or say how many of it an object takes.

    The versions keep the name they were sent with.
    """
    with changes.to(db, project_id) as project:
        file = changes.child(project.files, file_id)
        if name is not None:
            _rename(db, project, file, names.clean(name, _FALLBACK))
        if role is not None:
            file.role = role
        # One or the other: four prints for an object, or ten objects from a print.
        if quantity is not None:
            file.quantity = quantity
            file.yields = file.yields if quantity == 1 else 1
        if yields is not None:
            file.yields = yields
            file.quantity = file.quantity if yields == 1 else 1
    return file


def _rename(db: Session, project: Project, file: ProjectFile, name: str) -> None:
    before = file.name
    if name == before:
        return
    _same_extension(before, name)
    same = names.key(name) == names.key(before)
    if not same and (_named(project, name) or library.exists(project.folder, name)):
        raise AppError(ErrorCode.NAME_TAKEN, "Another file has this name", 409)
    file.moving_from, file.name = before, name
    # Written down first: if the server stops now, the next start finishes the job.
    db.commit()
    try:
        library.move((project.folder, before), (project.folder, name))
    except AppError:
        file.moving_from, file.name = None, before
        db.commit()
        raise
    file.moving_from = None


def delete(db: Session, project_id: uuid.UUID, actor: User, file_id: uuid.UUID) -> None:
    """Move a file to the trash with all its versions."""
    with changes.to(db, project_id) as project:
        _delete(db, project, actor, changes.child(project.files, file_id))


def delete_version(
    db: Session, project_id: uuid.UUID, actor: User, file_id: uuid.UUID, number: int
) -> None:
    """Move one version to the trash. Its number is never used again."""
    with changes.to(db, project_id) as project:
        file, version = _version(project, file_id, number)
        if len(file.versions) == 1:
            _delete(db, project, actor, file)
            return
        title, content = f"{file.name}, v{number}", trash.content_of(files=[(file, [version])])
        trash.put(db, project, actor, kind=TrashKind.VERSION, title=title, content=content)


def _delete(db: Session, project: Project, actor: User, file: ProjectFile) -> None:
    title, content = file.name, trash.content_of(files=[(file, file.versions)])
    trash.put(db, project, actor, kind=TrashKind.FILE, title=title, content=content)


def comment(
    db: Session, project_id: uuid.UUID, file_id: uuid.UUID, number: int, text: str
) -> ProjectFile:
    """Say what a version is about, even afterwards. Its content never changes."""
    with changes.to(db, project_id) as project:
        file, version = _version(project, file_id, number)
        version.comment = text
    return file


def paint(db: Session, project_id: uuid.UUID, file_id: uuid.UUID, color: str | None) -> ProjectFile:
    """Choose the colour of the filament, or go back to the one that the file gives."""
    with changes.to(db, project_id) as project:
        file = changes.child(project.files, file_id)
        file.color = color
    return file


def choose(
    db: Session, project_id: uuid.UUID, file_id: uuid.UUID, number: int | None
) -> ProjectFile:
    """Say which version is the good one, or go back to the last."""
    with changes.to(db, project_id) as project:
        file = changes.child(project.files, file_id)
        if number is not None:
            _version(project, file_id, number)
        file.good = number
    return file


def turn(
    db: Session, project_id: uuid.UUID, file_id: uuid.UUID, number: int, side: int
) -> ProjectFile:
    """Lay the object on another side: some CAD programs have another idea of what is up."""
    with changes.to(db, project_id) as project:
        file, version = _version(project, file_id, number)
        version.side = side
    return file


def trace(
    db: Session,
    project_id: uuid.UUID,
    file_id: uuid.UUID,
    number: int,
    sources: list[tuple[uuid.UUID, int]],
) -> ProjectFile:
    """Say which versions a sliced file was made from."""
    with changes.to(db, project_id) as project:
        file, version = _version(project, file_id, number)
        found = [_version(project, *source)[1] for source in sources]
        if version in found:
            raise AppError(ErrorCode.INVALID_REQUEST, "A version cannot come from itself", 422)
        version.sources = [str(source.id) for source in dict.fromkeys(found)]
    return file


def draw(  # noqa: PLR0913, PLR0917 - one object, and what the browser says of it
    db: Session,
    project: Project,
    file_id: uuid.UUID,
    number: int,
    image: bytes,
    drawing: Drawing,
) -> ProjectFile:
    """Keep the picture that a browser made of an object, and what it measured."""
    file, version = _version(project, file_id, number)
    keep_drawing(version, image, drawing)
    # Nothing that someone changed: neither the date of the project nor its copies move.
    db.commit()
    return file


def keep_drawing(one: FileVersion | WaitingFile, image: bytes, drawing: Drawing) -> None:
    """Write the picture of an object, and describe it."""
    width, height = photos.save_drawing(image, pictures.prepare(one.id) / "object.webp")
    one.shape = Shape.model_validate(drawing, from_attributes=True).model_dump()
    one.picture = Picture(
        width=width,
        height=height,
        scale=drawing.scale,
        color=drawing.color,
        side=drawing.side,
        tag=hashlib.sha256(image).hexdigest()[:16],
    ).model_dump()


def picture(
    project: Project,
    file_id: uuid.UUID,
    number: int,
    plate: int | None = None,
    photo: int | None = None,
) -> Path:
    """Where the picture of a version is, the one of a plate, or a photo that came with it."""
    _file, version = _version(project, file_id, number)
    if photo is not None:
        path = pictures.photo(version.id, photo)
    elif plate is not None:
        path = pictures.plate(version.id, plate)
    else:
        path = pictures.drawn(version.id)
    if not path.is_file():
        raise AppError(ErrorCode.NOT_FOUND, "No picture", 404)
    return path


def take_photo(  # noqa: PLR0913, PLR0917 - a photo, and where it is
    db: Session, project: Project, user: User, file_id: uuid.UUID, number: int, photo: int
) -> Photo:
    """Make a photo of the project from one that came with a version."""
    path = picture(project, file_id, number, photo=photo)
    title = names.split(changes.child(project.files, file_id).name)[0]
    return photos.adopt(db, project.id, user, path, title, once=True)


def lighten(
    project: Project, file_id: uuid.UUID, number: int, plate: int, copy: bytes
) -> ProjectFile:
    """Keep the light copy that a browser made of a large object."""
    file, version = _version(project, file_id, number)
    known = {one["number"] for one in (version.details or {}).get("plates", [])}
    if plate and plate not in known:
        raise AppError(ErrorCode.NOT_FOUND, "No such plate", 404)
    try:
        content = light.rewrite(copy)
    except light.NotLight as exc:
        raise AppError(ErrorCode.WRONG_CONTENT, "This is not a light copy", 422) from exc
    pictures.prepare(version.id)
    with disk.reported():
        # At once: someone may be reading the one before.
        path = pictures.light(version.id, plate)
        fresh = path.with_suffix(f".{uuid.uuid4().hex}")
        fresh.write_bytes(content)
        fresh.replace(path)
    return file


def light_copy(version: FileVersion, plate: int) -> Path:
    """Where the light copy of an object is."""
    path = pictures.light(version.id, plate)
    if not path.is_file():
        raise AppError(ErrorCode.NOT_FOUND, "No light copy", 404)
    return path


def version_of(project: Project, file_id: uuid.UUID, number: int) -> FileVersion:
    """A version of a file."""
    return _version(project, file_id, number)[1]


def locate(db: Session, found: Sequence[ProjectFile]) -> dict[str, tuple[uuid.UUID, int]]:
    """The file and the number of the versions that others come from, by identifier."""
    wanted = {uuid.UUID(one) for file in found for one in _origins(file)}
    rows = db.execute(
        select(FileVersion.id, FileVersion.file_id, FileVersion.number).where(
            FileVersion.id.in_(wanted)
        )
    )
    return {str(version_id): (file_id, number) for version_id, file_id, number in rows}


def _origins(file: ProjectFile) -> Iterator[str]:
    for version in file.versions:
        yield from version.sources


def content(project: Project, file_id: uuid.UUID, number: int) -> tuple[Path, str]:
    """Where a version is on the disk, and the name to give to who downloads it."""
    file, version = _version(project, file_id, number)
    return library.existing(project.folder, file.name, version.filename), version.filename


def _version(project: Project, file_id: uuid.UUID, number: int) -> tuple[ProjectFile, FileVersion]:
    file = changes.child(project.files, file_id)
    for version in file.versions:
        if version.number == number:
            return file, version
    raise AppError(ErrorCode.NOT_FOUND, "Unknown version", 404)


def _project(db: Session, project_id: uuid.UUID) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise AppError(ErrorCode.NOT_FOUND, "Unknown project", 404)
    return project
