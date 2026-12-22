"""What files of CAD programs say. Made here, as SolidWorks 2023 and FreeCAD write theirs."""

import struct
import zlib
from pathlib import Path
from zipfile import BadZipFile

import pytest
from library import archive
from metadata.test_readers import _read, png

from slicebook.metadata import solidworks
from slicebook.metadata.__main__ import main
from slicebook.metadata.details import Details, Personal

MODELS = """<?xml version="1.0" encoding="UTF-8"?>
<swSolidWorks xmlns="http://www.solidworks.com/sw2003/schema" swVersion="16000"><swHeader>
<swFile id="3" swPath="C:\\Users\\Someone\\Desktop\\mat.SLDPRT"/></swHeader><swModelList>
<swModel id="2" swConfigurationName="Runway 05" swConfigurationId="3"/>
<swModel id="5" swConfigurationName="Runway 09" swConfigurationId="13"/></swModelList>
</swSolidWorks>"""
MATERIALS = """<?xml version="1.0"?><mstns:materials xmlns:mstns="http://www.solidworks.com/x">
<classification name="Rubber"><material name="solidworks materials|POLYURETHANE (11671)" matid="2"/>
</classification></mstns:materials>"""
CORE = """<?xml version="1.0"?><cp:coreProperties xmlns:cp="a" xmlns:dc="b" xmlns:dcterms="c">
<dc:creator>{author}</dc:creator><cp:lastModifiedBy>{author}</cp:lastModifiedBy>
<dcterms:created>{date}</dcterms:created></cp:coreProperties>"""
PROPERTIES = """<?xml version="1.0"?><ConfigProperties xmlns="a" xmlns:vt="b"><propertySection>
<property name="Weight" pid="3"><vt:lpstr>498.74</vt:lpstr><FPVals><vt:lpstr>&lt;$5$0.49874$&gt;
</vt:lpstr></FPVals></property><property name="" pid="16777219"><vt:lpstr>"{formula}"</vt:lpstr>
</property></propertySection></ConfigProperties>"""


def _stream(name: str, content: bytes, turn: int = 4, checksum: int | None = None) -> bytes:
    """One stream: the header of a ZIP but its signature, and a name whose bits are turned."""
    packer = zlib.compressobj(wbits=-zlib.MAX_WBITS)
    packed = packer.compress(content) + packer.flush()
    called = bytes((byte >> turn | byte << (8 - turn)) & 0xFF for byte in name.encode())
    given = zlib.crc32(content) if checksum is None else checksum
    sizes = (given, len(packed), len(content), len(called))
    return (
        b"\x14\0\x06\0\x08\0" + b"\x64\xb9\x32\xb6" + struct.pack("<4I", *sizes) + called + packed
    )


def part(
    changed: dict[str, bytes] | None = None,
    *,
    turn: int = 4,
    formula: str = "SW-Mass@@Runway 09@mat.SLDPRT",
) -> bytes:
    """A part with two variants. The names of the streams are short here."""
    core = CORE.format(author="Someone", date="2026-10-31T13:37:00Z")
    streams = {
        "swXmlContents/Features": MODELS.encode(),
        "swXmlContents/MATERIALTREE": MATERIALS.encode("utf-16"),
        "docProps/core.xml": core.encode(),
        "docProps/Config-13-Properties.xml": PROPERTIES.format(formula=formula).encode(),
        "docProps/Config-3-Properties.xml": b"<of/>",
        "Contents/Config-13-Partition": b"geometry" * 100,
        "Contents/DisplayLists": b"unknown" * 100,
        "PreviewPNG": b"\0\0\0\0" + png((640, 480)),
    } | (changed or {})
    body = b"".join(b"\0" * 7 + _stream(name, held, turn) for name, held in streams.items() if held)
    return b"\xbb\x19\xdb\x36" + body


def test_a_part_of_solidworks(tmp_path: Path) -> None:
    """Its preview is a picture like the one of a plate, about which nothing else is known."""
    details = _read(tmp_path, ".sldprt", part())
    assert (details.program, details.material) == ("SolidWorks 2023", "POLYURETHANE (11671)")
    assert (details.mass, details.variant) == (498.74, "Runway 09")
    assert details.variants == ["Runway 05", "Runway 09"]
    assert details.personal == [Personal.AUTHOR, Personal.DATES, Personal.PATHS]
    (preview,) = details.plates
    assert (preview.number, preview.picture, preview.seconds) == (1, True, None)
    assert (tmp_path / "plate_1.webp").read_bytes()[8:12] == b"WEBP"


@pytest.mark.parametrize("turn", range(8))
def test_names_are_read_however_they_are_turned(tmp_path: Path, turn: int) -> None:
    """It changes from one file to another."""
    assert _read(tmp_path, ".sldasm", part(turn=turn)).program == "SolidWorks 2023"


@pytest.mark.parametrize(
    ("formula", "mass"),
    [("SW-Masse@@A@b.SLDPRT", 498.74), ("SW-Massa@@A@b", 498.74), ("SW-Volume@@A@b", None)],
)
def test_the_mass_has_another_name_in_each_language(
    tmp_path: Path, formula: str, mass: float | None
) -> None:
    """And another property may be the volume."""
    assert _read(tmp_path, ".sldprt", part(formula=formula)).mass == mass


def test_a_file_that_says_little(tmp_path: Path) -> None:
    """One variant is no choice, two that are kept ready tell nothing, and a wrong copy is left."""
    one = MODELS.replace('swConfigurationName="Runway 05"', "")
    details = _read(tmp_path, ".sldprt", part({"swXmlContents/Features": one.encode()}))
    assert (details.variant, details.variants, details.mass) == (None, [], 498.74)
    both = part({"Contents/Config-3-Partition": b"geometry"})
    details = _read(tmp_path, ".sldprt", both)
    assert (details.variant, details.mass, len(details.variants)) == (None, None, 2)
    nobody = CORE.format(author=" ", date="").encode()
    elsewhere = MODELS.replace("C:\\Users\\Someone\\Desktop\\", "D:\\Parts\\").encode()
    quiet = {"docProps/core.xml": nobody, "swXmlContents/Features": elsewhere}
    assert _read(tmp_path, ".sldprt", part(quiet)).personal == []
    wrong = b"head" + _stream("PreviewPNG", b"\0" + png(), checksum=1)
    assert _read(tmp_path, ".sldprt", wrong).plates == []
    assert _read(tmp_path, ".slddrw", b"nothing at all") == Details(program="SolidWorks")


def test_a_file_from_before_2015(tmp_path: Path) -> None:
    """It holds its preview as it is, somewhere."""
    details = _read(tmp_path, ".sldprt", b"\xd0\xcf\x11\xe0" + b"\0" * 5000 + png() + b"\0" * 900)
    assert (details.program, details.plates[0].picture) == ("SolidWorks", True)


def test_a_stream_is_found_between_two_blocks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A large file is read piece after piece, wherever the cut falls."""
    whole = _read(tmp_path, ".sldprt", part())
    for size in (61, 64, 1000):
        monkeypatch.setattr(solidworks, "_BLOCK", size)
        assert _read(tmp_path, ".sldprt", part()) == whole
    monkeypatch.setattr(solidworks, "_BLOCK", 37)
    assert _read(tmp_path, ".sldprt", b"\xd0\xcf" * 50 + png()).plates


def test_traps_in_a_part_are_left_or_refused(tmp_path: Path) -> None:
    """A size that is not the right one, a name that is too long, and entities."""
    header = b"\x14\0\x06\0\x08\0" + b"\0" * 4
    for sizes in ((0, 10, 2**31, 10), (0, 2**31, 10, 10), (0, 10, 10, 5000), (0, 10, 10, 0)):
        trap = header + struct.pack("<4I", *sizes) + b"x" * 100
        assert _read(tmp_path, ".sldprt", trap * 3 + part()).program == "SolidWorks 2023"
    # Cut in the middle of a header, then of a stream.
    assert _read(tmp_path, ".sldprt", header).plates == []
    assert _read(tmp_path, ".sldprt", part()[:200]).plates == []
    entity = b"<!DOCTYPE a [<!ENTITY b 'c'>]><swSolidWorks>&b;</swSolidWorks>"
    with pytest.raises(ValueError, match="refused"):
        _read(tmp_path, ".sldprt", part({"swXmlContents/Features": entity}))


FREECAD = """<?xml version='1.0' encoding='utf-8'?>
<Document SchemaVersion="4" ProgramVersion="{version}" FileVersion="1"><Properties Count="3">
<Property name="CreatedBy" type="App::PropertyString"><String value="{author}"/></Property>
<Property name="CreationDate"><String value="{date}"/></Property>
<Property name="Label"><String value="Gear"/></Property></Properties>
<Objects Count="1"/><Property name="LastModifiedBy"><String value="Not of the document"/></Property>
</Document>"""


def test_a_document_of_freecad(tmp_path: Path) -> None:
    """With the preview that people can switch off in its preferences."""
    known = FREECAD.format(version="0.20R29410 (Git)", author="John", date="2023-01-07T13:04:03Z")
    entries = {"Document.xml": known.encode(), "thumbnails/Thumbnail.png": png()}
    details = _read(tmp_path, ".fcstd", archive(**entries))
    assert (details.program, details.plates[0].picture) == ("FreeCAD 0.20", True)
    assert details.personal == [Personal.AUTHOR, Personal.DATES]
    bare = FREECAD.format(version="", author="", date="").encode()
    assert _read(tmp_path, ".fcstd", archive(**{"Document.xml": bare})) == Details(
        program="FreeCAD"
    )
    assert _read(tmp_path, ".fcstd", archive(a=b"")) == Details(program="FreeCAD")
    with pytest.raises(BadZipFile):
        main(Path(__file__), ".fcstd", tmp_path)
