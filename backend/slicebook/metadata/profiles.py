"""The names of the profiles of a slicer. Someone chose some of them, and may be named there."""

import re

from slicebook.metadata import cura
from slicebook.metadata.settings import Settings, Value, texts, written

# The number that slicers give to a filament that someone made from nothing.
_MADE = re.compile(r"P[0-9a-f]{7}")
# The others are lists. PrusaSlicer does not open a file with a filament less than it should have.
_ALONE = {"print_settings_id", "printer_settings_id", "default_print_profile"}


def one(settings: Settings, name: str) -> str:
    """A setting that is a single name."""
    value = settings.get(name, "")
    return (value[0] if value else "") if isinstance(value, list) else value.strip('"')


def parents(settings: Settings) -> list[tuple[str, str]]:
    """The profile of the process, of each filament and of the printer, each with the one that it
    comes from. A slicer only gives it for those that someone saved under another name.
    """
    names = [
        one(settings, "print_settings_id"),
        *texts(settings.get("filament_settings_id")),
        one(settings, "printer_settings_id"),
    ]
    # The second one is how PrusaSlicer writes it.
    found = texts(settings.get("inherits_group") or settings.get("inherits_cummulative"))
    if len(found) != len(names):
        found = [""] * len(names)
    return list(zip(names, found, strict=True))


def personal(settings: Settings) -> dict[str, str]:
    """The names that someone chose, with the official one that each comes from."""
    return {name: parent for name, parent in parents(settings) if name and parent not in {"", name}}


def named(settings: Settings) -> bool:
    """Whether someone chose one of the names, even if nothing tells the official one."""
    return bool(personal(settings)) or cura.OWN in settings


def doubtful(settings: Settings) -> dict[str, str]:
    """The same, and the names that nothing shows to be official. Nothing stands for those."""
    known = personal(settings)
    names = [name for name, _ in parents(settings)]
    numbers = texts(settings.get("filament_ids"))
    model = one(settings, "printer_model")
    made = {
        name for name, number in zip(names[1:-1], numbers, strict=False) if _MADE.fullmatch(number)
    }
    official = {
        # An official profile says for which printer it is, and that of a printer starts with it.
        *(name for name in names[:-1] if "@" in name and name not in made),
        *(name for name in names[-1:] if model and name.startswith(model)),
    }
    return {**{name: "" for name in names if name and name not in official}, **known}


def renamed(name: str, value: Value, names: dict[str, str]) -> Value:
    """A setting that holds names of profiles, once those are replaced."""
    if name in _ALONE:
        return names.get(value.strip('"'), value) if isinstance(value, str) else value
    found = texts(value)
    if not any(one in names for one in found):
        return value
    kept = [names.get(one, one) for one in found]
    if "compatible" in name:
        # An empty list goes with every printer, and an empty name with none.
        kept = [one for one in kept if one]
    return kept if isinstance(value, list) else written(kept)
