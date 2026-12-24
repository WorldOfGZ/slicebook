"""The filaments that a plate will use, before it is sliced.

Counted as the slicers do, in PartPlate::get_extruders (src/slic3r/GUI/PartPlate.cpp): the one of
each part, those that were painted on it, those of its supports, and those that a height calls for.
How much of each is not known before slicing, so nothing here has a weight.
"""

import re
from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass, field
from zipfile import ZipFile

from slicebook.metadata import values
from slicebook.metadata.details import Filament
from slicebook.metadata.settings import Settings, texts
from slicebook.metadata.xml import Attributes, parse

type Own = dict[str, str]

# What a part can be without being printed: a hole, or a place with or without supports.
_NOT_PRINTED = {"negative_part", "support_blocker", "support_enforcer", "precise_seam"}
# A project can give them a filament of their own. 0 is the one of the part.
_PLACES = (
    "outer_wall",
    "inner_wall",
    "sparse_infill",
    "internal_solid",
    "top_surface",
    "bottom_surface",
)
HEIGHTS = "Metadata/custom_gcode_per_layer.xml"
_TOOL_CHANGE = "2"

_CHUNK = 1024 * 1024
_PAINT = b"paint_color="
# The number of a painted filament goes on in the next digit, and once again.
_MORE, _EVEN_MORE = 0b11, 0b1111
# In the geometry: where an object starts, what it is made of, and a painted triangle.
_MARK = re.compile(
    rb'<object\s[^>]*?\bid="(\d+)"|<component\s([^>]*)|\bpaint_color="([0-9A-Fa-f]*)"'
)
_PATH, _TARGET = re.compile(rb'\bp:path="/?([^"]*)"'), re.compile(rb'\bobjectid="(\d+)"')


@dataclass
class Standing:
    """An object of a project, with what is written about it and about each of its parts."""

    own: Own = field(default_factory=dict[str, str])
    parts: list[tuple[str, Own]] = field(default_factory=list[tuple[str, Own]])


def used(
    objects: Mapping[str, Standing], painted: Mapping[str, set[int]], settings: Settings
) -> set[int]:
    """The numbers of the filaments that some objects print with, from 1."""
    found: set[int] = set()
    for name, one in objects.items():
        found |= _of_object(one, settings) | painted.get(name, set())
    return found - {0}


def _of_object(one: Standing, settings: Settings) -> set[int]:
    def asked(key: str) -> int:
        return _number(one.own.get(key)) or _number(_first(settings, key))

    base = _number(one.own.get("extruder")) or 1
    printed = [own for kind, own in one.parts if kind not in _NOT_PRINTED]
    found = {_number(own.get("extruder")) or base for own in printed} or {base}
    found |= {asked(f"{place}_filament_id") for place in _PLACES}
    if any(asked(key) for key in ("enable_support", "raft_layers")):
        found |= {asked("support_filament"), asked("support_interface_filament")}
    return found


def _number(text: str | None) -> int:
    return int(text) if text and text.isdecimal() else 0


def _first(settings: Settings, key: str) -> str | None:
    return next(iter(texts(settings.get(key))), None)


def filaments(numbers: Collection[int], settings: Settings) -> list[Filament]:
    """What is known of them. A number that has no filament prints nothing."""
    types, colors = texts(settings.get("filament_type")), texts(settings.get("filament_colour"))
    return [
        Filament(
            type=values.words(values.at(types, number - 1) or ""),
            color=values.color(colors[number - 1]),
        )
        for number in sorted(numbers)
        if number <= len(colors)
    ]


def heights(content: bytes) -> dict[int, set[int]]:
    """The filaments that each plate changes for at some height."""
    found: dict[int, set[int]] = {}
    plate = 0

    def start(tag: str, attributes: Attributes) -> None:
        nonlocal plate
        if tag == "plate_info":
            plate = _number(attributes.get("id"))
        elif tag == "layer" and attributes.get("type") == _TOOL_CHANGE:
            found.setdefault(plate, set()).add(_number(attributes.get("extruder")))

    parse(content, start)
    return found


def painted(archive: ZipFile, model: str) -> dict[str, set[int]]:
    """The filaments that were painted on each object, by its number in the model."""
    models = [name for name in archive.namelist() if name.endswith(".model")]
    touched = {name for name in models if any(_PAINT in chunk for chunk in _chunks(archive, name))}
    if not touched:
        return {}
    own: dict[tuple[str, str], set[int]] = {}
    made: dict[str, list[tuple[str, str]]] = {}
    for name in touched | {model}:
        current = ""
        for number, component, code in _marks(archive, name):
            if number:
                current = number.decode()
            elif component:
                path, target = _PATH.search(component), _TARGET.search(component)
                if name == model and target:
                    where = path[1].decode(errors="replace") if path else model
                    made.setdefault(current, []).append((where, target[1].decode()))
            elif code:
                own.setdefault((name, current), set()).update(_leaves(code))
    found = {number: set(numbers) for (name, number), numbers in own.items() if name == model}
    for number, components in made.items():
        for one in components:
            found.setdefault(number, set()).update(own.get(one, ()))
    return found


def _leaves(code: bytes) -> Iterator[int]:
    """The filaments of a painted triangle, cut or not: see TriangleSelector::deserialize."""
    digits = (int(chr(digit), 16) for digit in reversed(code))
    for digit in digits:
        # A piece that is cut again says nothing by itself: its own pieces follow.
        if digit & 0b11:
            continue
        number = digit >> 2
        if number == _MORE:
            more = next(digits, 0)
            number = next(digits, 0) + 18 if more == _EVEN_MORE else more + 3
        yield number


def _chunks(archive: ZipFile, name: str) -> Iterator[bytes]:
    """A file in pieces that overlap a little: what is looked for may be cut between two."""
    kept = b""
    with archive.open(name) as file:
        while content := file.read(_CHUNK):
            kept += content
            yield kept
            kept = kept[-len(_PAINT) :]


def _marks(archive: ZipFile, name: str) -> Iterator[tuple[bytes, bytes, bytes]]:
    rest = b""
    with archive.open(name) as file:
        while content := file.read(_CHUNK):
            # The last mark may go on in the next piece.
            whole, _, rest = (rest + content).rpartition(b"<")
            rest = b"<" + rest
            for mark in _MARK.finditer(whole):
                yield mark[1] or b"", mark[2] or b"", mark[3] or b""
    for mark in _MARK.finditer(rest):
        yield mark[1] or b"", mark[2] or b"", mark[3] or b""
