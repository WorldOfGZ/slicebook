"""Names that every system accepts."""

import pytest

from slicebook.storage import names


@pytest.mark.parametrize(
    ("sent", "kept"),
    [
        ("bracket.stl", "bracket.stl"),
        ("Support d'angle (v2).STEP", "Support d'angle (v2).STEP"),
        ("../../etc/passwd", "-..-etc-passwd"),
        ("C:\\parts\\arm.stl", "C--parts-arm.stl"),
        ('a<b>:"c"|?*.obj', "a-b---c----.obj"),
        ("  lots   of\tspace .stl", "lots of space.stl"),
        (".hidden.stl", "hidden.stl"),
        ("_notes", "notes"),
        ("..", "file"),
        ("CON", "_CON"),
        ("nul.stl", "_nul.stl"),
        ("arm\u202elts.exe", "armlts.exe"),
        ("ends with dots...", "ends with dots"),
        ("e\u0301tau.stl", "\u00e9tau.stl"),
    ],
)
def test_names_are_cleaned(sent: str, kept: str) -> None:
    """Whatever a browser, or someone pretending to be one, sends."""
    assert names.clean(sent, "file") == kept


def test_long_names_keep_their_extension() -> None:
    """Counted in bytes, which is what file systems count."""
    long = names.clean("\u6a21\u578b" * 80 + ".gcode.3mf", "file")
    assert long.endswith(".gcode.3mf")
    assert len(long.encode()) <= 100


def test_extensions() -> None:
    """A sliced 3MF has two, and a sentence with a dot has none."""
    assert names.split("plate.gcode.3mf") == ("plate", ".gcode.3mf")
    assert names.split("plate.v2.3mf") == ("plate.v2", ".3mf")
    assert names.split("README") == ("README", "")
    assert names.split("made by hand. see note") == ("made by hand. see note", "")


@pytest.mark.parametrize(
    ("title", "folder"),
    [
        ("Desk lamp, v2", "desk-lamp-v2"),
        ("\u00c9tag\u00e8re d'angle", "etagere-d-angle"),
        ("\u5377\u304d\u53d6\u308a", "\u5377\u304d\u53d6\u308a"),
        ("con", "_con"),
        ("!!!", "project"),
    ],
)
def test_titles_become_folders(title: str, folder: str) -> None:
    """In any language."""
    assert names.slug(title, "project") == folder


def test_a_taken_name_gets_a_number() -> None:
    """Before the extension."""
    taken = {"photo.jpg", "photo-2.jpg"}
    assert names.free("photo.jpg", taken.__contains__) == "photo-3.jpg"
    assert names.free("lamp", taken.__contains__) == "lamp"
