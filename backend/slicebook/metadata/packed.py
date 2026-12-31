"""The movements of a binary G-code, unpacked, and packed again (docs/adr/0056).

They are packed twice. MeatPack writes the fifteen characters that movements are made of on half a
byte each, and heatshrink then points at what came just before instead of writing it again. Both are
made for the small processor of a printer. The formats are those of
https://github.com/prusa3d/libbgcode, https://github.com/atomicobject/heatshrink and
https://github.com/scottmudge/OctoPrint-MeatPack.

A print has millions of lines: what can be is done on a whole block at once, and not one character
after the other.
"""

import re
import zlib
from binascii import hexlify

# How a block is compressed, and how its text is written.
_PLAIN, _DEFLATE = 0, 1
# How many bits say how far back to look.
_WINDOWS = {2: 11, 3: 12}
_COUNT = 4
_TEXT = 0
_MEATPACK = {1, 2}

_BYTE = 8

# Half a byte each. The twelfth is an E once spaces are left out. The last one says that the
# character comes whole, in a byte of its own.
_SPACED = b"0123456789. \nGX\0"
_CLOSE = b"0123456789.E\nGX\0"
_NEW_LINE = 12
_WHOLE = 15
# What tells the unpacker how to go on, after two bytes that no text holds.
_ORDER = re.compile(rb"\xff\xff(.)", re.DOTALL)
_ON, _OFF, _RESET, _LEAVE_OUT, _KEEP = b"\xfb", b"\xfa", b"\xf9", b"\xf7", b"\xf6"

_FIRST = bytes(high << 4 | _WHOLE for high in range(_WHOLE))
# Nothing is read after a new line, in the same byte.
_SECOND = bytes(_WHOLE << 4 | low for low in range(_WHOLE) if low != _NEW_LINE)
_WITH_WHOLE = re.compile(
    b"([" + re.escape(_FIRST + _SECOND) + b"].|\xff..)",
    re.DOTALL,
)
_ENDED = bytes(0xCC if one & 15 == _NEW_LINE else one for one in range(256))


def text(data: bytes, compression: int, encoding: int, size: int) -> bytes:
    """The text of a block. ``size`` is what it takes once it is not compressed any more."""
    if compression == _DEFLATE:
        data = zlib.decompressobj().decompress(data, size)
    elif window := _WINDOWS.get(compression):
        data = _expand(data, window, size)
    elif compression != _PLAIN:
        raise ValueError("compressed in another way")
    if len(data) != size:
        raise ValueError("not the size that it says")
    if encoding in _MEATPACK:
        return _spell(data)
    if encoding != _TEXT:
        raise ValueError("written in another way")
    return data


def again(content: bytes, compression: int) -> bytes:
    """A block that ``text`` reads, whatever its encoding, compressed as the others are.

    Printers stop on a block that is not written as the one before it. Both ways of packing have a
    place for what they leave as it is, which takes more room and is just as right. MeatPack starts
    there, until it is told otherwise.
    """
    if _ORDER.search(content):
        raise ValueError("this would be an order")
    if compression == _DEFLATE:
        return zlib.compress(content)
    if compression in _WINDOWS:
        return _literally(content)
    if compression != _PLAIN:
        raise ValueError("compressed in another way")
    return content


def _literally(content: bytes) -> bytes:
    """What ``_expand`` reads: a 1 before each byte. The zeros at the end are too few to count."""
    bits = "".join(f"1{one:08b}" for one in content)
    bits += "0" * (-len(bits) % _BYTE)
    return int(bits or "0", 2).to_bytes(len(bits) // _BYTE)


def _expand(data: bytes, window: int, size: int) -> bytes:
    """Undo heatshrink: a 1 then a byte, or a 0, how far back to look and how much to take."""
    # What comes before the start counts as zeros.
    found = bytearray(1 << window)
    end = len(found) + size
    token = window + _COUNT
    bits = left = at = 0
    while len(found) < end:
        if left <= token:
            more = data[at : at + 8]
            at += 8
            bits = (bits & (1 << left) - 1) << 8 * len(more) | int.from_bytes(more)
            left += 8 * len(more)
            if not left:
                break
        left -= 1
        if bits >> left & 1:
            left -= 8
            if left < 0:
                break
            found.append(bits >> left & 255)
            continue
        left -= token
        if left < 0:
            break
        said = bits >> left
        count = (said & 15) + 1
        back = (said >> _COUNT & (1 << window) - 1) + 1
        start = len(found) - back
        piece = found[start : start + count]
        # It may take what it is writing: a few characters, again and again.
        found += piece if count <= back else (piece * count)[:count]
    return bytes(found[1 << window :])


def _spell(data: bytes) -> bytes:
    """Undo MeatPack. A line may be followed by an empty one that was not there."""
    first, *rest = _ORDER.split(data)
    packed, letters = False, _SPACED
    found = [first]
    for order, piece in zip(rest[::2], rest[1::2], strict=True):
        if order == _ON:
            packed = True
        elif order in {_OFF, _RESET}:
            packed = False
        elif order == _LEAVE_OUT:
            letters = _CLOSE
        elif order == _KEEP:
            letters = _SPACED
        found.append(_letters(piece, letters) if packed else piece)
    return b"".join(found)


def _letters(data: bytes, letters: bytes) -> bytes:
    """Two characters a byte, except where one of them comes whole."""
    parts = _WITH_WHOLE.split(data)
    # All that has none of these is spelled in one go. No such byte is 255, which keeps them apart.
    plain = b"\xff".join(parts[::2]).translate(_ENDED)
    # The first character is the second half of its byte: read backwards, they are in order.
    spelled = hexlify(plain[::-1])[::-1].translate(_spelling(letters))
    parts[::2] = spelled.split(b"\0\0")
    parts[1::2] = [_both(part, letters) for part in parts[1::2]]
    return b"".join(parts)


def _spelling(letters: bytes) -> bytes:
    return bytes.maketrans(b"0123456789abcdef", letters)


def _both(part: bytes, letters: bytes) -> bytes:
    """A byte that announces one or two whole characters, then these."""
    known = part[0]
    if known == 0xFF:  # noqa: PLR2004 - both of them
        return part[1:]
    if known & 15 == _WHOLE:
        return part[1:] + letters[known >> 4 : (known >> 4) + 1]
    return letters[known & 15 : (known & 15) + 1] + part[1:]
