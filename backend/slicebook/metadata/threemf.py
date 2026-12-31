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

from slicebook.metadata import (
    by_hand,
    cura_painting,
    cura_project,
    painting,
    pieces,
    planned,
    profiles,
    slicing,
    values,
)
from slicebook.metadata.by_hand import Item
from slicebook.metadata.details import (
    MOST_PLATES,
    Details,
    Drawn,
    Filament,
    Personal,
    Plate,
    Read,
    Stop,
)
from slicebook.metadata.gcode import Pictures, metres
from slicebook.metadata.painting import Paint
from slicebook.metadata.settings import LONGEST_NAME, Settings, lines, texts
from slicebook.metadata.slicing import Chosen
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
        settings, objects, printed, paint = _what_is_in(archive, names)
        details = _project(settings)
        personal = _read_model(archive, details) if _MODEL in names else set[Personal]()
        if cura_project.VERSION not in names:
            paint = painting.read(archive, _MODEL)
        if printed:
            details.plates = [_of_cura(archive, settings, printed)]
        if _PARTS in names:
            personal |= _read_parts(archive, details, settings, objects, paint or {})
        used = _read_slices(archive, details, names) if SLICED in names else set[int]()
        if any(plate.pieces for plate in details.plates):
            details.bed = pieces.bed(settings)
        details.slicing = slicing.describe(settings, used)
        if details.slicing:
            own = _of_objects(archive, names, objects, settings)
            details.slicing.objects = slicing.objects(settings, own)
            heights = _first(archive, names, by_hand.PROFILES).decode(errors="replace")
            if paint is not None:
                details.slicing.by_hand = by_hand.read(objects, paint, heights, settings)
        if profiles.named(settings):
            personal.add(Personal.PROFILES)
        stops = _stops(archive, names, settings)
        pictures = _pictures(archive, names)
        details.drawn = _drawn(archive)
    if pictures and not details.plates:
        details.plates = [Plate(number=number) for number in sorted(pictures)]
    for plate in details.plates:
        plate.picture = plate.number in pictures
        # The project says more than its G-code, which does not tell why a filament changes.
        if stops is not None and not printed:
            plate.stops = stops.get(plate.number, [])
    details.plates.sort(key=lambda plate: plate.number)
    details.personal = sorted(personal)
    return details, pictures


def options(path: Path) -> tuple[Settings, list[Chosen]]:
    """Every setting of a project, then those that some of its objects have for themselves."""
    with ZipFile(path) as archive:
        names = set(archive.namelist())
        settings, objects, _, _ = _what_is_in(archive, names)
        return settings, _of_objects(archive, names, objects, settings)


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


def _what_is_in(
    archive: ZipFile, names: set[str]
) -> tuple[Settings, list[Item], list[str], dict[str, Paint] | None]:
    """The settings, the objects, and for Cura what it prints on its one plate and its painting."""
    if cura_project.VERSION in names and _MODEL in names:
        model = cura_project.model(archive, _MODEL)
        paint = cura_painting.read(archive, model.pictures)
        painted = (one.filaments for one in (paint or {}).values())
        settings = cura_project.settings(archive, model.extruders.union(*painted))
        return settings, model.objects, model.printed, paint
    return _settings(archive, names), _objects(archive, names), [], {}


def _of_cura(archive: ZipFile, settings: Settings, printed: list[str]) -> Plate:
    """The only plate of a project of Cura. How long it takes is not in it."""
    used = range(1, len(texts(settings.get("filament_type"))) + 1)
    return Plate(
        number=1,
        objects=[values.words(name) or "" for name in printed],
        filaments=planned.filaments(used, settings),
        stops=cura_project.stops(archive, settings),
    )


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


def _first(archive: ZipFile, names: set[str], among: tuple[str, ...]) -> bytes:
    """The content of the first of some files that is there. Each slicer has its own name for it."""
    return next((take(archive, name) for name in among if name in names), b"")


def _objects(archive: ZipFile, names: set[str]) -> list[Item]:
    content = _first(archive, names, (_PARTS, _PRUSA_PARTS))
    return by_hand.items(content) if content else []


def _of_objects(
    archive: ZipFile, names: set[str], objects: list[Item], settings: Settings
) -> list[Chosen]:
    """What is written about each object, about each of its parts, and about some heights."""
    found: list[Chosen] = []
    for one in objects:
        for own in (one.own, *(own for _, own in one.parts)):
            chosen = {key: value for key, value in own.items() if key != "name"}
            found.append(Chosen(values.words(own.get("name", "")) or "", chosen))
    if content := _first(archive, names, by_hand.RANGES):
        found += (
            Chosen(objects[one.item].name, one.own, one.bottom, one.top)
            for one in by_hand.ranges(content, settings)
            if 0 <= one.item < len(objects)
        )
    return found


def _stops(archive: ZipFile, names: set[str], settings: Settings) -> dict[int, list[Stop]] | None:
    """Those of each plate. A project without any has no file about them, and its G-code tells."""
    if content := _first(archive, names, by_hand.STOPS):
        return by_hand.stops(content)
    return {} if settings and SLICED not in names else None


def _project(settings: Settings) -> Read:
    # The first name is that of OrcaSlicer and PrusaSlicer, the other one that of Cura.
    printer = settings.get("printer_model") or settings.get("machine_name", "")
    nozzle = settings.get("nozzle_diameter") or settings.get("machine_nozzle_size", "")
    return Read(
        printer=values.words(printer),
        nozzle=values.number(nozzle),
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
    if "Application" not in texts:
        # Cura says it after the geometry.
        texts = cura_project.model(archive, _MODEL).texts | texts
    # OrcaSlicer pretends to be Bambu Studio there, and gives its own name apart.
    orca = texts.get("OrcaSlicer", "").strip()
    details.slicer = values.program(f"OrcaSlicer {orca}" if orca else texts.get("Application", ""))
    if version := cura_project.version(archive):
        details.slicer = values.words(f"Cura {version}")
    return {kind for name, kind in _PERSONAL.items() if texts.get(name, "").strip()}


def _read_parts(
    archive: ZipFile,
    details: Details,
    settings: Settings,
    objects: list[Item],
    paint: dict[str, Paint],
) -> set[Personal]:
    """The plates and what stands on them."""
    known = {one.number: one for one in objects}
    standing: list[list[str]] = []
    personal: set[Personal] = set()

    def start(tag: str, attributes: Attributes) -> None:
        if tag == "plate":
            details.plates.append(Plate(number=len(details.plates) + 1))
            standing.append([])
        elif tag == "assemble":
            raise Enough
        elif tag == "metadata":
            key, value = attributes.get("key", ""), attributes.get("value", "")
            if key == "source_file" and re.search(r"[/\\]", value):
                personal.add(Personal.PATHS)
            if standing:
                if key == "object_id" and value in known:
                    standing[-1].append(value)
                _describe_plate(details.plates[-1], key, value)

    parse(take(archive, _PARTS), start)
    for plate, ids in zip(details.plates, standing, strict=True):
        plate.objects = [known[one].name for one in ids]
    painted = {number: one.filaments for number, one in paint.items()}
    on_plates = [{one: known[one] for one in ids} for ids in standing]
    _plan(archive, details, settings, on_plates, painted)
    return personal


def _plan(
    archive: ZipFile,
    details: Details,
    settings: Settings,
    standing: list[dict[str, Item]],
    painted: dict[str, set[int]],
) -> None:
    """The filaments of each plate. Once it is sliced, the slicer says it itself."""
    if not any(standing):
        return
    several = len(texts(settings.get("filament_colour"))) > 1
    named = planned.HEIGHTS in archive.namelist()
    heights = planned.heights(take(archive, planned.HEIGHTS)) if several and named else {}
    for plate, objects in zip(details.plates, standing, strict=True):
        if objects:
            colors = painted if several else {}
            used = planned.used(objects, colors, settings) | heights.get(plate.number, set())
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
                pieces.describe(one, file, metres=metres(one), names=labels, until=until)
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
            elif key == "support_used":
                plate.supports = value == "true"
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
