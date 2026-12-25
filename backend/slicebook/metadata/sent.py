"""What a slicer sent to a printer, from the beginning of the file (docs/adr/0042).

A printer of Bambu Lab gives its files slowly, and only from their first byte. Bambu Studio puts the
pictures of the plate first, then the G-code, which starts with its weight and its colours. The
rest, which is nearly all of it, is never asked. A ZIP is read from its end: this one is cut.
"""

import struct
import zlib
from collections.abc import Iterator
from dataclasses import dataclass, field

from slicebook.metadata import gcode, threemf
from slicebook.metadata.details import Filament, Plate
from slicebook.metadata.xml import Broken

_FILE, _AFTER = b"PK\x03\x04", b"PK\x07\x08"
_HEADER = struct.Struct("<4s5H3I2H")
_SIZES_AFTER = 1 << 3
_STORED, _DEFLATED = 0, 8
# After the data: what it is, its checksum, and its two sizes, short or long.
_SHORT, _LONG = 16, 24
# Of a file once unpacked. More is a movement, or is there to fill the memory.
_KEPT = 1024 * 1024
_LARGEST = 64 * 1024 * 1024


@dataclass
class Sent:
    """A plate, as it was sent."""

    plate: int
    # As in ``details.Drawn``.
    drawings: list[str] = field(default_factory=list)
    md5: str | None = None
    # Those that have a weight.
    filaments: list[Filament] = field(default_factory=list)


def read(content: bytes, number: int) -> Sent:
    """Everything that the beginning of a 3MF says of a plate."""
    found = Sent(number)
    for name, data, whole in _entries(content):
        if name == f"Metadata/plate_{number}.gcode":
            plate = gcode.beginning(data)
            found.filaments = _weighed(plate)
        elif not whole:
            continue
        elif (match := threemf.DRAWING.fullmatch(name)) and int(match[1]) == number:
            found.drawings.append(threemf.fingerprint(zlib.crc32(data), len(data)))
        elif (match := threemf.MD5.fullmatch(name)) and int(match[1]) == number:
            found.md5 = threemf.digest(data)
        elif name == threemf.SLICED and not found.filaments:
            # Older versions only give the weight here, after the G-code.
            found.filaments = _weighed(_sliced(data, number))
    return found


def _weighed(plate: Plate | None) -> list[Filament]:
    return [one for one in plate.filaments if one.grams] if plate else []


def _sliced(data: bytes, number: int) -> Plate | None:
    known: dict[int, Plate] = {}
    try:
        threemf.slices(data, known)
    except Broken, ValueError:
        return None
    return known.get(number)


def _entries(content: bytes) -> Iterator[tuple[str, bytes, bool]]:
    """The files of an archive: their name, their content, and whether all of it is there."""
    at = 0
    while content.startswith(_FILE, at) and len(content) >= at + _HEADER.size:
        _is, _needs, flags, method, _time, _date, _crc, packed, _size, named, extra = (
            _HEADER.unpack_from(content, at)
        )
        name = at + _HEADER.size
        start = name + named + extra
        after = bool(flags & _SIZES_AFTER)
        if method == _DEFLATED:
            data, end = _inflated(content, start)
        elif method == _STORED:
            end = _end_of(content, start) if after else start + packed
            data = content[start:end]
        else:
            return
        cut = method == _DEFLATED and len(data) == _KEPT
        whole = end is not None and end <= len(content) and not cut
        yield content[name : name + named].decode(errors="replace"), data, whole
        if end is None:
            return
        at = end
        if after:
            at += _SHORT if content.startswith(_FILE, end + _SHORT) else _LONG


def _inflated(content: bytes, start: int) -> tuple[bytes, int | None]:
    """What is there of a file, up to a limit, and where it ends."""
    inflate = zlib.decompressobj(-zlib.MAX_WBITS)
    kept, size, rest = b"", 0, content[start:]
    try:
        while rest and not inflate.eof and size < _LARGEST:
            piece = inflate.decompress(rest, _KEPT)
            kept += piece[: _KEPT - len(kept)]
            size += len(piece)
            rest = inflate.unconsumed_tail
    except zlib.error:
        return b"", None
    return kept, len(content) - len(inflate.unused_data) if inflate.eof else None


def _end_of(content: bytes, start: int) -> int | None:
    """Where a file that is not packed ends, when only what comes after it says its size."""
    end = content.find(_AFTER, start)
    while end >= 0:
        size = content[end + 8 : end + 12] == struct.pack("<I", end - start)
        if size and content[end + 4 : end + 8] == struct.pack("<I", zlib.crc32(content[start:end])):
            return end
        end = content.find(_AFTER, end + 1)
    return None
