"""3MF of Bambu Studio, OrcaSlicer and their relatives, and what others share with them.

The names come from src/libslic3r/Format/bbs_3mf.cpp, in both slicers, and from 3mf.cpp in
PrusaSlicer.
"""

import json
import re
import time
import zlib
from collections.abc import Iterator
from contextlib import suppress
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from slicebook.metadata import pieces, planned, profiles, slicing, values
from slicebook.metadata.details import (
    MOST_PLATES,
    Details,
    Drawn,
    Filament,
    Personal,
    Plate,
    Read,
)
from slicebook.metadata.gcode import Pictures, metres
from slicebook.metadata.planned import Standing
from slicebook.metadata.settings import LONGEST_NAME, Settings, lines, texts
from slicebook.metadata.xml import Attributes, Broken, Enough, parse

_MODEL = "3D/3dmodel.model"
_PROJECT = "Metadata/project_settings.config"
_PARTS = "Metadata/model_settings.config"
_PRUSA_PROJECT = "Metadata/Slic3r_PE.config"
_PRUSA_PARTS = "Metadata/Slic3r_PE_model.config"
SLICED = "Metadata/slice_info.config"
_GCODE = "Metadata/plate_{}.gcode"
_PICTURE = re.compile(r"Metadata/plate_(\d{1,4})\.png")
# From an angle, with its colours, then from above, where only the place of each object counts.
DRAWING = re.compile(r"Metadata/(?:plate|pick)_(\d{1,4})\.png")
MD5 = re.compile(r"Metadata/plate_(\d{1,4})\.gcode\.md5")
_OTHER_PICTURES = ("Metadata/thumbnail.png", "Thumbnails/thumbnail.png")
# Its cover, as sites and slicers cut it. The same in three sizes: the largest first.
_COVERS = [f"Auxiliaries/.thumbnails/thumbnail_{size}.png" for size in ("middle", "3mf", "small")]
# Photos of the object, then of the prints of others.
_ALBUMS = tuple(
    re.compile(rf"Auxiliaries/{album} Pictures/[^/]+\.(?:jpe?g|png|webp)", re.IGNORECASE)
    for album in ("Model", "Profile")
)
_DIGEST = re.compile(r"[0-9a-f]{32}")
# Of the number of a filament.
_DIGITS = 4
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


def read(path: Path) -> tuple[Read, Pictures]:
    """Read the plates, sliced or not."""
    with ZipFile(path) as archive:
        names = set(archive.namelist())
        settings = _settings(archive, names)
        details = _project(settings)
        personal = _read_model(archive, details) if _MODEL in names else set[Personal]()
        if _PARTS in names:
            personal |= _read_parts(archive, details, settings)
        used = _read_slices(archive, details, names) if SLICED in names else set[int]()
        if any(plate.pieces for plate in details.plates):
            details.bed = pieces.bed(settings)
        details.slicing = slicing.describe(settings, used)
        if details.slicing:
            own = _of_objects(archive, names)
            details.slicing.objects = slicing.objects(settings, own)
        if profiles.personal(settings):
            personal.add(Personal.PROFILES)
        pictures = _pictures(archive, names)
        details.drawn = _drawn(archive)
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


def fingerprint(crc: int, size: int) -> str:
    """What tells a picture from another, as every archive already says it."""
    return f"{crc:08x}-{size}"


def digest(content: bytes) -> str | None:
    """What a slicer writes next to a G-code, in capitals or not."""
    text = content.decode(errors="replace").strip().lower()
    return text if _DIGEST.fullmatch(text) else None


def _drawn(archive: ZipFile) -> list[Drawn]:
    found: dict[int, Drawn] = {}
    for entry in archive.infolist():
        if match := DRAWING.fullmatch(entry.filename) or MD5.fullmatch(entry.filename):
            plate = found.setdefault(int(match[1]), Drawn(plate=int(match[1])))
            if match.re is DRAWING:
                plate.drawings.append(fingerprint(entry.CRC, entry.file_size))
            else:
                plate.md5 = digest(take(archive, entry.filename))
    return list(found.values())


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


def _project(settings: Settings) -> Read:
    return Read(
        printer=values.words(settings.get("printer_model", "")),
        nozzle=values.number(settings.get("nozzle_diameter", "")),
        layer_height=values.number(settings.get("layer_height", "")),
    )


def heading(path: Path) -> dict[str, str]:
    """What a file says of its model, by the names that programs give to it."""
    with ZipFile(path) as archive:
        return _heading(archive)


def _heading(archive: ZipFile) -> dict[str, str]:
    """The words before the geometry, which is for the browser."""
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
        content = file.read(1024 * 1024)
    # It may be cut in the middle, if there was no geometry until there.
    with suppress(Broken):
        parse(content, start, text)
    return texts


def _read_model(archive: ZipFile, details: Details) -> set[Personal]:
    """Which program wrote the file, and what it says of people."""
    texts = _heading(archive)
    # OrcaSlicer pretends to be Bambu Studio there, and gives its own name apart.
    orca = texts.get("OrcaSlicer", "").strip()
    details.slicer = values.program(f"OrcaSlicer {orca}" if orca else texts.get("Application", ""))
    return {kind for name, kind in _PERSONAL.items() if texts.get(name, "").strip()}


def _read_parts(archive: ZipFile, details: Details, settings: Settings) -> set[Personal]:
    """The plates and what stands on them."""
    objects: dict[str, Standing] = {}
    standing: list[list[str]] = []
    personal: set[Personal] = set()
    inside, current = "", ""

    def start(tag: str, attributes: Attributes) -> None:
        nonlocal inside, current
        if tag in {"object", "part", "plate"}:
            inside = tag
            if tag == "object":
                current = attributes.get("id", "")
                objects[current] = Standing()
            elif tag == "plate":
                details.plates.append(Plate(number=len(details.plates) + 1))
                standing.append([])
            elif current in objects:
                objects[current].parts.append((attributes.get("subtype", ""), {}))
        elif tag == "assemble":
            raise Enough
        elif tag == "metadata":
            key, value = attributes.get("key", ""), attributes.get("value", "")
            if key == "source_file" and re.search(r"[/\\]", value):
                personal.add(Personal.PATHS)
            if inside == "plate":
                if key == "object_id" and value in objects:
                    standing[-1].append(value)
                _describe_plate(details.plates[-1], key, value)
            elif inside == "object":
                objects[current].own[key] = value
            elif inside == "part" and objects[current].parts:
                objects[current].parts[-1][1][key] = value

    parse(take(archive, _PARTS), start)
    for plate, ids in zip(details.plates, standing, strict=True):
        plate.objects = [values.words(objects[one].own.get("name", "")) or "" for one in ids]
    _plan(archive, details, settings, [{one: objects[one] for one in ids} for ids in standing])
    return personal


def _plan(
    archive: ZipFile, details: Details, settings: Settings, standing: list[dict[str, Standing]]
) -> None:
    """The filaments of each plate. Once it is sliced, the slicer says it itself."""
    if not any(standing):
        return
    several = len(texts(settings.get("filament_colour"))) > 1
    painted = planned.painted(archive, _MODEL) if several else {}
    named = planned.HEIGHTS in archive.namelist()
    heights = planned.heights(take(archive, planned.HEIGHTS)) if several and named else {}
    for plate, objects in zip(details.plates, standing, strict=True):
        if objects:
            used = planned.used(objects, painted, settings) | heights.get(plate.number, set())
            plate.filaments = planned.filaments(used, settings)


def _describe_plate(plate: Plate, key: str, value: str) -> None:
    if key == "plater_id":
        plate.number = values.plate(value) or plate.number
    elif key == "plater_name":
        plate.name = values.words(value) or ""


def _read_slices(archive: ZipFile, details: Details, names: set[str]) -> set[int]:
    """Times and weights, once sliced. Returns the filaments that are used, from 0."""
    known = {plate.number: plate for plate in details.plates}
    used, labels = slices(take(archive, SLICED), known)
    details.plates = list(known.values())
    # All the plates together: one of a hundred has as little time as a single one.
    until = time.monotonic() + pieces.PATIENCE
    for one in details.plates:
        if (name := _GCODE.format(one.number)) in names:
            with archive.open(name) as file:
                one.pieces = pieces.read(
                    file, grams=one.grams, metres=metres(one), names=labels, until=until
                )
    return used


def slices(content: bytes, known: dict[int, Plate]) -> tuple[set[int], dict[str, str]]:
    """Describe the plates that are sliced. Returns their filaments, and the names of objects."""
    used: set[int] = set()
    labels: dict[str, str] = {}
    plate = Plate(number=0)

    def start(tag: str, attributes: Attributes) -> None:
        nonlocal plate
        if tag == "plate":
            plate = Plate(number=0)
        elif tag == "metadata":
            key, value = attributes.get("key", ""), attributes.get("value", "")
            if key == "index" and (number := values.plate(value)):
                plate = known.setdefault(number, Plate(number=number))
                plate.objects, plate.filaments = [], []
            elif key == "prediction":
                plate.seconds = int(values.number(value) or 0) or None
            elif key == "weight":
                plate.grams = values.number(value)
        elif tag == "object" and attributes.get("skipped") != "true":
            plate.objects.append(values.words(attributes.get("name", "")) or "")
            labels[attributes.get("identify_id", "")] = plate.objects[-1]
        elif tag == "filament":
            if (rank := attributes.get("id", "")).isdecimal() and len(rank) <= _DIGITS:
                used.add(int(rank) - 1)
            plate.filaments.append(
                Filament(
                    type=values.words(attributes.get("type", "")),
                    color=values.color(attributes.get("color", "")),
                    grams=values.number(attributes.get("used_g", "")),
                    metres=values.number(attributes.get("used_m", "")),
                )
            )

    parse(content, start)
    return used, labels


def _pictures(archive: ZipFile, names: set[str]) -> Pictures:
    plates = {int(match[1]): match[0] for name in names if (match := _PICTURE.fullmatch(name))}
    found = {number: take(archive, plates[number]) for number in sorted(plates)[:MOST_PLATES]}
    if not found:
        for name in _OTHER_PICTURES:
            if name in names:
                return {1: take(archive, name)}
    return found
