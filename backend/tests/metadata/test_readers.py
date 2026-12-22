"""What sliced files say. The G-code is a real one, cut; the 3MF follow the code of the slicers."""

import io
import json
import struct
import zlib
from pathlib import Path

import pytest
from library import archive
from PIL import Image

from slicebook.metadata.__main__ import main
from slicebook.metadata.details import Details, Personal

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
        assert (picture.size, picture.format) == ((300, 300), "WEBP")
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
    assert (details.slicer, details.printer) == ("BambuStudio-02.09.02.65", "Bambu Lab A1 mini")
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
