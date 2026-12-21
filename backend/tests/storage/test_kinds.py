"""Recognising files."""

from pathlib import Path

import pytest
from library import CUBE, archive

from slicebook.core.errors import AppError
from slicebook.models import FileRole
from slicebook.storage import kinds

BINARY_STL = b"solid in name only".ljust(80, b"\0") + (2).to_bytes(4, "little") + b"\0" * 100


@pytest.mark.parametrize(
    ("name", "role"),
    [
        ("arm.STEP", FileRole.SOURCE),
        ("arm.3mf", FileRole.MESH),
        ("arm.gcode.3mf", FileRole.SLICED),
        ("arm.bgcode", FileRole.SLICED),
        ("arm.pdf", FileRole.OTHER),
        ("arm", FileRole.OTHER),
    ],
)
def test_the_extension_gives_the_role(name: str, role: FileRole) -> None:
    """A first guess, that people can correct."""
    assert kinds.role_of(name) == role


@pytest.mark.parametrize(
    ("name", "content", "right"),
    [
        ("a.stl", CUBE, True),
        ("a.stl", BINARY_STL, True),
        ("a.stl", BINARY_STL + b"a note", True),
        ("a.stl", BINARY_STL[:-1], False),
        ("a.stl", b"", False),
        ("a.3mf", archive(model=b"<model/>"), True),
        ("a.3mf", archive(model=b"<model/>")[:-30], False),
        ("a.gcode.3mf", b"G28", False),
        ("a.step", b"ISO-10303-21;\nHEADER;", True),
        ("a.stp", b"solid", False),
        ("a.bgcode", b"GCDE\x01\0", True),
        ("a.bgcode", b"G28", False),
        ("a.gcode", b"; made by a slicer\nG28\n", True),
        ("a.gcode", b"PK\x03\x04\0\0", False),
        ("a.f3d", b"anything", True),
    ],
)
def test_the_content_is_checked(tmp_path: Path, name: str, content: bytes, right: bool) -> None:
    """When the format can be recognised for sure."""
    path = tmp_path / "sent"
    path.write_bytes(content)
    if right:
        kinds.check(path, name)
    else:
        with pytest.raises(AppError, match="does not match"):
            kinds.check(path, name)
