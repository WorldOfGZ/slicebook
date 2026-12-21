"""3MF of Bambu Studio, OrcaSlicer and their relatives, and what others share with them.

The names come from src/libslic3r/Format/bbs_3mf.cpp, in both slicers.
"""

import json
import re
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from typing import Any
from xml.parsers import expat
from zipfile import ZipFile

from slicebook.metadata import values
from slicebook.metadata.details import Details, Filament, Personal, Plate
from slicebook.metadata.gcode import Pictures

_MODEL = "3D/3dmodel.model"
_PROJECT = "Metadata/project_settings.config"
_PARTS = "Metadata/model_settings.config"
_SLICED = "Metadata/slice_info.config"
_PICTURE = re.compile(r"Metadata/plate_(\d+)\.png")
_OTHER_PICTURES = ("Metadata/thumbnail.png", "Thumbnails/thumbnail.png")
# An archive can hold a file that fills the memory once unpacked.
_LIMIT = 64 * 1024 * 1024

_PERSONAL = {
    "Designer": Personal.AUTHOR,
    "DesignerUserId": Personal.ACCOUNT,
    "ProfileUserId": Personal.ACCOUNT,
    "ProfileUserName": Personal.ACCOUNT,
    "CreationDate": Personal.DATES,
    "ModificationDate": Personal.DATES,
}

type Attributes = dict[str, str]
type OnStart = Callable[[str, Attributes], None]


class _Enough(Exception):
    """The rest of the document does not matter."""


def read(path: Path) -> tuple[Details, Pictures]:
    """Read the plates, sliced or not."""
    with ZipFile(path) as archive:
        names = set(archive.namelist())
        details = _project(json.loads(_take(archive, _PROJECT))) if _PROJECT in names else Details()
        personal = _read_model(archive, details) if _MODEL in names else set()
        if _PARTS in names:
            personal |= _read_parts(archive, details)
        if _SLICED in names:
            _read_slices(archive, details)
        pictures = _pictures(archive, names)
    if pictures and not details.plates:
        details.plates = [Plate(number=number) for number in sorted(pictures)]
    for plate in details.plates:
        plate.picture = plate.number in pictures
    details.plates.sort(key=lambda plate: plate.number)
    details.personal = sorted(personal)
    return details, pictures


def _take(archive: ZipFile, name: str) -> bytes:
    with archive.open(name) as file:
        content = file.read(_LIMIT + 1)
    if len(content) > _LIMIT:
        raise ValueError("too large once unpacked")
    return content


def _parse(content: bytes, on_start: OnStart, on_text: Callable[[str], None] | None = None) -> None:
    """Read XML without entities, which can make a small document explode."""
    parser = expat.ParserCreate()
    parser.StartElementHandler = on_start
    if on_text:
        parser.CharacterDataHandler = on_text

    def refuse(*_declaration: object) -> None:
        raise ValueError("entities are refused")

    parser.EntityDeclHandler = refuse
    try:
        parser.Parse(content, True)
    except _Enough:
        return


def _project(settings: dict[str, Any]) -> Details:
    return Details(
        printer=values.words(settings.get("printer_model", "")),
        nozzle=values.number(settings.get("nozzle_diameter", "")),
        layer_height=values.number(settings.get("layer_height", "")),
    )


def _read_model(archive: ZipFile, details: Details) -> set[Personal]:
    """The heading of the model. The geometry after it is for the browser."""
    texts: dict[str, str] = {}
    current = ""

    def start(tag: str, attributes: Attributes) -> None:
        nonlocal current
        if tag == "resources":
            raise _Enough
        current = attributes.get("name", "") if tag == "metadata" else ""

    def text(characters: str) -> None:
        if current:
            texts[current] = texts.get(current, "") + characters

    with archive.open(_MODEL) as file:
        # Long before the end of a large model.
        heading = file.read(1024 * 1024)
    # It may be cut in the middle, if there was no geometry until there.
    with suppress(expat.ExpatError):
        _parse(heading, start, text)
    details.slicer = values.words(texts.get("Application", ""))
    return {kind for name, kind in _PERSONAL.items() if texts.get(name, "").strip()}


def _read_parts(archive: ZipFile, details: Details) -> set[Personal]:
    """The plates and what stands on them."""
    objects: dict[str, str] = {}
    personal: set[Personal] = set()
    inside, current = "", ""

    def start(tag: str, attributes: Attributes) -> None:
        nonlocal inside, current
        if tag in {"object", "part", "plate"}:
            inside = tag
            if tag == "object":
                current = attributes.get("id", "")
            elif tag == "plate":
                details.plates.append(Plate(number=len(details.plates) + 1))
        elif tag == "assemble":
            raise _Enough
        elif tag == "metadata":
            key, value = attributes.get("key", ""), attributes.get("value", "")
            if inside == "object" and key == "name":
                objects[current] = value
            elif key == "source_file" and re.search(r"[/\\]", value):
                personal.add(Personal.PATHS)
            elif inside == "plate":
                _describe_plate(details.plates[-1], key, value, objects)

    _parse(_take(archive, _PARTS), start)
    return personal


def _describe_plate(plate: Plate, key: str, value: str, objects: dict[str, str]) -> None:
    if key == "plater_id" and value.isdigit():
        plate.number = int(value)
    elif key == "plater_name":
        plate.name = values.words(value) or ""
    elif key == "object_id" and value in objects:
        plate.objects.append(values.words(objects[value]) or "")


def _read_slices(archive: ZipFile, details: Details) -> None:
    """Times and weights, once sliced."""
    known = {plate.number: plate for plate in details.plates}
    plate = Plate(number=0)

    def start(tag: str, attributes: Attributes) -> None:
        nonlocal plate
        if tag == "plate":
            plate = Plate(number=0)
        elif tag == "metadata":
            key, value = attributes.get("key", ""), attributes.get("value", "")
            if key == "index" and value.isdigit():
                plate = known.setdefault(int(value), Plate(number=int(value)))
                plate.objects = []
            elif key == "prediction":
                plate.seconds = int(values.number(value) or 0) or None
            elif key == "weight":
                plate.grams = values.number(value)
        elif tag == "object" and attributes.get("skipped") != "true":
            plate.objects.append(values.words(attributes.get("name", "")) or "")
        elif tag == "filament":
            plate.filaments.append(
                Filament(
                    type=values.words(attributes.get("type", "")),
                    color=values.color(attributes.get("color", "")),
                    grams=values.number(attributes.get("used_g", "")),
                    metres=values.number(attributes.get("used_m", "")),
                )
            )

    _parse(_take(archive, _SLICED), start)
    details.plates = list(known.values())


def _pictures(archive: ZipFile, names: set[str]) -> Pictures:
    found = {
        int(match[1]): _take(archive, match[0])
        for name in names
        if (match := _PICTURE.fullmatch(name))
    }
    if not found:
        for name in _OTHER_PICTURES:
            if name in names:
                return {1: _take(archive, name)}
    return found
