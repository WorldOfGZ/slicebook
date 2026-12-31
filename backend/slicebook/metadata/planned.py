"""The filaments that a plate will use, before it is sliced.

Counted as the slicers do, in PartPlate::get_extruders (src/slic3r/GUI/PartPlate.cpp): the one of
each part, those that were painted on it, those of its supports, and those that a height calls for.
How much of each is not known before slicing, so nothing here has a weight.
"""

from collections.abc import Collection, Mapping

from slicebook.metadata import values
from slicebook.metadata.by_hand import Item
from slicebook.metadata.details import Filament
from slicebook.metadata.settings import Settings, texts
from slicebook.metadata.xml import Attributes, parse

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


def used(
    objects: Mapping[str, Item], painted: Mapping[str, set[int]], settings: Settings
) -> set[int]:
    """The numbers of the filaments that some objects print with, from 1."""
    found: set[int] = set()
    for name, one in objects.items():
        found |= _of_object(one, settings) | painted.get(name, set())
    return found - {0}


def _of_object(one: Item, settings: Settings) -> set[int]:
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
