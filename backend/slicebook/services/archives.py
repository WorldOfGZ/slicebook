"""Archives written while they are sent: neither the memory nor the disk has to hold them."""

import io
import json
import os
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import Project
from slicebook.services import changes
from slicebook.storage import disk, library

_BLOCK = 256 * 1024
_OLDEST = (1980, 1, 1, 0, 0, 0)


class _Pipe(io.RawIOBase):
    """Where an archive is written, and read again at once."""

    def __init__(self) -> None:
        self._waiting = bytearray()

    def writable(self) -> bool:
        return True

    def write(self, data: object, /) -> int:
        size = len(self._waiting)
        self._waiting += data  # type: ignore[operator]
        return len(self._waiting) - size

    def take(self) -> bytes:
        """What was written since the last time."""
        taken = bytes(self._waiting)
        self._waiting.clear()
        return taken


@dataclass(frozen=True)
class _Found:
    """A file as it was when someone was allowed to have it."""

    path: Path
    is_now: tuple[int, ...]

    def open(self) -> BinaryIO:
        """Open it when its turn comes, which can be hours later.

        Another file may have its name by then, that nobody allowed.
        """
        reader = self.path.open("rb")
        if _identity(os.fstat(reader.fileno())) != self.is_now:
            reader.close()
            raise AppError(ErrorCode.FILE_MISSING, "This file is not the same any more", 404)
        return reader


def _identity(found: os.stat_result) -> tuple[int, ...]:
    return found.st_ino, found.st_size, found.st_mtime_ns


def stream(files: Iterable[tuple[str, Path | bytes]]) -> Iterator[bytes]:
    """An archive of these files, piece by piece.

    They are looked at now, and read when their turn comes.
    """
    with disk.reported():
        found = [
            (name, one if isinstance(one, bytes) else _Found(one, _identity(one.stat())))
            for name, one in files
        ]
    return _write(found)


def _write(files: Iterable[tuple[str, _Found | bytes]]) -> Iterator[bytes]:
    pipe = _Pipe()
    with zipfile.ZipFile(pipe, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
        for name, source in files:
            # Without a date: it would say when someone worked.
            entry = zipfile.ZipInfo(name, _OLDEST)
            entry.compress_type = zipfile.ZIP_DEFLATED
            reader = io.BytesIO(source) if isinstance(source, bytes) else source.open()
            with reader, archive.open(entry, "w", force_zip64=True) as writer:
                while block := reader.read(_BLOCK):
                    writer.write(block)
                    if ready := pipe.take():
                        yield ready
    yield pipe.take()


def of_project(project: Project) -> Iterator[tuple[str, Path | bytes]]:
    """Everything the library has about a project, laid out the same way (docs/adr/0004)."""
    # Named after its title: the number of a folder tells that another project has the same one.
    folder, root = project.folder, changes.folder_name(project.title)
    manifest = library.read(folder, library.MANIFEST)
    yield f"{root}/{library.MANIFEST}", manifest or json.dumps({}).encode()
    for note in project.notes:
        yield f"{root}/{library.NOTES}/{note.filename}", note.content.encode()
    for file in project.files:
        for version in file.versions:
            path = library.existing(folder, file.name, version.filename)
            yield f"{root}/{file.name}/{version.filename}", path
    for photo in project.photos:
        path = library.existing(folder, library.PHOTOS, photo.filename)
        yield f"{root}/{library.PHOTOS}/{photo.filename}", path
