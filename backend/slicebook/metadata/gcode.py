"""Comments of G-code: PrusaSlicer, OrcaSlicer, Bambu Studio, Snapmaker Orca, Cura."""

import base64
import binascii
import re
from pathlib import Path
from typing import IO

from slicebook.metadata import cura, pieces, profiles, settings, slicing, values
from slicebook.metadata.cura_layers import Layers
from slicebook.metadata.details import Details, Filament, Personal, Plate, Supports

# Slicers write everything that matters at the start and at the end.
_START = 3 * 1024 * 1024
_END = 2 * 1024 * 1024

_THUMBNAIL = re.compile(
    r"; thumbnail(?:_\w+)? begin (\d+)x(\d+) \d+\s*\n"
    r"((?:;(?! thumbnail)[^\n]*\n)*+); thumbnail(?:_\w+)? end"
)
# "*+" and "++" never come back: a line can be as long as its author wants.
_PAIR = re.compile(r"^;[ \t]*+([\w .\[\]()%-]++)[ \t]*+[=:][ \t]*+(.*)$", re.MULTILINE)
_BY = re.compile(r"^;\s*generated (?:by|with) (\S.*?)(?: on (\d{4}-.*))?$", re.MULTILINE | re.I)
# Bambu Studio only gives its name, on the second line.
_BAMBU = re.compile(r"\A; HEADER_BLOCK_START\n; (BambuStudio [\d.]+)$", re.MULTILINE)

# Bambu Studio writes its settings first, before any movement.
_SAID = "; CONFIG_BLOCK_END"

type Pictures = dict[int, bytes]


def read(path: Path) -> tuple[Details, Pictures]:
    """Read a text G-code."""
    content = _ends(path)
    with path.open("rb") as file:
        if cura.wrote(content):
            return of_cura(content, file, cura.pairs(content), cura.of_gcode(content))
        return _of_others(content, file)


def of_cura(
    content: str, file: IO[bytes], told: dict[str, str], chosen: settings.Settings
) -> tuple[Details, Pictures]:
    """Read a G-code of Cura. ``told`` and ``chosen`` are what is known from elsewhere."""
    details = describe(_pairs(content) | told, chosen)
    details.slicer = values.words(f"Cura {cura.wrote(content)}")
    (plate,) = details.plates
    layers = Layers()
    pieces.describe(plate, file, metres=metres(plate), also=layers.take)
    plate.objects, plate.stops = layers.objects, layers.lowest()
    if plate.supports is not None:
        plate.supports = layers.supports
    if plate.supports and details.slicing and not details.slicing.supports:
        # The profile turned them on, which this file does not say.
        details.slicing.supports = Supports.ON
    picture = _largest(content)
    plate.picture = picture is not None
    return details, {1: picture} if picture else {}


def _of_others(content: str, file: IO[bytes]) -> tuple[Details, Pictures]:
    details = describe(_pairs(content), settings.lines(content))
    if by := _BY.search(content):
        details.slicer = values.words(by[1])
        if by[2]:
            details.personal.insert(0, Personal.DATES)
    elif bambu := _BAMBU.match(content):
        details.slicer = bambu[1]
    picture = _largest(content)
    (plate,) = details.plates
    plate.picture = picture is not None
    pieces.describe(plate, file, metres=metres(plate))
    if plate.pieces:
        details.bed = pieces.bed(settings.lines(content))
    return details, {1: picture} if picture else {}


def beginning(content: bytes) -> Plate | None:
    """What Bambu Studio says before the first movement. None when it was cut before that."""
    text = content.decode(errors="replace")
    if _SAID not in text:
        return None
    (plate,) = describe(_pairs(text.partition(_SAID)[0]), {}).plates
    return plate


def options(path: Path) -> settings.Settings:
    """Every setting that it was sliced with, or those that were changed in Cura."""
    content = _ends(path)
    return cura.of_gcode(content) if cura.wrote(content) else settings.lines(content)


def metres(plate: Plate) -> float:
    """The filament of a plate, all colours together. 0 when one of them says nothing."""
    lengths = [one.metres for one in plate.filaments]
    return sum(one or 0 for one in lengths) if all(lengths) else 0


def _ends(path: Path) -> str:
    """The start and the end of a G-code, without most of the movements."""
    size = path.stat().st_size
    with path.open("rb") as file:
        text = file.read(_START)
        if size > _START:
            file.seek(max(_START, size - _END))
            text += b"\n" + file.read()
    return text.decode(errors="replace").replace("\r\n", "\n")


def _pairs(content: str) -> dict[str, str]:
    pairs: dict[str, str] = {}
    for name, value in _PAIR.findall(content):
        pairs.setdefault(name.strip().lower(), value.strip())
    return pairs


def describe(pairs: dict[str, str], chosen: settings.Settings) -> Details:
    """Make sense of the comments, whichever slicer wrote them, and of the settings among them."""

    def first(*names: str) -> str:
        return next((pairs[name] for name in names if pairs.get(name)), "")

    grams = values.numbers(first("filament used [g]", "total filament weight [g]"))
    metres = [
        length / 1000
        for length in values.numbers(first("filament used [mm]", "total filament length [mm]"))
    ] or values.numbers(first("filament used"))
    types = first("filament_type").split(";")
    colors = first("filament_colour", "extruder_colour").split(";")
    filaments = [
        Filament(
            type=values.words(values.at(types, index) or ""),
            color=values.color(values.at(colors, index) or ""),
            grams=values.at(grams, index),
            metres=values.at(metres, index),
        )
        for index in range(max(len(grams), len(metres)))
        # A filament that is loaded but not used says nothing about this print.
        if values.at(grams, index) or values.at(metres, index)
    ]
    # "model printing time: 8m 1s; total estimated time: 14m 2s" is a single comment.
    time = first("total estimated time", "estimated printing time (normal mode)", "print_time")
    if not time and "total estimated time:" in first("model printing time"):
        time = first("model printing time").partition("total estimated time:")[2]
    whole = values.number(first("time", "print.time"))
    plate = Plate(
        number=1,
        seconds=values.seconds(time) or (int(whole) if whole else None),
        grams=round(sum(grams), 2) or None,
        layers=int(
            values.number(first("total layer number", "total layers count", "layer_count")) or 0
        )
        or None,
        filaments=filaments,
    )
    return Details(
        printer=values.words(first("printer_model", "target_machine.name")),
        nozzle=values.number(
            first("nozzle_diameter", "nozzle size", "extruder_train.0.nozzle.diameter")
            or chosen.get("machine_nozzle_size", "")
        ),
        layer_height=values.number(
            first("layer_height", "layer height") or chosen.get("layer_height", "")
        ),
        plates=[plate],
        personal=[Personal.PROFILES] if profiles.named(chosen) else [],
        slicing=slicing.describe(
            chosen, {at for at, weight in enumerate(grams or metres) if weight}
        ),
    )


def _largest(content: str) -> bytes | None:
    found = max(
        _THUMBNAIL.finditer(content), key=lambda one: int(one[1]) * int(one[2]), default=None
    )
    if found is None:
        return None
    try:
        return base64.b64decode(re.sub(r"[;\s]", "", found[3]))
    except binascii.Error:
        return None
