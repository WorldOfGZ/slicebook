"""The objects of a plate, one by one. The files of ``fixtures`` are real."""

import io
import zipfile
from pathlib import Path

import pytest
from library import plate_of

from slicebook.metadata import pieces
from slicebook.metadata.__main__ import main
from slicebook.metadata.details import Details, Piece, Plate, Stop, StopKind

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def _plate(content: bytes, grams: float | None = 10, until: float | None = None) -> Plate:
    plate = Plate(number=1, grams=grams)
    pieces.describe(plate, io.BytesIO(content), metres=0, until=until)
    return plate


def _read(content: bytes, grams: float | None = 10) -> list[Piece]:
    return _plate(content, grams).pieces


def _weights(found: list[Piece]) -> list[tuple[str, float | None]]:
    return [(one.name, one.grams) for one in found]


def _details(tmp_path: Path, extension: str, content: bytes) -> Details:
    source = tmp_path / "sent"
    source.write_bytes(content)
    return Details.model_validate_json(main(source, extension, tmp_path))


@pytest.mark.parametrize(
    ("name", "labels", "base", "lid"),
    [
        ("bambu-studio-2.9.2.gcode.3mf", ["47", "58"], 0.91, 0.33),
        (
            "orcaslicer-2.5.4.gcode.3mf",
            ["base.stl id:0 copy 0", "lid.stl id:1 copy 0"],
            0.95,
            0.35,
        ),
    ],
)
def test_a_real_plate(
    tmp_path: Path, name: str, labels: list[str], base: float, lid: float
) -> None:
    """Two boxes and a tower where the colours change, which is in neither of them.

    PrusaSlicer says 1.01 g for the first one alone.
    """
    details = Details.model_validate_json(main(FIXTURES / name, ".gcode.3mf", tmp_path))
    assert details.bed == [(0, 0), (180, 0), (180, 180), (0, 180)]
    (plate,) = details.plates
    assert [one.label for one in plate.pieces] == labels
    assert _weights(plate.pieces) == [("base", base), ("lid", lid)]
    # Around what is laid down: 20 x 15 mm, without the width of a line.
    (left, front), _corner, (right, back), _last = plate.pieces[0].outline
    assert sorted([right - left, back - front]) == pytest.approx([14.6, 19.6], abs=0.01)


def test_the_gcode_of_bambu_studio_alone(tmp_path: Path) -> None:
    """It only has numbers: the names are in the project around it."""
    with zipfile.ZipFile(FIXTURES / "bambu-studio-2.9.2.gcode.3mf") as project:
        gcode = project.read("Metadata/plate_1.gcode")
    (plate,) = _details(tmp_path, ".gcode", gcode).plates
    assert [(one.label, one.name) for one in plate.pieces] == [("47", ""), ("58", "")]


def test_a_plate_for_klipper(tmp_path: Path) -> None:
    """The printer has its own names, in capitals and without spaces. People read the others."""
    content = plate_of(("hips 2.5mm", 40), ("chest", 60))
    details = _details(tmp_path, ".gcode", content)
    assert details.bed == [(0, 0), (200, 0), (200, 200), (0, 200)]
    assert details.plates[0].pieces == [
        Piece(
            label="HIPS_2.5MM.STL_ID_0_COPY_0",
            name="hips 2.5mm",
            grams=40,
            outline=[(0, 10), (15, 10), (15, 25)],
        ),
        Piece(
            label="CHEST.STL_ID_1_COPY_0",
            name="chest",
            grams=60,
            outline=[(20, 10), (35, 10), (35, 25)],
        ),
    ]


def test_labels_without_comments() -> None:
    """What is left is the name of the printer, without what slicers add."""
    lines = [b"M83"]
    # The closest one first, and the tenth after the second.
    for at in (10, 2, 1):
        label = b"left arm.step_id_%d_copy_1" % at if at == 1 else b"arm_id_%d_copy_0" % at
        label = label.replace(b" ", b"_")
        lines += [b"EXCLUDE_OBJECT_START NAME=" + label, b"G1 X1 Y1 E1", b"EXCLUDE_OBJECT_END"]
    found = _read(b"\n".join(lines), grams=3)
    assert _weights(found) == [("left_arm", 1), ("arm", 1), ("arm", 1)]
    assert [one.label[-9:] for one in found] == ["_1_COPY_1", "_2_COPY_0", "10_COPY_0"]
    # Nothing drew them.
    assert found[0].outline == []


NUMBERED = b"""M486 S0
M486 Atee.stl (Instance 1)
M486 S-1
M486 S1
M486 AM83 lid.3mf
M486 S-1
M83
M486 S1
G1 X10 Y10 E3
M486 S-1
G1 X0 Y0 E1
M486 S0
G1 X30 Y30 E6
M486 S-1
"""


@pytest.mark.parametrize(
    "content",
    [
        NUMBERED,
        # RepRap writes both at once.
        NUMBERED.replace(b"\nM486 A", b" A").replace(b"tee.stl (Instance 1)", b'"tee.stl"'),
        # Without the names, they are two objects all the same.
        b"\n".join(line for line in NUMBERED.splitlines() if b" A" not in line),
        # And a slicer may write its own comments too.
        NUMBERED.replace(b"M486 S0\nG1", b"; printing object tee.stl id:0 copy 0\nM486 S0\nG1")
        .replace(b"M486 S1\nG1", b"M486 S1\n; printing object M83 lid.3mf id:1 copy 0\nG1")
        .replace(b"E3\n", b"E3\n; stop printing object M83 lid.3mf id:1 copy 0\n"),
    ],
)
def test_objects_that_have_a_number(content: bytes) -> None:
    """Printers of Prusa and others with Marlin: they are told once, before the print."""
    found = _read(content, grams=10)
    assert [one.grams for one in found] == [6, 3]
    assert [one.outline[0] for one in found] == [(30, 30), (10, 10)]
    if b" A" in content or b"M486 A" in content:
        assert [one.name for one in found] == ["tee", "M83 lid"]
    else:
        assert [(one.label, one.name) for one in found] == [("0", ""), ("1", "")]


def test_what_prusaslicer_writes_for_klipper() -> None:
    """Names in quotes, with neither spaces nor dots."""
    content = b"""EXCLUDE_OBJECT_DEFINE NAME='left_arm_stl_(Instance_2)' POLYGON=[[0,0],[9,0],[9,9]]
M83
EXCLUDE_OBJECT_START NAME='left_arm_stl_(Instance_2)'
G1 X1 Y1 E2
EXCLUDE_OBJECT_END NAME='left_arm_stl_(Instance_2)'
EXCLUDE_OBJECT_START NAME='step_by_step_step'
G1 X1 Y1 E2
EXCLUDE_OBJECT_END NAME='step_by_step_step'
"""
    found = _read(content, grams=4)
    assert _weights(found) == [("left_arm", 2), ("step_by_step", 2)]
    assert found[0].outline == [(0, 0), (9, 0), (9, 9)]


def test_movements_without_spaces() -> None:
    """As a binary G-code has them, with empty lines. Neither G10 nor G92 is a movement."""
    content = b"""M83
G92E50
G10E70
G28E70
; printing object arm.stl id:0 copy 0
G1X10Y-20E.5

G1E-2F2400
G1E2F2400
G1X30Y20.5E1.5
; stop printing object arm.stl id:0 copy 0
G3X0Y0I1J1E2
"""
    (found,) = _read(content, grams=4)
    assert (found.grams, found.outline[0], found.outline[2]) == (2, (10, -20), (30, 20.5))


def test_where_the_filament_is_counted_from_the_start() -> None:
    """Some printers want the position of the filament, and not how much more of it."""
    content = b"""M82
G92 E0
G1 X0 Y0 E5
; printing object arm.stl id:0 copy 0
G1 X10 Y10 E15
G1 X30 Y20 E25 ; not E99
; stop printing object arm.stl id:0 copy 0
G92 E0
; printing object base.stl id:1 copy 0
G1 E-1
G1 E0
G3 X5 Y5 I1 J1 E5
; stop printing object base.stl id:1 copy 0
"""
    found = _read(content, grams=30)
    assert _weights(found) == [("arm", 20), ("base", 5)]
    assert found[0].outline == [(10, 10), (30, 10), (30, 20), (10, 20)]


def test_a_line_cut_between_two_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    """Whatever the size of the pieces."""
    content = plate_of(("chest", 60), ("hips", 40))
    whole = _read(content, grams=100)
    monkeypatch.setattr(pieces, "_CHUNK", 7)
    assert _read(content, grams=100) == whole
    assert _weights(whole) == [("chest", 60), ("hips", 40)]


def test_what_is_not_known_stays_so() -> None:
    """Neither a weight nor an object is made up."""
    assert _read(b"M83\nG1 X1 Y1 E5\n") == []
    assert _weights(_read(plate_of(("arm", 10)), grams=None)) == [("arm", None)]
    # One that lays nothing down is not there.
    empty = b"; printing object arm.stl id:0 copy 0\n; stop printing object arm.stl id:0 copy 0\n"
    assert _read(empty) == []


def test_too_much_is_left_out() -> None:
    """Hundreds of objects, or a file that takes too long: half an answer would be wrong."""
    content = plate_of(*[(f"clip {at}", 1) for at in range(201)])
    assert _read(content) == []
    assert len(_read(content.partition(b"EXCLUDE_OBJECT_START NAME=clip_200")[0])) == 200
    late = _plate(plate_of(("arm", 1)) + b";Z:1\n;TYPE:Support\n;PAUSE_PRINT\n", until=1)
    assert (late.pieces, late.supports, late.stops) == ([], None, None)


def test_a_round_object_has_fewer_corners() -> None:
    """They go with every page that shows the file."""
    corners = [[at, at * at] for at in range(100)]
    content = f"EXCLUDE_OBJECT_DEFINE NAME=A POLYGON={corners}\nEXCLUDE_OBJECT_START NAME=A\n"
    (found,) = _read(content.encode() + b"M83\nG1 X1 E1\n")
    assert (len(found.outline), found.outline[:2]) == (32, [(0, 0), (3, 9)])


@pytest.mark.parametrize(
    ("settings", "corners"),
    [
        ({"bed_shape": "0x0,250x0,250x210,0x210"}, 4),
        ({"printable_area": ["0x0", "250x0", "250x210", "0x210"]}, 4),
        ({"printable_area": ",".join(f"{at}x{at * at}" for at in range(72))}, 32),
        ({"printable_area": "0x0,250x0"}, 0),
        ({"printable_area": "nonsense"}, 0),
        ({}, 0),
    ],
)
def test_the_bed(settings: dict[str, str | list[str]], corners: int) -> None:
    """Square or round, as each slicer writes it."""
    assert len(pieces.bed(settings)) == corners


@pytest.mark.parametrize(
    ("content", "supports"),
    [
        (b";TYPE:External perimeter\n;TYPE:Support material interface\n", True),
        (b"; FEATURE: Outer wall\n; FEATURE: Support\n; FEATURE: Bridge\n", True),
        # Cura
        (b";TYPE:WALL-OUTER\n;TYPE:SUPPORT-INTERFACE\n", True),
        (b";TYPE:Inner wall\n; support_type = tree(auto)\n", False),
        (b"G1 X1 Y1 E1\n; support_type = tree(auto)\n", None),
    ],
)
def test_supports_are_what_is_laid_down(content: bytes, supports: bool | None) -> None:
    """Each slicer says what it lays down. Without a word of it, nobody knows."""
    assert _plate(content).supports is supports


def test_where_a_print_stops() -> None:
    """At the height of the layer that comes next. Before the first one, it is no stop."""
    content = (
        b";CUSTOM_GCODE\n;LAYER_CHANGE\n;Z:2.4000001\n;PAUSE_PRINT\nM117 Put the nut in\nM601\n"
        b"; Z_HEIGHT: 3\n; PAUSE_PRINTING\nM400 U1\n;Z:4\n;COLOR_CHANGE,T0,#E0C040\nM117 Change\n"
        b";CUSTOM_GCODE\nM300\n"
    )
    assert _plate(content).stops == [
        Stop(kind=StopKind.PAUSE, height=2.4, message="Put the nut in"),
        Stop(kind=StopKind.PAUSE, height=3),
        Stop(kind=StopKind.COLOR, height=4),
        Stop(kind=StopKind.GCODE, height=4),
    ]
    assert _plate(b";Z:1\n").stops == []
    assert _plate(b";PAUSE_PRINT\n").stops is None
    many = _plate(b";Z:1\n" + b";PAUSE_PRINT\n" * 1000).stops
    assert many
    assert len(many) == 50
