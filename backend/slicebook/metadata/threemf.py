"""3MF of Bambu Studio, OrcaSlicer and their relatives, and what others share with them.

The names come from src/libslic3r/Format/bbs_3mf.cpp, in both slicers, and from 3mf.cpp in
PrusaSlicer.
"""

import json
import re
import zlib
from collections.abc import Iterator
from contextlib import suppress
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from slicebook.metadata import profiles, slicing, values
from slicebook.metadata.details import Details, Filament, Personal, Plate
from slicebook.metadata.gcode import Pictures
from slicebook.metadata.settings import LONGEST_NAME, Settings, lines
from slicebook.metadata.xml import Attributes, Broken, Enough, parse

_MODEL = "3D/3dmodel.model"
_PROJECT = "Metadata/project_settings.config"
_PARTS = "Metadata/model_settings.config"
_PRUSA_PROJECT = "Metadata/Slic3r_PE.config"
_PRUSA_PARTS = "Metadata/Slic3r_PE_model.config"
_SLICED = "Metadata/slice_info.config"
_PICTURE = re.compile(r"Metadata/plate_(\d+)\.png")
_OTHER_PICTURES = ("Metadata/thumbnail.png", "Thumbnails/thumbnail.png")
# Its cover, as sites and slicers cut it. The same in three sizes: the largest first.
_COVERS = [f"Auxiliaries/.thumbnails/thumbnail_{size}.png" for size in ("middle", "3mf", "small")]
# Photos of the object, then of the prints of others.
_ALBUMS = tuple(
    re.compile(rf"Auxiliaries/{album} Pictures/[^/]+\.(?:jpe?g|png|webp)", re.IGNORECASE)
    for album in ("Model", "Profile")
)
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


def read(path: Path) -> tuple[Details, Pictures]:
    """Read the plates, sliced or not."""
    with ZipFile(path) as archive:
        names = set(archive.namelist())
        settings = _settings(archive, names)
        details = _project(settings)
        personal = _read_model(archive, details) if _MODEL in names else set[Personal]()
        if _PARTS in names:
            personal |= _read_parts(archive, details)
        used = _read_slices(archive, details) if _SLICED in names else set[int]()
        details.slicing = slicing.describe(settings, used)
        if details.slicing:
            own = _of_objects(archive, names)
            details.slicing.objects = slicing.objects(settings, own)
        if profiles.personal(settings):
            personal.add(Personal.PROFILES)
        pictures = _pictures(archive, names)
    if pictures and not details.plates:
        details.plates = [Plate(number=number) for number in sorted(pictures)]
    for plate in details.plates:
        plate.picture = plate.number in pictures
    details.plates.sort(key=lambda plate: plate.number)
    details.personal = sorted(personal)
    return details, pictures


def options(path: Path) -> tuple[Settings, list[tuple[str, dict[str, str]]]]:
    """Every setting of a project, then those that some of its objects have for themselves."""
    with ZipFile(path) as archive:
        names = set(archive.namelist())
        return _settings(archive, names), _of_objects(archive, names)


def photos(path: Path) -> Iterator[bytes]:
    """The photos that the author of a model put in the file, one at a time, its cover first.

    Their names are left behind: those of social networks lead to an account.
    """
    with ZipFile(path) as archive:
        entries = {entry.filename: entry for entry in archive.infolist()}
        covers = [name for name in _COVERS if name in entries][:1]
        albums = [name for album in _ALBUMS for name in entries if album.fullmatch(name)]
        seen: set[tuple[int, int]] = set()
        for name in (*covers, *albums):
            # The same photo is often in both albums.
            same = (entries[name].CRC, entries[name].file_size)
            if same in seen:
                continue
            seen.add(same)
            try:
                content = take(archive, name)
            except BadZipFile, EOFError, RuntimeError, ValueError, zlib.error:
                continue
            yield content


def take(archive: ZipFile, name: str) -> bytes:
    """One file of an archive, unless it is there to fill the memory."""
    with archive.open(name) as file:
        content = file.read(_LIMIT + 1)
    if len(content) > _LIMIT:
        raise ValueError("too large once unpacked")
    return content


def _settings(archive: ZipFile, names: set[str]) -> Settings:
    if _PROJECT in names:
        return written(take(archive, _PROJECT))
    if _PRUSA_PROJECT in names:
        return lines(take(archive, _PRUSA_PROJECT).decode(errors="replace").replace("\r\n", "\n"))
    return {}


def written(content: bytes) -> Settings:
    """The settings of a project, with nothing but texts and lists of texts."""
    found = json.loads(content)
    return {
        name: [str(one) for one in value] if isinstance(value, list) else str(value)
        for name, value in found.items()
        if len(name) <= LONGEST_NAME
    }


def _of_objects(archive: ZipFile, names: set[str]) -> list[tuple[str, dict[str, str]]]:
    """What is written about each object, and about each part that has a name of its own."""
    source = next((name for name in (_PARTS, _PRUSA_PARTS) if name in names), None)
    if source is None:
        return []
    found: list[tuple[str, dict[str, str]]] = []

    def start(tag: str, attributes: Attributes) -> None:
        if tag in {"object", "part", "volume"}:
            found.append(("", {}))
        elif tag in {"plate", "assemble"}:
            raise Enough
        elif tag == "metadata" and found:
            key, value = attributes.get("key", ""), attributes.get("value", "")
            if key == "name":
                found[-1] = (values.words(value) or "", found[-1][1])
            else:
                found[-1][1][key] = value

    parse(take(archive, source), start)
    return found


def _project(settings: Settings) -> Details:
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
            raise Enough
        current = attributes.get("name", "") if tag == "metadata" else ""

    def text(characters: str) -> None:
        if current:
            texts[current] = texts.get(current, "") + characters

    with archive.open(_MODEL) as file:
        # Long before the end of a large model.
        heading = file.read(1024 * 1024)
    # It may be cut in the middle, if there was no geometry until there.
    with suppress(Broken):
        parse(heading, start, text)
    # OrcaSlicer pretends to be Bambu Studio there, and gives its own name apart.
    orca = texts.get("OrcaSlicer", "").strip()
    details.slicer = values.program(f"OrcaSlicer {orca}" if orca else texts.get("Application", ""))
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
            raise Enough
        elif tag == "metadata":
            key, value = attributes.get("key", ""), attributes.get("value", "")
            if inside == "object" and key == "name":
                objects[current] = value
            elif key == "source_file" and re.search(r"[/\\]", value):
                personal.add(Personal.PATHS)
            elif inside == "plate":
                _describe_plate(details.plates[-1], key, value, objects)

    parse(take(archive, _PARTS), start)
    return personal


def _describe_plate(plate: Plate, key: str, value: str, objects: dict[str, str]) -> None:
    if key == "plater_id" and value.isdigit():
        plate.number = int(value)
    elif key == "plater_name":
        plate.name = values.words(value) or ""
    elif key == "object_id" and value in objects:
        plate.objects.append(values.words(objects[value]) or "")


def _read_slices(archive: ZipFile, details: Details) -> set[int]:
    """Times and weights, once sliced. Returns the filaments that are used, from 0."""
    known = {plate.number: plate for plate in details.plates}
    used: set[int] = set()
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
            if (number := attributes.get("id", "")).isdecimal():
                used.add(int(number) - 1)
            plate.filaments.append(
                Filament(
                    type=values.words(attributes.get("type", "")),
                    color=values.color(attributes.get("color", "")),
                    grams=values.number(attributes.get("used_g", "")),
                    metres=values.number(attributes.get("used_m", "")),
                )
            )

    parse(take(archive, _SLICED), start)
    details.plates = list(known.values())
    return used


def _pictures(archive: ZipFile, names: set[str]) -> Pictures:
    found = {
        int(match[1]): take(archive, match[0])
        for name in names
        if (match := _PICTURE.fullmatch(name))
    }
    if not found:
        for name in _OTHER_PICTURES:
            if name in names:
                return {1: take(archive, name)}
    return found
