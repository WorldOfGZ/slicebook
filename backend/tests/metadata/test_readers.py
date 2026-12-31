"""What sliced files say. Those of `fixtures` are real, the others follow the code of the slicers.

The G-code of Snapmaker Orca is cut. Its 3MF is a real project of four plates whose objects, names,
pictures and folders were replaced: the settings and the way it is written are its own. The others
come whole from the command line of each slicer, in a container: two boxes made for this, in two
colours, and only the first one for PrusaSlicer 2.7.2. Its version 2.9.8 was given the T and the lid
of test_by_hand.py, for a printer that knows its objects by their numbers.
"""

import io
import json
import struct
import zipfile
import zlib
from pathlib import Path

import pytest
from library import archive, picture
from PIL import ExifTags, Image

from slicebook.metadata import bgcode, pieces
from slicebook.metadata.__main__ import main
from slicebook.metadata.details import MOST_PHOTOS, Details, Personal, Stop, StopKind

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def png(size: tuple[int, int] = (300, 300)) -> bytes:
    content = io.BytesIO()
    Image.new("RGBA", size, (240, 176, 16, 255)).save(content, "PNG")
    return content.getvalue()


def _read(tmp_path: Path, extension: str, content: bytes) -> Details:
    source = tmp_path / "sent"
    source.write_bytes(content)
    return Details.model_validate_json(main(source, extension, tmp_path))


def test_gcode_of_snapmaker_orca(tmp_path: Path) -> None:
    """Made by Snapmaker Orca 2.4.3 for a U1."""
    path = FIXTURES / "snapmaker-orca-2.4.3.gcode"
    details = Details.model_validate_json(main(path, ".gcode", tmp_path))
    assert (details.slicer, details.printer) == ("Snapmaker Orca 2.4.3", "Snapmaker U1")
    assert (details.nozzle, details.layer_height) == (0.4, 0.2)
    (plate,) = details.plates
    assert (plate.seconds, plate.grams, plate.layers) == (559, 1.68, 40)
    (filament,) = plate.filaments
    assert (filament.type, filament.color, filament.grams) == ("PLA", "#f2754e", 1.68)
    assert filament.metres == pytest.approx(0.564, abs=0.001)


def test_project_of_snapmaker_orca(tmp_path: Path) -> None:
    """Four plates that were not sliced: what is on them, and neither time nor weight.

    Their filaments are in test_planned.py.
    """
    path = FIXTURES / "snapmaker-orca-2.4.2.3mf"
    details = Details.model_validate_json(main(path, ".3mf", tmp_path))
    assert (details.slicer, details.printer) == ("Snapmaker Orca 2.4.2", "Snapmaker U1")
    assert (details.nozzle, details.layer_height) == (0.4, 0.2)
    assert [(plate.number, plate.name, plate.objects) for plate in details.plates] == [
        (1, "Boxes", ["box_small", "box_large"]),
        (2, "Lids", ["lid"]),
        (3, "Tray", ["tray"]),
        (4, "Feet", ["foot_left", "foot_right"]),
    ]
    assert all(plate.picture for plate in details.plates)
    assert not any(plate.seconds or plate.grams for plate in details.plates)
    # Each part keeps the folder that it came from, and nothing else leads to someone.
    assert details.personal == [Personal.PATHS]


# What the same two boxes take, for each slicer.
SLICED_BOXES = {
    "bambu-studio-2.9.2.gcode.3mf": ("BambuStudio 02.09.02.65", 1807, [4.41, 1.67]),
    "orcaslicer-2.5.4.gcode.3mf": ("OrcaSlicer 2.5.4", 1140, [1.86, 1.57]),
}


@pytest.mark.parametrize("name", SLICED_BOXES)
def test_a_real_project_and_its_gcode_say_the_same(tmp_path: Path, name: str) -> None:
    """One comes from the settings of the project, the other from the comments of the G-code."""
    slicer, seconds, grams = SLICED_BOXES[name]
    with zipfile.ZipFile(FIXTURES / name) as project:
        gcode = project.read("Metadata/plate_1.gcode")
    whole = Details.model_validate_json(main(FIXTURES / name, ".gcode.3mf", tmp_path))
    alone = _read(tmp_path, ".gcode", gcode)
    for details in (whole, alone):
        assert (details.slicer, details.printer) == (slicer, "Bambu Lab A1 mini")
        assert (details.nozzle, details.layer_height) == (0.4, 0.2)
        (plate,) = details.plates
        assert plate.seconds == seconds
        assert plate.grams == pytest.approx(sum(grams), abs=0.011)
        assert [one.grams for one in plate.filaments] == grams
        assert [(one.type, one.color) for one in plate.filaments] == [
            ("PLA", "#f0b010"),
            ("PLA", "#2f6f8f"),
        ]
    assert whole.plates[0].objects == ["base.stl", "lid.stl"]
    assert alone.plates[0].layers == 20


def test_real_files_of_prusaslicer(tmp_path: Path) -> None:
    """Its 3MF holds the object, and no plate."""
    path = FIXTURES / "prusaslicer-2.7.2.bgcode"
    details = Details.model_validate_json(main(path, ".bgcode", tmp_path))
    (plate,) = details.plates
    assert (details.slicer, details.nozzle, details.layer_height) == ("PrusaSlicer 2.7.2", 0.4, 0.2)
    assert (plate.seconds, plate.grams) == (285, 1.01)
    assert (plate.filaments[0].type, plate.filaments[0].color) == ("PETG", "#f0b010")
    assert (plate.supports, plate.stops, plate.pieces) == (False, [], [])
    path = FIXTURES / "prusaslicer-2.7.2.3mf"
    details = Details.model_validate_json(main(path, ".3mf", tmp_path))
    assert (details.slicer, details.plates) == ("PrusaSlicer 2.7.2", [])


BINARY = FIXTURES / "prusaslicer-2.9.8-by-hand.bgcode"


def test_the_movements_of_a_binary_gcode(tmp_path: Path) -> None:
    """They say as much as those of a text: what PrusaSlicer writes in one was compared."""
    details = Details.model_validate_json(main(BINARY, ".bgcode", tmp_path))
    assert (details.slicer, details.printer) == ("PrusaSlicer 2.9.8", "MK4S")
    assert details.bed == [(0, 0), (250, 0), (250, 210), (0, 210)]
    (plate,) = details.plates
    assert (plate.grams, plate.supports) == (5.34, True)
    assert plate.stops == [
        Stop(kind=StopKind.PAUSE, height=2.07, message="Put the magnet in"),
        Stop(kind=StopKind.COLOR, height=4.12),
        Stop(kind=StopKind.GCODE, height=6),
    ]
    # The rest went around them, before the first layer.
    assert [(one.label, one.name, one.grams) for one in plate.pieces] == [
        ("0", "tee", 4.62),
        ("1", "lid G2 big", 0.68),
    ]
    assert plate.pieces[1].outline == [
        (100.2, 130.2),
        (114.8, 130.2),
        (114.8, 144.8),
        (100.2, 144.8),
    ]


def test_each_character_of_the_movements_counts() -> None:
    """All that they lay down is the length that the slicer announces, to a hundredth of a mm.

    It does not count the 2 mm that go back up at the end.
    """
    for path in (BINARY, FIXTURES / "prusaslicer-2.7.2.bgcode"):
        (plate,) = bgcode.read(path)[0].plates
        with path.open("rb") as file:
            reading = pieces._Reading()
            for text in pieces._lines(bgcode._Movements(file)):
                reading.take(text)
        assert plate.filaments[0].metres
        assert reading.total + 2 == pytest.approx(plate.filaments[0].metres * 1000, abs=0.01)


@pytest.mark.parametrize("kept", [0.4, 0.7, 0.999])
def test_a_binary_gcode_that_was_cut_says_what_comes_before(tmp_path: Path, kept: float) -> None:
    """Half of the movements would give a wrong weight, and miss a stop."""
    content = BINARY.read_bytes()
    details = _read(tmp_path, ".bgcode", content[: int(len(content) * kept)])
    (plate,) = details.plates
    assert (details.printer, plate.grams, details.bed) == ("MK4S", 5.34, [])
    assert (plate.supports, plate.stops, plate.pieces) == (None, None, [])


def test_movements_that_nobody_can_read(tmp_path: Path) -> None:
    """In a form that is not known, or larger than any slicer makes them."""

    def content(compression: int, encoding: int, text: bytes) -> bytes:
        head = struct.pack("<HHI", 1, compression, len(text))
        head += struct.pack("<I", len(text)) if compression else b""
        return struct.pack("<4sIH", b"GCDE", 1, 0) + head + struct.pack("<H", encoding) + text

    known = b";Z:1\n;TYPE:Support material\n"
    for compression, encoding, text, supports in (
        (0, 0, known, True),
        (9, 0, known, None),
        (0, 9, known, None),
        (0, 0, known + b"\n" * 2**20, None),
    ):
        details = _read(tmp_path, ".bgcode", content(compression, encoding, text))
        assert details.plates[0].supports is supports


BAMBU = """; HEADER_BLOCK_START
; BambuStudio 02.09.02.65
; model printing time: 8m 1s; total estimated time: 1h 14m 2s
; total layer number: 90
; total filament length [mm] : 1200.50,0.00,300.00
; total filament weight [g] : 3.60,0.00,0.90
; HEADER_BLOCK_END
; CONFIG_BLOCK_START
; filament_colour = #FFFFFF;#000000;#F0B010
; filament_type = PLA;PLA;PETG
; layer_height = 0.16
; nozzle_diameter = 0.4
; printer_model = Bambu Lab A1 mini
; CONFIG_BLOCK_END
"""
CURA = """;FLAVOR:Marlin
;TIME:6666
;Filament used: 1.5m, 0.2m
;Layer height: 0.12
;TARGET_MACHINE.NAME:Ultimaker S3
;Generated with Cura_SteamEngine 5.10.0
;LAYER_COUNT:250
"""


def test_gcode_of_bambu_studio(tmp_path: Path) -> None:
    """The time includes the preparation, and a filament that is not used is left out."""
    details = _read(tmp_path, ".gcode", BAMBU.encode())
    assert details.slicer == "BambuStudio 02.09.02.65"
    (plate,) = details.plates
    assert (plate.seconds, plate.grams, plate.layers) == (4442, 4.5, 90)
    kinds = [(filament.type, filament.color) for filament in plate.filaments]
    assert kinds == [("PLA", "#ffffff"), ("PETG", "#f0b010")]


def test_gcode_of_cura(tmp_path: Path) -> None:
    """Lengths in metres, no weight."""
    details = _read(tmp_path, ".gco", CURA.replace("\n", "\r\n").encode())
    (plate,) = details.plates
    assert (details.slicer, details.printer, details.layer_height) == (
        "Cura 5.10.0",
        "Ultimaker S3",
        0.12,
    )
    assert (plate.seconds, plate.grams, plate.layers) == (6666, None, 250)
    assert [filament.metres for filament in plate.filaments] == [1.5, 0.2]


def test_the_end_of_a_long_gcode_is_read_too(tmp_path: Path) -> None:
    """PrusaSlicer says everything there."""
    end = "\n; filament used [g] = 12.5\n; estimated printing time (normal mode) = 1d 2h 0m 1s\n"
    details = _read(tmp_path, ".gcode", b"G1 X1\n" * 1_500_000 + end.encode())
    assert (details.plates[0].grams, details.plates[0].seconds) == (12.5, 93601)


def test_the_largest_thumbnail_is_kept(tmp_path: Path) -> None:
    """Written again: only its pixels are left."""
    import base64  # noqa: PLC0415

    text = ""
    for size in ((48, 48), (300, 300)):
        code = base64.b64encode(png(size)).decode()
        lines = "\n".join(f"; {code[at : at + 78]}" for at in range(0, len(code), 78))
        text += f"; thumbnail begin {size[0]}x{size[1]} {len(code)}\n{lines}\n; thumbnail end\n"
    details = _read(tmp_path, ".gcode", text.encode())
    assert details.plates[0].picture
    with Image.open(tmp_path / "plate_1.webp") as picture:
        # Larger than it was, up to what is useful.
        assert (picture.size, picture.format) == ((800, 800), "WEBP")
    broken = _read(tmp_path, ".gcode", b"; thumbnail begin 9x9 4\n; AAA\n; thumbnail end\n")
    assert not broken.plates[0].picture


def test_binary_gcode(tmp_path: Path) -> None:
    """The blocks of PrusaSlicer, plain or packed."""

    def block(kind: int, parameters: bytes, data: bytes, packed: bool = False) -> bytes:
        size = struct.pack("<I", len(data))
        if packed:
            data = zlib.compress(data)
            size += struct.pack("<I", len(data))
        return struct.pack("<HH", kind, packed) + size + parameters + data + b"crc!"

    encoding = b"\0\0"
    content = (
        struct.pack("<4sIH", b"GCDE", 1, 1)
        + block(0, encoding, b"Producer=PrusaSlicer 2.9.4")
        + block(3, encoding, b"printer_model=MK4S\nfilament_type=PETG\nnozzle_diameter=0.6")
        + block(5, struct.pack("<HHH", 0, 300, 300), png())
        + block(4, encoding, b"filament used [g]=20.1\nestimated printing time (normal mode)=36m")
        + block(2, encoding, b"layer_height=0.3\nfilament_colour=#112233", packed=True)
        + block(1, encoding, b"G28")
    )
    details = _read(tmp_path, ".bgcode", content)
    (plate,) = details.plates
    assert (details.slicer, details.printer) == ("PrusaSlicer 2.9.4", "MK4S")
    assert (plate.seconds, plate.grams, plate.picture) == (2160, 20.1, True)
    assert (details.layer_height, plate.filaments[0].color) == (0.3, "#112233")


MODEL = """<?xml version="1.0" encoding="UTF-8"?>
<model unit="millimeter" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">
 <metadata name="Application">BambuStudio-02.09.02.65</metadata>
 <metadata name="Designer">Somebody</metadata>
 <metadata name="DesignerUserId">1234567890</metadata>
 <metadata name="CreationDate">2026-12-21</metadata>
 <metadata name="Title"></metadata>
 <resources><object id="1"/>"""
PARTS = """<?xml version="1.0" encoding="UTF-8"?>
<config>
  <object id="2">
    <metadata key="name" value="arm.stl"/>
    <part id="1" subtype="normal_part">
      <metadata key="name" value="arm.stl"/>
      <metadata key="source_file" value="C:\\Users\\somebody\\arm.stl"/>
    </part>
  </object>
  <plate>
    <metadata key="plater_id" value="1"/>
    <metadata key="plater_name" value="Arms"/>
    <model_instance><metadata key="object_id" value="2"/></model_instance>
  </plate>
  <plate>
    <metadata key="plater_id" value="2"/>
    <metadata key="plater_name" value=""/>
  </plate>
  <assemble><assemble_item object_id="2"/></assemble>
</config>"""
SLICED = """<?xml version="1.0" encoding="UTF-8"?>
<config>
  <header><header_item key="X-BBL-Client-Type" value="slicer"/></header>
  <plate>
    <metadata key="index" value="1"/>
    <metadata key="printer_model_id" value="N1"/>
    <metadata key="prediction" value="9360"/>
    <metadata key="weight" value="41.20"/>
    <object identify_id="93" name="arm.stl" skipped="false" />
    <object identify_id="94" name="spare.stl" skipped="true" />
    <filament id="1" type="PETG" color="#F0B010" used_m="13.80" used_g="41.20" />
  </plate>
</config>"""


def _bambu(**changes: bytes | None) -> bytes:
    settings = {
        "printer_model": "Bambu Lab A1 mini",
        "nozzle_diameter": ["0.4"],
        "layer_height": "0.2",
    }
    entries: dict[str, bytes | None] = {
        "3D/3dmodel.model": MODEL.encode(),
        "Metadata/project_settings.config": json.dumps(settings).encode(),
        "Metadata/model_settings.config": PARTS.encode(),
        "Metadata/slice_info.config": SLICED.encode(),
        "Metadata/plate_1.png": png(),
        **changes,
    }
    return archive(**{name: data for name, data in entries.items() if data is not None})


def test_a_sliced_bambu_studio_project(tmp_path: Path) -> None:
    """Every plate, with its time, its weight and its picture."""
    details = _read(tmp_path, ".gcode.3mf", _bambu())
    assert (details.slicer, details.printer) == ("BambuStudio 02.09.02.65", "Bambu Lab A1 mini")
    assert (details.nozzle, details.layer_height) == (0.4, 0.2)
    first, second = details.plates
    assert (first.number, first.name, first.objects) == (1, "Arms", ["arm.stl"])
    assert (first.seconds, first.grams, first.picture) == (9360, 41.2, True)
    assert (first.filaments[0].type, first.filaments[0].color) == ("PETG", "#f0b010")
    assert (second.number, second.seconds, second.picture) == (2, None, False)


def test_a_project_tells_what_it_says_about_people(tmp_path: Path) -> None:
    """The folder of a computer often holds a name."""
    details = _read(tmp_path, ".3mf", _bambu())
    assert details.personal == [
        Personal.ACCOUNT,
        Personal.AUTHOR,
        Personal.DATES,
        Personal.PATHS,
    ]


def test_a_project_that_is_not_sliced(tmp_path: Path) -> None:
    """Its plates are known, not their time."""
    details = _read(tmp_path, ".3mf", _bambu(**{"Metadata/slice_info.config": None}))
    assert [plate.name for plate in details.plates] == ["Arms", ""]
    assert (details.plates[0].objects, details.plates[0].seconds) == (["arm.stl"], None)


def test_a_plain_3mf(tmp_path: Path) -> None:
    """From a CAD program: at most a picture."""
    details = _read(tmp_path, ".3mf", archive(**{"Metadata/thumbnail.png": png()}))
    assert (details.slicer, len(details.plates), details.plates[0].picture) == (None, 1, True)
    assert _read(tmp_path, ".3mf", archive(a=b"")) == Details()


MODEL_PHOTO = "Auxiliaries/Model Pictures/8820_1426_n"
PROFILE_PHOTO = "Auxiliaries/Profile Pictures/8820_1426_n"


def _sizes(folder: Path) -> list[tuple[int, int]]:
    """Of the photos that were kept, in their order."""
    found = sorted(folder.glob("photo_*.jpg"), key=lambda path: int(path.stem[6:]))
    sizes: list[tuple[int, int]] = []
    for path in found:
        with Image.open(path) as photo:
            sizes.append(photo.size)
    return sizes


def test_the_photos_that_come_with_a_model(tmp_path: Path) -> None:
    """Its cover once, then those of the model, then those of the profile that are not the same."""
    portrait = picture((60, 80), "WEBP")
    details = _read(
        tmp_path,
        ".3mf",
        _bambu(
            **{
                f"{PROFILE_PHOTO}.webp": portrait,
                f"{PROFILE_PHOTO}_2.png": picture((50, 50), "PNG"),
                f"{MODEL_PHOTO}.webp": portrait,
                f"{MODEL_PHOTO}.JPG": picture((2000, 1000)),
                "Auxiliaries/Assembly Guide/guide.pdf": b"%PDF",
                "Auxiliaries/Model Pictures/notes.txt": b"words",
                "Auxiliaries/.thumbnails/thumbnail_3mf.png": png((24, 18)),
                "Auxiliaries/.thumbnails/thumbnail_middle.png": png((68, 51)),
            }
        ),
    )
    assert details.photos == 4
    assert _sizes(tmp_path) == [(68, 51), (60, 80), (1600, 800), (50, 50)]
    assert "8820" not in details.model_dump_json()


def test_a_photo_of_a_model_does_not_say_where_it_was_taken(tmp_path: Path) -> None:
    """The same rule as for the others."""
    exif = Image.Exif()
    exif[ExifTags.Base.Make] = "PhoneMaker"
    exif[ExifTags.Base.Orientation] = 6
    _read(tmp_path, ".3mf", _bambu(**{f"{MODEL_PHOTO}.jpg": picture((80, 40), exif=exif)}))
    assert _sizes(tmp_path) == [(40, 80)]
    assert b"PhoneMaker" not in (tmp_path / "photo_1.jpg").read_bytes()


def test_a_photo_that_cannot_be_read_is_left_out(tmp_path: Path) -> None:
    """The others stay, and so does everything that the file says of the print."""
    damaged, good = b"a photo that lost a few points", picture((30, 20))
    content = _bambu(
        **{f"{MODEL_PHOTO}_1.jpg": damaged, f"{MODEL_PHOTO}_2.jpg": good[:200]}
        | {f"{MODEL_PHOTO}_3.jpg": good}
    )
    details = _read(tmp_path, ".gcode.3mf", content.replace(damaged, damaged.upper()))
    assert (details.photos, _sizes(tmp_path)) == (1, [(30, 20)])
    assert details.plates[0].seconds == 9360


def test_a_file_full_of_photos_gives_the_first_ones(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Neither more than a page can show, nor longer than someone waits."""
    many = {f"{MODEL_PHOTO}_{number}.jpg": picture((number, 9)) for number in range(1, 31)}
    assert _read(tmp_path, ".3mf", _bambu(**many)).photos == MOST_PHOTOS
    monkeypatch.setattr("slicebook.metadata.__main__._PATIENCE", -1)
    details = _read(tmp_path, ".3mf", _bambu(**many))
    assert (details.photos, len(details.plates)) == (0, 2)


@pytest.mark.parametrize(
    "wrong",
    [
        {"Metadata/slice_info.config": b"<!DOCTYPE a [<!ENTITY b 'c'>]><config>&b;</config>"},
        {"Metadata/slice_info.config": b" " * (65 * 1024 * 1024)},
        {"Metadata/project_settings.config": b"not json"},
    ],
)
def test_traps_are_refused(tmp_path: Path, wrong: dict[str, bytes]) -> None:
    """In a process of its own, so nothing else suffers."""
    with pytest.raises(ValueError, match=r"refused|too large|Expecting"):
        _read(tmp_path, ".3mf", _bambu(**wrong))


@pytest.mark.parametrize("content", [b"not a picture", png()[:400], b""])
def test_a_plate_without_a_good_picture_is_still_read(tmp_path: Path, content: bytes) -> None:
    """The time and the filament matter more."""
    details = _read(tmp_path, ".gcode.3mf", _bambu(**{"Metadata/plate_1.png": content}))
    assert (details.plates[0].picture, details.plates[0].seconds is not None) == (False, True)
    assert not list(tmp_path.glob("*.webp"))


def test_only_what_is_drawn_is_kept_of_a_picture(tmp_path: Path) -> None:
    """Slicers draw the whole plate, and a small object is lost in it."""

    def kept(size: tuple[int, int], box: tuple[int, int, int, int] | None) -> tuple[int, int]:
        drawn = Image.new("RGBA", size)
        if box:
            drawn.paste((240, 176, 16, 255), box)
        content = io.BytesIO()
        drawn.save(content, "PNG")
        _read(tmp_path, ".gcode.3mf", _bambu(**{"Metadata/plate_1.png": content.getvalue()}))
        with Image.open(tmp_path / "plate_1.webp") as picture:
            corner = picture.convert("RGBA").getpixel((picture.width // 2, picture.height // 2))
            assert isinstance(corner, tuple)
            assert corner[3] == (255 if box else 0)
            return picture.size

    # Never more than three times as large, nor more than 800 pixels.
    assert kept((300, 300), (43, 72, 143, 122)) == (300, 150)
    assert kept((512, 512), (6, 56, 506, 306)) == (800, 400)
    assert kept((2000, 1000), (0, 0, 1600, 800)) == (800, 400)
    assert kept((300, 300), (10, 10, 11, 200)) == (3, 570)
    assert kept((100, 100), None) == (300, 300)


def test_a_huge_picture_is_left_out(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Before its points are read."""
    monkeypatch.setattr("slicebook.metadata.__main__._MAX_PIXELS", 1000)
    details = _read(tmp_path, ".gcode.3mf", _bambu(**{"Metadata/plate_1.png": png()}))
    assert details.plates[0].picture is False


def test_a_binary_block_in_an_unknown_form_is_skipped(tmp_path: Path) -> None:
    """The others are read. One that announces too much is a trap."""

    def block(kind: int, compression: int, data: bytes, size: int | None = None) -> bytes:
        said = len(data) if size is None else size
        head = struct.pack("<HHI", kind, compression, said)
        packed = b"" if compression == 0 else struct.pack("<I", said)
        return head + packed + b"\0\0" + data

    start = struct.pack("<4sIH", b"GCDE", 1, 0)
    plain = block(3, 0, b"printer_model=MK4S\n")
    details = _read(tmp_path, ".bgcode", start + block(3, 2, b"heatshrink") + plain)
    assert details.printer == "MK4S"
    # A file cut in the middle, without any movement.
    assert _read(tmp_path, ".bgcode", start).plates[0].seconds is None
    with pytest.raises(ValueError, match="too large"):
        _read(tmp_path, ".bgcode", start + block(3, 0, b"", 2**31))
