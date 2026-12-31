"""What a file says, in words that two versions of Slicebook can compare (docs/adr/0055).

A file never changes once it came. When it is read again and says less than it did, something is
wrong with what reads it, and nobody would see it among all the others.
"""

from collections.abc import Collection, Mapping
from enum import StrEnum
from typing import Any

from slicebook.metadata.details import Slicing, Supports

# One thing that a file says: how it is called in its details, and the plate that it is about.
type Said = tuple[str, int | None]


class Lost(StrEnum):
    """What a file does not say any more, in the words of the interface."""

    # Nothing was read this time. What it said before is still shown.
    READING = "reading"
    PICTURE = "picture"
    PHOTOS = "photos"
    TIME = "time"
    WEIGHT = "weight"
    LAYERS = "layers"
    FILAMENTS = "filaments"
    OBJECTS = "objects"
    SUPPORTS = "supports"
    STOPS = "stops"
    BY_HAND = "by_hand"
    PRINTER = "printer"
    SETTINGS = "settings"
    OTHERS = "others"


UNREAD: Said = (Lost.READING, None)

_OF_A_PLATE = {
    "seconds": Lost.TIME,
    "grams": Lost.WEIGHT,
    "layers": Lost.LAYERS,
    "filaments": Lost.FILAMENTS,
    "objects": Lost.OBJECTS,
    "pieces": Lost.OBJECTS,
    "picture": Lost.PICTURE,
    "supports": Lost.SUPPORTS,
    "stops": Lost.STOPS,
}
_OF_THE_FILE = {
    "photos": Lost.PHOTOS,
    "printer": Lost.PRINTER,
    "nozzle": Lost.PRINTER,
    "layer_height": Lost.SETTINGS,
    "slicer": Lost.OTHERS,
    "program": Lost.OTHERS,
    "material": Lost.OTHERS,
    "mass": Lost.OTHERS,
    "variant": Lost.OTHERS,
    "variants": Lost.OTHERS,
}
# These say how the others are read. A better reader has less of them.
_ASIDE = {"partial", "changed", "others", "extras", "by_hand"}
_SETTINGS = sorted(Slicing.model_fields.keys() - _ASIDE)
_HAND = "hand_"


def lost(
    before: Mapping[str, Any] | None,
    after: Mapping[str, Any] | None,
    already: Collection[Said] = (),
) -> list[Said]:
    """What a file said and does not say any more, once it was read again.

    What was missing already stays so until it comes back: the next version of Slicebook compares
    with what this one found, and would take it for something that was never there.
    """
    if before is None:
        return []
    if after is None:
        return _in_order({*already, UNREAD})
    return _in_order((_says(before) | set(already)) - _says(after) - {UNREAD})


def about(said: Said) -> Lost:
    """What it is, for people."""
    name, plate = said
    if said == UNREAD:
        return Lost.READING
    if plate is not None:
        return _OF_A_PLATE.get(name, Lost.OTHERS)
    if name.startswith(_HAND):
        return Lost.BY_HAND
    if name.startswith("support"):
        return Lost.SUPPORTS
    return _OF_THE_FILE.get(name, Lost.SETTINGS)


def _in_order(found: Collection[Said]) -> list[Said]:
    return sorted(found, key=lambda one: (one[1] or 0, one[0]))


def _says(details: Mapping[str, Any]) -> set[Said]:
    """All that people see of it."""
    slicing = details.get("slicing") or {}
    by_hand = slicing.get("by_hand") or {}
    names = [name for name in _OF_THE_FILE if _has(details.get(name))]
    names += [name for name in _SETTINGS if _has(slicing.get(name))]
    names += slicing.get("extras") or []
    names += [f"{_HAND}{one['kind']}" for one in by_hand.get("painted") or []]
    names += [f"{_HAND}layers"] if by_hand.get("varied") else []
    found: set[Said] = {(name, None) for name in names}
    for plate in details.get("plates") or []:
        found |= {(name, plate["number"]) for name in _OF_A_PLATE if _has(plate.get(name))}
    return found


def _has(value: object) -> bool:
    """Whether it says something that would be missed: not what is empty, at zero or off."""
    return bool(value) and value != Supports.NONE
