"""Binary G-code of PrusaSlicer: the same comments and the same movements, packed.

The format is described in https://github.com/prusa3d/libbgcode.
"""

import struct
import zlib
from collections.abc import Iterator
from contextlib import suppress
from pathlib import Path
from typing import BinaryIO, NamedTuple

from slicebook.metadata import gcode, packed, pieces, values
from slicebook.metadata.details import Details
from slicebook.metadata.settings import Settings

_HEADER = struct.Struct("<4sIH")
_BLOCK = struct.Struct("<HHI")
_GCODE, _THUMBNAIL = 1, 5
_SETTINGS = 2
_METADATA = {0, _SETTINGS, 3, 4}
_PLAIN, _DEFLATE = 0, 1
_LIMIT = 16 * 1024 * 1024
# Slicers cut the movements every 64 KB.
_LONGEST = 1024 * 1024


class _Block(NamedTuple):
    kind: int
    compression: int
    parameters: bytes
    data: bytes
    # In bytes, once it is not compressed any more.
    size: int


def read(path: Path) -> tuple[Details, gcode.Pictures]:
    """Read the blocks that come before the movements, then these."""
    pairs, settings, picture = _start(path)
    details = gcode.describe(pairs, settings)
    details.slicer = values.words(pairs.get("producer", ""))
    (plate,) = details.plates
    plate.picture = bool(picture)
    # Packed in a way that nobody knows, or cut short: what they say stays unknown.
    with path.open("rb") as file, suppress(ValueError, struct.error, zlib.error):
        pieces.describe(plate, _Movements(file), metres=gcode.metres(plate))
    if plate.pieces:
        details.bed = pieces.bed(settings)
    return details, {1: picture} if picture else {}


def options(path: Path) -> Settings:
    """Every setting that it was sliced with."""
    return _start(path)[1]


class _Movements:
    """The text of the movements, that is read as the one of a file."""

    def __init__(self, file: BinaryIO) -> None:
        self._blocks = _blocks(file)

    def read(self, _size: int, /) -> bytes:
        """A block at a time, whatever its size. Nothing is left once there is no text."""
        for block in self._blocks:
            if block.kind != _GCODE:
                continue
            if block.size > _LONGEST:
                raise ValueError("block too large")
            (encoding,) = struct.unpack("<H", block.parameters)
            if text := packed.text(block.data, block.compression, encoding, block.size):
                return text
        return b""


def _start(path: Path) -> tuple[dict[str, str], Settings, bytes]:
    """What comes before the movements: all it says, the settings alone, the largest picture."""
    pairs: dict[str, str] = {}
    settings: Settings = {}
    best: tuple[int, bytes] = (0, b"")
    with path.open("rb") as file:
        for block in _blocks(file):
            if block.kind == _GCODE:
                break
            if block.kind == _THUMBNAIL:
                _format, width, height = struct.unpack("<HHH", block.parameters)
                best = max(best, (width * height, block.data))
            elif block.kind in _METADATA:
                for line in _unpack(block.data, block.compression).splitlines():
                    name, _, value = line.partition("=")
                    pairs.setdefault(name.strip().lower(), value.strip())
                    if block.kind == _SETTINGS:
                        settings.setdefault(name.strip(), value.strip())
    return pairs, settings, best[1]


def _blocks(file: BinaryIO) -> Iterator[_Block]:
    _magic, _version, checksum = _HEADER.unpack(file.read(_HEADER.size))
    while head := file.read(_BLOCK.size):
        kind, compression, whole = _BLOCK.unpack(head)
        size = whole
        if compression != _PLAIN:
            (size,) = struct.unpack("<I", file.read(4))
        parameters = file.read(6 if kind == _THUMBNAIL else 2)
        if size > _LIMIT:
            raise ValueError("block too large")
        yield _Block(kind, compression, parameters, file.read(size), whole)
        file.seek(4 if checksum else 0, 1)


def _unpack(data: bytes, compression: int) -> str:
    if compression == _DEFLATE:
        data = zlib.decompressobj().decompress(data, _LIMIT)
    elif compression != _PLAIN:
        return ""
    return data.decode(errors="replace")
