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
# Of all of them together, and how many are looked at. This runs in the server: what someone made to
# keep it busy has to end soon (docs/adr/0050).
_LARGEST = 64 * 1024 * 1024
_MOST = 500
# A slicer draws a plate twice.
_DRAWINGS = 4
_PIECE = 64 * 1024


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
    seen: set[str] = set()
    for name, data, whole in _entries(content):
        if name in seen:
            # An archive that someone wrote by hand. The first one counts.
            continue
        seen.add(name)
        if name == f"Metadata/plate_{number}.gcode":
            plate = gcode.beginning(data)
            found.filaments = _weighed(plate)
        elif not whole:
            continue
        elif (match := threemf.DRAWING.fullmatch(name)) and int(match[1]) == number:
            if len(found.drawings) < _DRAWINGS:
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
    at, left = 0, _LARGEST
    for _ in range(_MOST):
        if left <= 0 or not content.startswith(_FILE, at) or len(content) < at + _HEADER.size:
            return
        _is, _needs, flags, method, _time, _date, _crc, packed, _size, named, extra = (
            _HEADER.unpack_from(content, at)
        )
        name = at + _HEADER.size
        start = name + named + extra
        after = bool(flags & _SIZES_AFTER)
        if method == _DEFLATED:
            data, end, size = _inflated(content, start, left)
            left -= size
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


def _inflated(content: bytes, start: int, most: int) -> tuple[bytes, int | None, int]:
    """What is there of a file, where it ends, and its size as far as it was unpacked."""
    inflate = zlib.decompressobj(-zlib.MAX_WBITS)
    kept, size, at, rest = b"", 0, start, b""
    try:
        while not inflate.eof and size < most and (rest or at < len(content)):
            if not rest:
                # A piece at a time: what comes after the end is copied each time.
                rest = content[at : at + _PIECE]
                at += len(rest)
            piece = inflate.decompress(rest, _KEPT)
            kept += piece[: _KEPT - len(kept)]
            size += len(piece)
            rest = inflate.unconsumed_tail
    except zlib.error:
        return b"", None, size
    return kept, at - len(inflate.unused_data) if inflate.eof else None, size


def _end_of(content: bytes, start: int) -> int | None:
    """Where a file that is not packed ends, when only what comes after it says its size."""
    end, checksum, done = content.find(_AFTER, start), 0, start
    view = memoryview(content)
    while end >= 0:
        if content[end + 8 : end + 12] == struct.pack("<I", end - start):
            # From where the last one stopped: a file can look like its own end many times.
            checksum, done = zlib.crc32(view[done:end], checksum), end
            if content[end + 4 : end + 8] == struct.pack("<I", checksum):
                return end
        end = content.find(_AFTER, end + 1)
    return None
