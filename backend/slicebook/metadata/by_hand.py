"""What someone did on the objects of a project, and that none of its settings tells.

Painted supports, a place where supports are wanted or refused, a painted seam, layers that are not
all as high, settings for a part of the height, a pause to put a magnet in. Slicers keep each of
them in a file of its own, or in the shape (metadata/painting.py). The names come from bbs_3mf.cpp
for OrcaSlicer and Bambu Studio, and from 3mf.cpp for PrusaSlicer.
"""

import hashlib
import re
from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass, field

from slicebook.metadata import values
from slicebook.metadata.details import ByHand, HandKind, Painted, Stop, StopKind, Varied
from slicebook.metadata.painting import HELD, REFUSED, WANTED, Paint
from slicebook.metadata.settings import LONGEST_NAME, Settings, Value, number
from slicebook.metadata.xml import Attributes, Enough, parse

# Each slicer has its own names for the same files.
STOPS = (
    "Metadata/custom_gcode_per_layer.xml",
    "Metadata/Prusa_Slicer_custom_gcode_per_print_z.xml",
)
RANGES = ("Metadata/layer_config_ranges.xml", "Metadata/Prusa_Slicer_layer_config_ranges.xml")
PROFILES = (
    "Metadata/layer_heights_profile.txt",
    "Metadata/Slic3r_PE_layer_heights_profile.txt",
)

_ENFORCERS = {"support_enforcer", "SupportEnforcer"}
_BLOCKERS = {"support_blocker", "SupportBlocker"}
# An object that Cura prints as a support, whatever its settings say.
_HELD = "support_mesh"
# Without any of these, a slicer prints no support, painted or not: see PrintObject::has_support.
_HOLDING = (
    "enable_support",
    "enforce_support_layers",
    "support_material",
    "support_material_enforce_layers",
    "support_enable",
)
_KINDS = {
    "0": StopKind.COLOR,
    "1": StopKind.PAUSE,
    "2": StopKind.FILAMENT,
    "3": StopKind.GCODE,
    "4": StopKind.GCODE,
}
_DECLARATION = re.compile(rb"<\?xml[^<>]*+>")
_HEIGHT = re.compile(r"\d{1,4}(?:\.\d{1,20})?")

MOST_STOPS = 50
_MOST_NAMES = 30
_MOST_RANGES = 200
_DIGITS = 10
# In mm. A printer does not make less.
_SAME = 0.005


@dataclass
class Item:
    """An object of a project, with what is written about it and about each of its parts."""

    number: str
    own: dict[str, str] = field(default_factory=dict[str, str])
    # What each part is, then what is written about it.
    parts: list[tuple[str, dict[str, str]]] = field(
        default_factory=list[tuple[str, dict[str, str]]]
    )

    @property
    def name(self) -> str:
        """As the slicer shows it."""
        return values.words(self.own.get("name", "")) or ""


@dataclass
class Range:
    """What is asked of an object between two heights, in mm."""

    item: int
    bottom: float
    top: float
    own: dict[str, str] = field(default_factory=dict[str, str])


def items(content: bytes) -> list[Item]:
    """The objects of a project, in the order of its model.

    What has a height goes by their rank there, and OrcaSlicer writes them here in another order.
    """
    found: list[Item] = []
    own: dict[str, str] = {}

    def start(tag: str, attributes: Attributes) -> None:
        nonlocal own
        if tag == "object":
            found.append(Item(attributes.get("id", "")))
            own = found[-1].own
        elif tag in {"part", "volume"} and found:
            own = {}
            found[-1].parts.append((attributes.get("subtype", ""), own))
        elif tag in {"plate", "assemble"}:
            raise Enough
        elif tag == "metadata" and found:
            key, value = attributes.get("key", ""), attributes.get("value", "")
            if key == "volume_type" and found[-1].parts:
                found[-1].parts[-1] = (value, own)
            own[key] = value

    parse(content, start)
    return sorted(found, key=lambda one: _rank(one.number))


def _rank(number: str) -> int:
    return int(number) if number.isdecimal() and len(number) < _DIGITS else 0


def read(
    objects: list[Item], paint: Mapping[str, Paint], heights: str, settings: Settings
) -> ByHand:
    """All of it, but what has a height of its own."""
    names: dict[HandKind, list[str]] = {}
    marks: dict[HandKind, list[str]] = {}
    for one in objects:
        for kind, mark in _on(one, paint.get(one.number, Paint()), settings):
            marks.setdefault(kind, []).append(mark)
            named = names.setdefault(kind, [])
            if one.name not in named and len(named) < _MOST_NAMES:
                named.append(one.name)
    return ByHand(
        painted=[
            Painted(kind=kind, names=names[kind], mark=_mark(marks[kind]))
            for kind in HandKind
            if kind in names
        ],
        varied=_varied(heights, objects),
    )


def _on(one: Item, paint: Paint, settings: Settings) -> Iterator[tuple[HandKind, str]]:
    """What was done on an object, each with what tells it from another way to do it."""

    def asked(what: str, how: int, kinds: Collection[str] = ()) -> str:
        placed = [own.get("matrix", "") or "-" for kind, own in one.parts if kind in kinds]
        return ";".join([*filter(None, [paint.marks.get((what, how))]), *placed])

    def chosen(name: str) -> Value | None:
        return one.own.get(name, settings.get(name))

    # Cura writes words where the others write numbers.
    held = any(number(chosen(name)) or chosen(name) == "True" for name in _HOLDING)
    if always := asked(HELD, WANTED, {_HELD}):
        yield HandKind.SUPPORTS, always
    if wanted := asked("supports", WANTED, _ENFORCERS):
        yield HandKind.SUPPORTS if held else HandKind.SUPPORTS_IGNORED, wanted
    if (held or always) and (refused := asked("supports", REFUSED, _BLOCKERS)):
        yield HandKind.SUPPORTS_BLOCKED, refused
    if seam := asked("seam", WANTED) + asked("seam", REFUSED):
        yield HandKind.SEAM, seam
    # OrcaSlicer can turn it off, whatever is painted.
    if (fuzzy := asked("fuzzy_skin", WANTED)) and chosen("fuzzy_skin") != "disabled_fuzzy":
        yield HandKind.FUZZY_SKIN, fuzzy


def _mark(parts: Iterable[str]) -> str:
    return hashlib.blake2b("|".join(parts).encode(), digest_size=8).hexdigest()


def _varied(heights: str, objects: list[Item]) -> Varied | None:
    """From lines such as "object_id=1|0;0.2;5;0.08", which are heights and what a layer takes."""
    names: list[str] = []
    lines: list[str] = []
    found: list[float] = []
    for line in heights.splitlines():
        who, _, profile = line.partition("|")
        numbers = [float(one) for one in profile.split(";") if _HEIGHT.fullmatch(one)]
        rank = values.plate(who.partition("=")[2]) or 0
        if not 0 < rank <= len(objects) or len(numbers) < 4:  # noqa: PLR2004 - a start and an end
            continue
        # The first layer has a height of its own, which is a setting.
        layers = [
            layer
            for at, layer in zip(numbers[::2], numbers[1::2], strict=False)
            if at > numbers[1] and layer
        ]
        if not layers or max(layers) - min(layers) < _SAME:
            continue
        found += min(layers), max(layers)
        lines.append(f"{rank}|{profile}")
        if objects[rank - 1].name not in names and len(names) < _MOST_NAMES:
            names.append(objects[rank - 1].name)
    if not found:
        return None
    lowest, highest = round(min(found), 2), round(max(found), 2)
    return Varied(names=names, lowest=lowest, highest=highest, mark=_mark(lines))


def ranges(content: bytes, settings: Settings) -> list[Range]:
    """What some objects have between two heights, and that the others do not have there."""
    found: list[Range] = []
    rank, option = 0, ""

    def start(tag: str, attributes: Attributes) -> None:
        nonlocal rank, option
        option = ""
        if tag == "object":
            rank = values.plate(attributes.get("id", "")) or 0
        elif tag == "range":
            if len(found) == _MOST_RANGES:
                raise Enough
            low, high = (_high(attributes.get(name, "")) or 0 for name in ("min_z", "max_z"))
            found.append(Range(rank - 1, low, high))
        elif tag == "option" and found:
            option = attributes.get("opt_key", "")

    def text(characters: str) -> None:
        # In several pieces, sometimes. Whatever goes on has no end.
        if option and len(said := found[-1].own.get(option, "")) < LONGEST_NAME:
            found[-1].own[option] = said + characters.strip()

    parse(content, start, text)
    for one in found:
        # The height of the layers is always there, changed or not.
        if number(one.own.get("layer_height")) == number(settings.get("layer_height")):
            one.own.pop("layer_height", None)
    return found


def stops(content: bytes) -> dict[int, list[Stop]]:
    """What each plate stops or changes for, from the lowest height."""
    found: dict[int, list[Stop]] = {}
    plate = 1

    def start(tag: str, attributes: Attributes) -> None:
        nonlocal plate
        if tag == "plate_info":
            plate = values.plate(attributes.get("id", "")) or 1
        elif "bed_idx" in attributes:
            plate = (values.plate(attributes["bed_idx"]) or 0) + 1
        elif tag in {"layer", "code"}:
            height = _high(attributes.get("top_z") or attributes.get("print_z") or "")
            kind = _KINDS.get(attributes.get("type", ""))
            if height is not None and kind:
                pause = kind == StopKind.PAUSE
                said = values.words(attributes.get("extra", "")) if pause else None
                found.setdefault(plate, []).append(Stop(kind=kind, height=height, message=said))

    # PrusaSlicer writes one document after the other when it has several beds.
    parse(b"<all>" + _DECLARATION.sub(b"", content) + b"</all>", start)
    return {number: lowest(told) for number, told in found.items()}


def lowest(told: list[Stop]) -> list[Stop]:
    """In the order of a print, and no more than anyone would read."""
    return sorted(told, key=lambda one: one.height)[:MOST_STOPS]


def _high(text: str) -> float | None:
    return round(float(text), 2) if _HEIGHT.fullmatch(text) else None
