"""Documents of FreeCAD, which are ZIPs: https://wiki.freecad.org/File_Format_FCStd."""

import re
from contextlib import suppress
from pathlib import Path
from zipfile import ZipFile

from slicebook.metadata.details import Details, Personal, Plate
from slicebook.metadata.gcode import Pictures
from slicebook.metadata.threemf import take
from slicebook.metadata.xml import Attributes, Broken, Enough, parse

_DOCUMENT = "Document.xml"
_PREVIEW = "thumbnails/Thumbnail.png"
_PERSONAL = {
    "Company": Personal.AUTHOR,
    "CreatedBy": Personal.AUTHOR,
    "LastModifiedBy": Personal.AUTHOR,
    "CreationDate": Personal.DATES,
    "LastModifiedDate": Personal.DATES,
}


def read(path: Path) -> tuple[Details, Pictures]:
    """Read the preview, if it was saved, and what comes before the objects."""
    details = Details(program="FreeCAD")
    with ZipFile(path) as archive:
        names = set(archive.namelist())
        if _DOCUMENT in names:
            _read_document(take(archive, _DOCUMENT), details)
        preview = take(archive, _PREVIEW) if _PREVIEW in names else b""
    if not preview:
        return details, {}
    details.plates = [Plate(number=1, picture=True)]
    return details, {1: preview}


def _read_document(content: bytes, details: Details) -> None:
    personal: set[Personal] = set()
    last = [""]

    def start(name: str, known: Attributes) -> None:
        if name == "Document":
            # "0.20R29410 (Git)"
            if version := re.match(r"\d+\.\d+", known.get("ProgramVersion", "")):
                details.program = f"FreeCAD {version[0]}"
        elif name == "Objects":
            raise Enough
        elif name == "Property":
            last[0] = known.get("name", "")
        elif name == "String" and known.get("value", "").strip() and last[0] in _PERSONAL:
            personal.add(_PERSONAL[last[0]])

    with suppress(Broken):
        parse(content, start)
    details.personal = sorted(personal)
