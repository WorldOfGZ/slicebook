"""Binary G-code of PrusaSlicer: the same comments, packed.

The format is described in https://github.com/prusa3d/libbgcode.
"""

import struct
import zlib
from pathlib import Path
from typing import BinaryIO

from slicebook.metadata import gcode, values
from slicebook.metadata.details import Details
from slicebook.metadata.settings import Settings

_HEADER = struct.Struct("<4sIH")
_BLOCK = struct.Struct("<HHI")
_GCODE, _THUMBNAIL = 1, 5
_SETTINGS = 2
_METADATA = {0, _SETTINGS, 3, 4}
_PLAIN, _DEFLATE = 0, 1
_LIMIT = 16 * 1024 * 1024


def read(path: Path) -> tuple[Details, gcode.Pictures]:
    """Read the blocks that come before the movements."""
    pairs, settings, picture = _blocks(path)
    details = gcode.describe(pairs, settings)
    details.slicer = values.words(pairs.get("producer", ""))
    details.plates[0].picture = bool(picture)
    return details, {1: picture} if picture else {}


def options(path: Path) -> Settings:
    """Every setting that it was sliced with."""
    return _blocks(path)[1]


def _blocks(path: Path) -> tuple[dict[str, str], Settings, bytes]:
    """What they all say, the settings alone, and the largest picture."""
    pairs: dict[str, str] = {}
    settings: Settings = {}
    best: tuple[int, bytes] = (0, b"")
    with path.open("rb") as file:
        _magic, _version, checksum = _HEADER.unpack(file.read(_HEADER.size))
        while head := file.read(_BLOCK.size):
            kind, compression, size = _BLOCK.unpack(head)
            if kind == _GCODE:
                break
            if compression != _PLAIN:
                (size,) = struct.unpack("<I", file.read(4))
            parameters = file.read(6 if kind == _THUMBNAIL else 2)
            data = _take(file, size)
            file.seek(4 if checksum else 0, 1)
            if kind == _THUMBNAIL:
                _format, width, height = struct.unpack("<HHH", parameters)
                best = max(best, (width * height, data))
            elif kind in _METADATA:
                for line in _unpack(data, compression).splitlines():
                    name, _, value = line.partition("=")
                    pairs.setdefault(name.strip().lower(), value.strip())
                    if kind == _SETTINGS:
                        settings.setdefault(name.strip(), value.strip())
    return pairs, settings, best[1]


def _take(file: BinaryIO, size: int) -> bytes:
    if size > _LIMIT:
        raise ValueError("block too large")
    return file.read(size)


def _unpack(data: bytes, compression: int) -> str:
    if compression == _DEFLATE:
        data = zlib.decompressobj().decompress(data, _LIMIT)
    elif compression != _PLAIN:
        return ""
    return data.decode(errors="replace")
