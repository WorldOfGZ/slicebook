"""The only place that touches the files of the library (docs/adr/0004).

The library may be a network share: slow, full, or gone. Every failure becomes an error that
people can understand, and nothing is ever overwritten.
"""

import errno
import hashlib
import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path

from slicebook.core.config import get_settings
from slicebook.core.errors import AppError, ErrorCode
from slicebook.storage import disk

NOTES = "_notes"
PHOTOS = "_attachments"
MANIFEST = "_slicebook.json"
# What was deleted, until it is erased (services/trash.py).
TRASH = ".trash"
# Files that have no project yet (services/waiting.py). No project can take this name.
WAITING = "_waiting"
# Files being copied. On the same disk as the projects, so that the last step is a rename. It is
# there from the first project on, so a library in use is never empty.
_INCOMING = ".incoming"

_BLOCK = 1024 * 1024


@dataclass(frozen=True)
class Parcel:
    """A file that is on the disk of the library, but not in a project yet."""

    key: uuid.UUID
    path: Path
    size: int
    sha256: str


def locate(*parts: str) -> Path:
    """A path of the library, whatever the parts: never a path outside it."""
    root = get_settings().library_dir.resolve()
    path = root.joinpath(*parts)
    if not path.resolve().is_relative_to(root) or path == root:
        raise AppError(ErrorCode.LIBRARY_UNAVAILABLE, "This path leaves the library", 503)
    return path


def exists(*parts: str) -> bool:
    """Whether something already has this name."""
    with disk.reported():
        return os.path.lexists(locate(*parts))


def folders() -> list[str]:
    """The folders at the top of the library, but those of the application."""
    with disk.reported():
        return sorted(
            entry.name
            for entry in os.scandir(get_settings().library_dir)
            if entry.is_dir(follow_symlinks=False) and not entry.name.startswith((".", "_"))
        )


def walk() -> Iterator[tuple[tuple[str, ...], int]]:
    """The files of the projects and of the trash, each with its size."""
    root = get_settings().library_dir.resolve()
    with disk.reported():
        for top in (*folders(), TRASH):
            for folder, _folders, files in (root / top).walk():
                for name in files:
                    path = folder / name
                    yield path.relative_to(root).parts, path.stat().st_size


def check_present() -> None:
    """Refuse to go on with an empty library: the share is not mounted.

    New files would be hidden once it comes back, and deleted ones would still be there.
    """
    with disk.reported():
        if not any(get_settings().library_dir.iterdir()):
            raise FileNotFoundError(errno.ENOENT, "the library is empty")


def create_folder(name: str, *, again: bool = False) -> None:
    """Make the folder of a project. ``again``: it may be there, after an interruption."""
    with disk.reported():
        locate(_INCOMING).mkdir(parents=True, exist_ok=True)
        locate(name).mkdir(exist_ok=again)


def make_room_to_wait() -> None:
    """Make the folder of the files without a project, which may come before any project."""
    with disk.reported():
        for name in (_INCOMING, WAITING):
            locate(name).mkdir(parents=True, exist_ok=True)


def move(old: tuple[str, ...], new: tuple[str, ...]) -> None:
    """Rename a folder. Does nothing when it is already done, after an interruption."""
    source, target = locate(*old), locate(*new)
    with disk.reported():
        if not source.exists() and target.exists():
            return
        # On some systems "Arm" and "arm" are one name, which can still be renamed.
        if target.exists() and not target.samefile(source):
            raise FileExistsError(errno.EEXIST, "name already used")
        source.rename(target)


def move_file(old: tuple[str, ...], new: tuple[str, ...]) -> None:
    """Move a file. Does nothing when it is already done, or when someone removed it by hand."""
    source, target = locate(*old), locate(*new)
    with disk.reported():
        if not source.exists():
            check_present()
            return
        if target.exists():
            raise FileExistsError(errno.EEXIST, "name already used")
        target.parent.mkdir(parents=True, exist_ok=True)
        source.rename(target)


@contextmanager
def parcel(source: Path, key: uuid.UUID) -> Iterator[Parcel]:
    """Copy a file to the disk of the library and work out its hash on the way.

    The copy can take minutes on a slow share: it happens before any lock is taken. What was not
    placed at the end is deleted.
    """
    incoming = locate(_INCOMING)
    path = incoming / key.hex
    digest = hashlib.sha256()
    size = 0
    try:
        with disk.reported():
            check_present()
            incoming.mkdir(exist_ok=True)
            with source.open("rb") as reader, path.open("wb") as writer:
                while block := reader.read(_BLOCK):
                    writer.write(block)
                    digest.update(block)
                    size += len(block)
                disk.settle(writer)
        yield Parcel(key, path, size, digest.hexdigest())
    finally:
        with suppress(OSError):
            path.unlink(missing_ok=True)


def place(sent: Parcel, *parts: str) -> None:
    """Give a parcel its place in a project."""
    target = locate(*parts)
    with disk.reported():
        _join(target)
        sent.path.rename(target)
        _settle_folder(target.parent)


def write(content: bytes, *parts: str) -> None:
    """Write a small file in one step: it is never seen half-written."""
    target = locate(*parts)
    draft = target.with_name(f".{target.name}.part")
    with disk.reported():
        _join(target)
        with draft.open("wb") as writer:
            writer.write(content)
            disk.settle(writer)
        draft.replace(target)


def read(*parts: str) -> bytes | None:
    """The content of a small file, or nothing when it is not there."""
    with disk.reported():
        try:
            return locate(*parts).read_bytes()
        except FileNotFoundError:
            return None


def existing(*parts: str) -> Path:
    """The path of a file about to be sent, or an error if someone removed it by hand."""
    path = locate(*parts)
    with disk.reported():
        if not path.is_file():
            raise AppError(ErrorCode.FILE_MISSING, "This file is not in the library any more", 404)
    return path


def delete(*parts: str) -> None:
    """Delete one file. No error when someone already did it by hand."""
    path = locate(*parts)
    with disk.reported():
        try:
            path.unlink()
        except FileNotFoundError:
            check_present()


def delete_if_empty(*parts: str) -> None:
    """Remove a folder, unless something the application does not know is still in it."""
    with suppress(OSError):
        locate(*parts).rmdir()


def forget_parcels() -> None:
    """Delete the copies that a sudden stop left behind. Only at startup."""
    with suppress(OSError):
        for path in locate(_INCOMING).iterdir():
            path.unlink()


def _join(target: Path) -> None:
    """Prepare the folder of a file. The one of the project must be there already."""
    project = locate(target.relative_to(get_settings().library_dir.resolve()).parts[0])
    if not project.is_dir():
        raise FileNotFoundError(errno.ENOENT, "the folder of the project is missing")
    if target.parent != project:
        target.parent.mkdir(exist_ok=True)
    if target.name != MANIFEST and target.parent.name != NOTES and target.exists():
        raise FileExistsError(errno.EEXIST, "a version is never overwritten")


def _settle_folder(folder: Path) -> None:
    """Make a rename survive a power cut, where the system allows it."""
    if os.name != "posix":
        return
    with suppress(OSError):
        descriptor = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
