"""The movements of a binary G-code. Real ones are read in test_readers.py."""

import pytest

from slicebook.metadata import packed

HEATSHRINK = (2, 3)
MEATPACK = 2
ON, LEAVE_OUT, KEEP, OFF, RESET = (
    b"\xff\xff" + one for one in (b"\xfb", b"\xf7", b"\xf6", b"\xfa", b"\xf9")
)


def _bits(*tokens: str | tuple[int, int], window: int) -> bytes:
    """A character as it is, or how far back to look and how much to take."""
    found = "".join(
        f"1{ord(one):08b}" if isinstance(one, str) else f"0{one[0] - 1:0{window}b}{one[1] - 1:04b}"
        for one in tokens
    )
    found += "0" * (-len(found) % 8)
    return int(found, 2).to_bytes(len(found) // 8)


def _meatpack(text: str, letters: str = "0123456789. \nGX") -> bytes:
    """Written after its description, as simply as can be: two characters at a time."""
    found, at = bytearray(), 0
    while at < len(text):
        # An end of line fills its byte.
        pair = "\n\n" if text[at] == "\n" else text[at : at + 2]
        low, high = (letters.index(one) if one in letters else 15 for one in pair)
        found.append(high << 4 | low)
        found += "".join(one for one in pair if one not in letters).encode()
        at += 1 if text[at] == "\n" else 2
    return bytes(found)


def _full(text: bytes) -> bytes:
    """Without the empty lines, which say nothing."""
    return b"".join(line for line in text.splitlines(keepends=True) if line.strip())


@pytest.mark.parametrize(("compression", "window"), [(2, 11), (3, 12)])
def test_what_came_before_is_taken_again(compression: int, window: int) -> None:
    """Near or far, and even what is being written."""
    data = _bits("G", "1", " ", (3, 3), "a", (1, 16), (21, 2), window=window)
    text = b"G1 G1 " + b"a" * 17 + b" G"
    assert packed.text(data, compression, 0, len(text)) == text
    # Before the start, there are zeros.
    assert packed.text(_bits((5, 2), "a", window=window), compression, 0, 3) == b"\0\0a"


def test_two_characters_in_a_byte() -> None:
    """Those that are not among the fifteen come whole after it: one of the two, or both."""
    text = "G1 X10.5 Y7\nM117 Hello\nG92 E0\n;TYPE:Perimeter\nG1 X3\n"
    data = ON + _meatpack(text)
    assert _full(packed.text(data, 0, MEATPACK, len(data))) == text.encode()


def test_an_e_in_the_place_of_a_space() -> None:
    """Movements have no spaces then, and comments are left as they are."""
    close = "0123456789.E\nGX"
    data = b";TYPE:Custom\n" + ON + LEAVE_OUT + _meatpack("G1X10E.5\n", close)
    data += OFF + b"M117 G5 now\n" + ON + _meatpack("G1E2\n", close)
    data += KEEP + _meatpack("G1 X1\n") + RESET + b"; end\n"
    assert _full(packed.text(data, 0, MEATPACK, len(data))) == (
        b";TYPE:Custom\nG1X10E.5\nM117 G5 now\nG1E2\nG1 X1\n; end\n"
    )


def test_nothing_is_read_after_the_end_of_a_line() -> None:
    """The rest of its byte is there to fill it."""
    data = ON + bytes([0x1D, 0x5C, 0x1D, 0xCC])
    assert packed.text(data, 0, MEATPACK, len(data)) == b"G1\n\nG1\n\n"


@pytest.mark.parametrize("compression", [0, 1, *HEATSHRINK])
@pytest.mark.parametrize("encoding", [0, 1, MEATPACK])
def test_a_text_that_is_packed_again_is_the_same(compression: int, encoding: int) -> None:
    """In the way of the blocks around it: a printer stops on another one."""
    for text in (b"", b"M117 Hello\n", "; café\nG1X1E2\n".encode() * 500):
        data = packed.again(text, compression)
        assert packed.text(data, compression, encoding, len(text)) == text


def test_what_nobody_can_read_is_said() -> None:
    """Rather than a part of it, or something else."""
    text = b"G1 X1 E1\n"
    for compression in (1, *HEATSHRINK):
        data = packed.again(text, compression)
        for left, size in ((data[:-6], len(text)), (data, len(text) + 100), (b"", 1)):
            with pytest.raises(ValueError, match="size"):
                packed.text(left, compression, 0, size)
    for compression, encoding in ((4, 0), (0, 3)):
        with pytest.raises(ValueError, match="another way"):
            packed.text(text, compression, encoding, len(text))
    with pytest.raises(ValueError, match="another way"):
        packed.again(text, 4)
    with pytest.raises(ValueError, match="order"):
        packed.again(b"; \xff\xff\xfb", 0)
