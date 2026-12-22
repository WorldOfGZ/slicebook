"""Parts, assemblies and drawings of SolidWorks: their preview, and what they say of themselves.

The format is not documented. Since 2015, a file is a list of streams with the header of a ZIP but
its signature: a size, a checksum, then a name whose bits are turned. Only those that are known are
unpacked, and only when their checksum agrees. A file that says nothing is not a failure.
"""

import re
import zlib
from collections.abc import Callable, Iterator
from contextlib import suppress
from pathlib import Path
from struct import Struct
from typing import BinaryIO

from slicebook.metadata import values
from slicebook.metadata.details import Details, Personal, Plate
from slicebook.metadata.gcode import Pictures
from slicebook.metadata.xml import Attributes, Broken, OnStart, parse

# Version, flags and method of a ZIP: what always comes first.
_MARK = bytes.fromhex("140006000800")
# Then the date, which is not used, the checksum, both sizes, and the length of the name.
_HEADER = Struct("<6s4xIIII")
_LONGEST_NAME = 200
_LIMIT = 32 * 1024 * 1024
_BLOCK = 4 * 1024 * 1024
_PNG = b"\x89PNG\r\n\x1a\n"

_PREVIEW = "PreviewPNG"
_MODELS = "swXmlContents/Features"
_MATERIALS = "swXmlContents/MATERIALTREE"
_CORE = "docProps/core.xml"
_PROPERTIES = re.compile(r"docProps/Config-(\d+)-Properties\.xml")
# The geometry of the variant that was saved last.
_SAVED = re.compile(r"Contents/Config-(\d+)-Partition")
_KNOWN = {_PREVIEW, _MODELS, _MATERIALS, _CORE}

# "16000" is SolidWorks 2023.
_FIRST_YEAR = 2007
_THOUSAND = 1000
# "SW-Mass@@Default@Part.SLDPRT", whatever the language: Masse, Massa, Masa.
_MASS = re.compile(r'"?SW-Mas')
_IN_KILOGRAMS = re.compile(r"\$\d+\$(\d+(?:\.\d+)?(?:e-?\d+)?)")
# A formula has the number of the property it is the formula of, plus this one.
_FORMULA = 0x1000000
_USER = re.compile(r"[\\/](?:Users|home|Documents and Settings)[\\/]", re.IGNORECASE)
_MOST_VARIANTS = 200


def read(path: Path) -> tuple[Details, Pictures]:
    """Read what is known, and leave the rest."""
    with path.open("rb") as file:
        streams = dict(_streams(file))
        preview = _picture(streams.get(_PREVIEW, b"")) if streams else _any_picture(file)
    details = Details(program="SolidWorks")
    personal: set[Personal] = set()
    names = _read_models(streams.get(_MODELS, b""), details, personal)
    details.variants = list(names.values())[:_MOST_VARIANTS] if len(names) > 1 else []
    # Several when more than one is kept ready: nothing then says which one was on screen.
    saved = [found[1] for name in streams if (found := _SAVED.fullmatch(name))]
    if len(saved) == 1:
        details.variant = names.get(saved[0]) if details.variants else None
        details.mass = _mass(streams.get(f"docProps/Config-{saved[0]}-Properties.xml", b""))
    details.material = _material(streams.get(_MATERIALS, b""))
    _read_people(streams.get(_CORE, b""), personal)
    details.personal = sorted(personal)
    if not preview:
        return details, {}
    details.plates = [Plate(number=1, picture=True)]
    return details, {1: preview}


def _streams(file: BinaryIO) -> Iterator[tuple[str, bytes]]:
    """The streams that are known, by name. Their place is not written anywhere: look for it."""
    before, start = b"", 0
    while block := file.read(_BLOCK):
        whole = before + block
        at = whole.find(_MARK)
        while at >= 0:
            resume = file.tell()
            found = _stream(file, start - len(before) + at)
            file.seek(resume)
            if found:
                yield found
            at = whole.find(_MARK, at + 1)
        start += len(block)
        # A mark may be cut in two.
        before = whole[-len(_MARK) + 1 :]


def _stream(file: BinaryIO, at: int) -> tuple[str, bytes] | None:
    file.seek(at)
    header = file.read(_HEADER.size)
    if len(header) < _HEADER.size:
        return None
    _mark, checksum, packed, size, length = _HEADER.unpack(header)
    if not 0 < length <= _LONGEST_NAME or max(packed, size) > _LIMIT:
        return None
    name = _name(file.read(length))
    if name is None:
        return None
    if _SAVED.fullmatch(name):
        # Being there is all that matters, and it is large.
        return name, b""
    with suppress(zlib.error):
        content = zlib.decompressobj(-zlib.MAX_WBITS).decompress(file.read(packed), size + 1)
        if len(content) == size and zlib.crc32(content) == checksum:
            return name, content
    return None


def _name(turned: bytes) -> str | None:
    """A known name. The number of bits that it was turned by changes from one file to another."""
    for by in range(8):
        name = bytes((byte << by | byte >> (8 - by)) & 0xFF for byte in turned)
        text = name.decode("latin-1")
        if text in _KNOWN or _PROPERTIES.fullmatch(text) or _SAVED.fullmatch(text):
            return text
    return None


def _picture(content: bytes) -> bytes:
    """A PNG, wherever it starts."""
    start = content.find(_PNG)
    return content[start:] if start >= 0 else b""


def _any_picture(file: BinaryIO) -> bytes:
    """The preview of a file from before 2015, which holds it as it is."""
    file.seek(0)
    before = b""
    while block := file.read(_BLOCK):
        whole = before + block
        if (at := whole.find(_PNG)) >= 0:
            return whole[at:] + file.read(_LIMIT)
        before = whole[-len(_PNG) + 1 :]
    return b""


def _read(content: bytes, on_start: OnStart, on_text: Callable[[str], None] | None = None) -> None:
    """Take what comes before a mistake: some documents have a few bytes too many at the end."""
    with suppress(Broken):
        parse(content, on_start, on_text)


def _read_models(content: bytes, details: Details, personal: set[Personal]) -> dict[str, str]:
    """The variants by number, and the version of the program."""
    names: dict[str, str] = {}

    def start(name: str, known: Attributes) -> None:
        if name == "swSolidWorks":
            version = values.number(known.get("swVersion", "")) or 0
            if version >= _THOUSAND:
                details.program = f"SolidWorks {int(version) // _THOUSAND + _FIRST_YEAR}"
        elif name == "swModel" and (called := values.words(known.get("swConfigurationName", ""))):
            names[known.get("swConfigurationId", "")] = called
        if _USER.search(known.get("swPath", "") + known.get("swName", "")):
            personal.add(Personal.PATHS)

    _read(content, start)
    return names


def _material(content: bytes) -> str | None:
    """The one of the part. Written after the name of its library: "solidworks materials|ABS"."""
    found: list[str] = []

    def start(name: str, known: Attributes) -> None:
        if name == "material" and (called := known.get("name")):
            found.append(called.rpartition("|")[2])

    _read(content, start)
    return values.words(found[0]) if len(set(found)) == 1 else None


def _mass(content: bytes) -> float | None:
    """The mass, when someone put it among the properties of the part. In kilograms inside."""
    texts: dict[int, str] = {}
    number = [0]

    def start(name: str, known: Attributes) -> None:
        if name == "property":
            number[0] = int(values.number(known.get("pid", "")) or 0)

    def text(piece: str) -> None:
        texts[number[0]] = texts.get(number[0], "") + piece

    _read(content, start, text)
    for one, formula in texts.items():
        if one > _FORMULA and _MASS.match(formula.strip()):
            found = _IN_KILOGRAMS.search(texts.get(one - _FORMULA, ""))
            return round(float(found[1]) * 1000, 3) or None if found else None
    return None


def _read_people(content: bytes, personal: set[Personal]) -> None:
    name = [""]

    def start(tag: str, _known: Attributes) -> None:
        name[0] = tag.rpartition(":")[2]

    def text(piece: str) -> None:
        if not piece.strip():
            return
        if name[0] in {"creator", "lastModifiedBy"}:
            personal.add(Personal.AUTHOR)
        elif name[0] in {"created", "modified"}:
            personal.add(Personal.DATES)

    _read(content, start, text)
