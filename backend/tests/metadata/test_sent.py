"""What the beginning of a file for a printer says, wherever it is cut."""

import io
import struct
import zipfile
from pathlib import Path

import pytest
from metadata.test_readers import BAMBU, FIXTURES, SLICED, png

from slicebook.metadata import sent, threemf

MOVES = b"G1 X10 Y20 E0.5\n" * 20_000


class _Line(io.BytesIO):
    """A slicer that writes without ever going back says the sizes after the content."""

    def tell(self) -> int:
        raise OSError


def _archive(entries: dict[str, bytes], how: int, *, after: bool = False) -> bytes:
    content = _Line() if after else io.BytesIO()
    with zipfile.ZipFile(content, "w", how) as file:
        for name, data in entries.items():
            file.writestr(name, data)
    return content.getvalue()


def _sent(**more: bytes) -> dict[str, bytes]:
    return {
        "[Content_Types].xml": b"<Types/>",
        "Metadata/plate_1.png": png(),
        # The same without its light, then from above: only one of them tells something.
        "Metadata/plate_no_light_1.png": png((250, 250)),
        "Metadata/pick_1.png": png((200, 200)),
        "Metadata/plate_2.png": png((40, 40)),
        "Metadata/plate_1.gcode.md5": b"0123456789ABCDEF0123456789ABCDEF",
        "Metadata/plate_2.gcode.md5": b"not a digest",
        "Metadata/plate_1.gcode": BAMBU.encode() + MOVES,
        "Metadata/slice_info.config": SLICED.encode(),
        **more,
    }


@pytest.mark.parametrize("after", [False, True])
@pytest.mark.parametrize("how", [zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED])
def test_only_the_beginning_is_needed(tmp_path: Path, how: int, after: bool) -> None:
    """The same as in the whole file, however it is written."""
    content = _archive(_sent(), how, after=after)
    start = content.index(b"Metadata/plate_1.gcode", content.index(b"plate_2.gcode.md5"))
    for much in (len(content), start + 4000):
        found = sent.read(content[:much], 1)
        assert (found.plate, found.md5) == (1, "0123456789abcdef0123456789abcdef")
        assert [(one.type, one.color, one.grams) for one in found.filaments] == [
            ("PLA", "#ffffff", 3.6),
            ("PETG", "#f0b010", 0.9),
        ]
    path = tmp_path / "whole.3mf"
    path.write_bytes(content)
    first, second = threemf.read(path)[0].drawn
    assert (first.plate, first.drawings, first.md5) == (1, found.drawings, found.md5)
    assert len(first.drawings) == 2
    assert (second.plate, len(second.drawings), second.md5) == (2, 1, None)
    other = sent.read(content, 2)
    assert (len(other.drawings), other.md5, other.filaments) == (1, None, [])


def test_nothing_is_said_too_soon() -> None:
    """A picture that is cut is not the picture, and nothing breaks wherever it stops."""
    content = _archive(_sent(), zipfile.ZIP_DEFLATED)
    first = content.index(b"PK\x03\x04", content.index(b"Metadata/plate_1.png"))
    assert sent.read(content[: first - 1], 1).drawings == []
    assert len(sent.read(content[:first], 1).drawings) == 1
    for much in range(0, first + 400, 7):
        assert sent.read(content[:much], 1).filaments == []


def test_older_versions_say_the_weight_after_the_gcode() -> None:
    """In their settings, like a project does."""
    gcode = BAMBU.replace("; total filament weight [g] : 3.60,0.00,0.90\n", "").encode() + MOVES
    parts = _sent(**{"Metadata/plate_1.gcode": gcode})
    for much, grams in ((None, [41.2]), (-2000, [])):
        content = _archive(parts, zipfile.ZIP_DEFLATED)[:much]
        weights = [one.grams for one in sent.read(content, 1).filaments if one.grams]
        assert weights == grams


@pytest.mark.parametrize("text", [b"<config>", b"<config/>"])
def test_settings_that_say_nothing(text: bytes) -> None:
    """Broken, or about no plate."""
    parts = {"Metadata/slice_info.config": text}
    assert sent.read(_archive(parts, zipfile.ZIP_DEFLATED), 1) == sent.Sent(1)


def test_what_is_not_a_project() -> None:
    """Whatever the printer gives in its place."""
    entry = struct.pack("<4s5H3I2H", b"PK\x03\x04", 20, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    strange = struct.pack("<4s5H3I2H", b"PK\x03\x04", 20, 0, 99, 0, 0, 0, 0, 0, 0, 0)
    broken = struct.pack("<4s5H3I2H", b"PK\x03\x04", 20, 0, 8, 0, 0, 0, 0, 0, 0, 0)
    for content in (b"", b"PK\x03\x04", b"%PDF", entry, strange, broken + b"\xff" * 40):
        assert sent.read(content, 1) == sent.Sent(1)


def test_a_stored_file_that_looks_like_its_own_end() -> None:
    """What marks an end may also be in a picture."""
    parts = {
        "Metadata/plate_1.png": b"PK\x07\x08" * 10 + png(),
        "Metadata/plate_1.gcode": BAMBU.encode(),
    }
    content = _archive(parts, zipfile.ZIP_STORED, after=True)
    found = sent.read(content, 1)
    assert (len(found.drawings), bool(found.filaments)) == (1, True)
    assert sent.read(content[:200], 1) == sent.Sent(1)


def test_a_bomb_is_not_unpacked() -> None:
    """A small file that would fill the memory."""
    parts = {"Metadata/plate_1.png": bytes(80 * 1024 * 1024), "Metadata/plate_1.gcode": b""}
    assert sent.read(_archive(parts, zipfile.ZIP_DEFLATED), 1) == sent.Sent(1)


def test_a_real_file() -> None:
    """Exported by OrcaSlicer 2.5.4, which says the weight after the movements."""
    content = (FIXTURES / "orcaslicer-2.5.4.gcode.3mf").read_bytes()
    found = sent.read(content[: len(content) // 2], 1)
    assert found.drawings == ["867e15b2-3259", "400b8ef8-1287"]
    assert found.md5 == "91a8f68f47cfc90169722fe89a20ff76"
    assert found.filaments == []
    assert [one.grams for one in sent.read(content, 1).filaments] == [1.86, 1.57]
