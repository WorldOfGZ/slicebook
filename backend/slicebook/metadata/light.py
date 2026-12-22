"""Light copies of large objects, made by a browser (docs/adr/0019).

A few hundred kilobytes in place of a file of 50 MB, close enough for a screen. The server does not
use them, but it hands them to others: it checks that one is what it says, and nothing more.
"""

import math
import struct
import sys
import zlib
from array import array

# The mark of the format, then the numbers of points, of triangles and of colours. The lowest corner
# and the size of a step, in mm. The size of the object and its volume. All of it little-endian,
# like the memory of every device that shows objects.
_HEADER = struct.Struct("<4s3I4f3f4xd")
_MAGIC = b"SLB1"
_MOST = 1_000_000
_MOST_COLORS = 255
# Three steps of two bytes for a point, three points of four bytes for a triangle.
_LARGEST = _HEADER.size + _MOST_COLORS * 4 + _MOST * 6 + 2 + _MOST * 12 + _MOST


class NotLight(Exception):
    """The content is not a light copy."""


def rewrite(content: bytes) -> bytes:
    """Check a copy, and return it compressed again: nothing else can hide in it."""
    unpacker = zlib.decompressobj(wbits=31)
    try:
        plain = unpacker.decompress(content, _LARGEST + 1)
    except zlib.error as exc:
        raise NotLight from exc
    if not unpacker.eof or unpacker.unused_data or len(plain) > _LARGEST:
        raise NotLight
    _check(plain)
    return zlib.compress(plain, level=6, wbits=31)


def _check(plain: bytes) -> None:
    if len(plain) < _HEADER.size:
        raise NotLight
    magic, points, triangles, colors, *numbers = _HEADER.unpack_from(plain)
    if magic != _MAGIC or not 0 < points <= _MOST or not 0 < triangles <= _MOST:
        raise NotLight
    if colors > _MOST_COLORS or not all(math.isfinite(number) for number in numbers):
        raise NotLight
    start = _HEADER.size + colors * 4 + points * 6
    start += start % 4
    end = start + triangles * 12
    by_triangle = triangles if colors > 1 else 0
    if len(plain) != end + by_triangle:
        raise NotLight
    corners = array("I", plain[start:end])
    if sys.byteorder == "big":  # pragma: no cover - no such machine to test on
        corners.byteswap()
    if max(corners) >= points or (by_triangle and max(plain[end:]) >= colors):
        raise NotLight
