"""Archives written while they are sent: neither the memory nor the disk has to hold them."""

import io
import json
import zipfile
from collections.abc import Iterable, Iterator
from pathlib import Path

from slicebook.models import Project
from slicebook.storage import library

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


def stream(files: Iterable[tuple[str, Path | bytes]]) -> Iterator[bytes]:
    """An archive of these files, piece by piece."""
    pipe = _Pipe()
    with zipfile.ZipFile(pipe, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
        for name, source in files:
            # Without a date: it would say when someone worked.
            entry = zipfile.ZipInfo(name, _OLDEST)
            entry.compress_type = zipfile.ZIP_DEFLATED
            reader = io.BytesIO(source) if isinstance(source, bytes) else source.open("rb")
            with reader, archive.open(entry, "w", force_zip64=True) as writer:
                while block := reader.read(_BLOCK):
                    writer.write(block)
                    if ready := pipe.take():
                        yield ready
    yield pipe.take()


def of_project(project: Project) -> Iterator[tuple[str, Path | bytes]]:
    """Everything the library has about a project, laid out the same way (docs/adr/0004)."""
    root = project.folder
    manifest = library.read(root, library.MANIFEST)
    yield f"{root}/{library.MANIFEST}", manifest or json.dumps({}).encode()
    for note in project.notes:
        yield f"{root}/{library.NOTES}/{note.filename}", note.content.encode()
    for file in project.files:
        for version in file.versions:
            path = library.existing(root, file.name, version.filename)
            yield f"{root}/{file.name}/{version.filename}", path
    for photo in project.photos:
        path = library.existing(root, library.PHOTOS, photo.filename)
        yield f"{root}/{library.PHOTOS}/{photo.filename}", path
