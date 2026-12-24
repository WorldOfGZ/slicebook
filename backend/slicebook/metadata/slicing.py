"""The settings that people look at, in the same words whichever slicer wrote them.

The names and values come from src/libslic3r/PrintConfig.cpp, in OrcaSlicer and in PrusaSlicer.
Bambu Studio, Snapmaker Orca and the others write what OrcaSlicer writes.
"""

import re
from collections.abc import Collection, Iterable

from slicebook.metadata import profiles, values
from slicebook.metadata.details import Loaded, ObjectSettings, Slicing, Supports
from slicebook.metadata.settings import NAMED, PRIVATE, Settings, Value, number, parts, texts
from slicebook.metadata.settings import values as every

# Neither of these tells how to print.
_LEFT_OUT = re.compile(
    rf"{PRIVATE}|{NAMED}|\w*inherits\w*|different_settings_to_system|filament_ids|"
    r"filament_self_index|\w*extruder_variant\w*|\w*colour\w*|thumbnails\w*|version|\w*_version",
    re.IGNORECASE,
)
_MOST_OTHERS = 60
_MOST_OBJECTS = 30
_LONGEST = 100

# What each setting is about. The names on the right are those of the interface.
_ORCA = {
    "filament_type": "filament",
    "layer_height": "layer_height",
    "initial_layer_print_height": "first_layer",
    "seam_position": "seam",
    "wall_loops": "walls",
    "sparse_infill_density": "infill",
    "sparse_infill_pattern": "infill",
    "top_shell_layers": "shells",
    "bottom_shell_layers": "shells",
    "enable_support": "supports",
    "support_type": "supports",
    "support_threshold_angle": "supports",
    "support_on_build_plate_only": "supports",
    "brim_type": "brim",
    "brim_width": "brim",
    "raft_layers": "raft",
    "ironing_type": "ironing",
    "fuzzy_skin": "fuzzy_skin",
    "spiral_mode": "spiral",
    "nozzle_temperature": "nozzle",
    "curr_bed_type": "bed",
    "outer_wall_speed": "outer_wall_speed",
    "sparse_infill_speed": "infill_speed",
}
_PRUSA = {
    "filament_type": "filament",
    "layer_height": "layer_height",
    "first_layer_height": "first_layer",
    "seam_position": "seam",
    "perimeters": "walls",
    "fill_density": "infill",
    "fill_pattern": "infill",
    "top_solid_layers": "shells",
    "bottom_solid_layers": "shells",
    "support_material": "supports",
    "support_material_auto": "supports",
    "support_material_style": "supports",
    "support_material_threshold": "supports",
    "support_material_buildplate_only": "supports",
    "brim_type": "brim",
    "brim_width": "brim",
    "raft_layers": "raft",
    "ironing": "ironing",
    "fuzzy_skin": "fuzzy_skin",
    "spiral_vase": "spiral",
    "temperature": "nozzle",
    "bed_temperature": "bed",
    "external_perimeter_speed": "outer_wall_speed",
    "infill_speed": "infill_speed",
}
# Each plate of a printer has its own temperature.
_BEDS = {
    "Cool Plate": ("cool", "cool_plate_temp"),
    "Engineering Plate": ("engineering", "eng_plate_temp"),
    "High Temp Plate": ("smooth", "hot_plate_temp"),
    "Textured PEI Plate": ("textured", "textured_plate_temp"),
    "Textured Cool Plate": ("textured_cool", "textured_cool_plate_temp"),
    "Supertack Plate": ("supertack", "supertack_plate_temp"),
}
_BRIMS = {
    "auto_brim": "auto",
    "brim_ears": "ears",
    "inner_only": "inner",
    "no_brim": "none",
    "outer_and_inner": "both",
    "outer_only": "outer",
    "painted": "painted",
}


def subjects(settings: Settings) -> dict[str, str]:
    """What each setting is about, in the words of the slicer that wrote them. Empty for others."""
    if "wall_loops" in settings:
        return _ORCA | {temperature: "bed" for _, temperature in _BEDS.values()}
    return _PRUSA if "perimeters" in settings else {}


def told(settings: Settings) -> Settings:
    """Those that tell how to print."""
    return {name: value for name, value in settings.items() if not _LEFT_OUT.fullmatch(name)}


def shown(name: str, value: Value | None) -> str | None:
    """A value for someone to read, or nothing when it is a program or a page of numbers."""
    text = ", ".join(every(value))
    unreadable = "gcode" in name or "\n" in text or "\\n" in text or len(text) > _LONGEST
    return None if unreadable else text


def describe(settings: Settings, used: Collection[int] | None = None) -> Slicing | None:
    """The settings of a file. ``used`` are the filaments that it prints with, from 0."""
    about = subjects(settings)
    if not about:
        return None
    found = _orca(settings) if about is not _PRUSA else _prusa(settings)
    process, *filaments, _printer = profiles.parents(settings)
    found.profile = values.words(process[0])
    found.based_on = values.words(process[1]) if process[1] != process[0] else None
    types = _types(settings, len(filaments))
    beds = settings.get(_bed(settings)[1] if about is not _PRUSA else "bed_temperature")
    nozzles = settings.get("temperature" if about is _PRUSA else "nozzle_temperature")
    for at, (name, _) in enumerate(filaments):
        if used and at not in used:
            continue
        loaded = Loaded(
            type=values.words(values.at(types, at) or ""),
            profile=values.words(name),
            nozzle=_whole(number(nozzles, _place(settings, nozzles, at))),
            bed=_whole(number(beds, at)),
        )
        if loaded not in found.filaments:
            found.filaments.append(loaded)
    _compare_with_profile(settings, found, about)
    return found


def _types(settings: Settings, count: int) -> list[str]:
    """The material of each filament, also when it is written once for all."""
    types = texts(settings.get("filament_type"))
    return types * count if len(types) == 1 else types


def objects(settings: Settings, own: Iterable[tuple[str, dict[str, str]]]) -> list[ObjectSettings]:
    """The settings that some objects have for themselves, once for those that have the same."""
    found: list[ObjectSettings] = []
    for name, chosen in own:
        kept = {
            key: shown(key, value) for key, value in told({**chosen}).items() if key in settings
        }
        if not kept:
            continue
        same = next((one for one in found if one.settings == kept), None)
        if same is None:
            if len(found) == _MOST_OBJECTS:
                break
            found.append(same := ObjectSettings(names=[], settings=kept))
        if name not in same.names and len(same.names) < _MOST_OBJECTS:
            same.names.append(name)
    return found


def _orca(settings: Settings) -> Slicing:
    way = profiles.one(settings, "support_type")
    supports = _supports(profiles.one(settings, "enable_support"), tree=way.startswith("tree"))
    extras = {
        "ironing": profiles.one(settings, "ironing_type") not in {"", "no ironing"},
        "fuzzy_skin": profiles.one(settings, "fuzzy_skin") not in {"", "none", "disabled_fuzzy"},
        "spiral": profiles.one(settings, "spiral_mode") == "1",
    }
    bed = _bed(settings)[0]
    # A printer that has a single plate is given this one, whatever it is made of.
    single = profiles.one(settings, "support_multi_bed_types") == "0"
    if bed == "smooth" and single:
        bed = None
    return Slicing(
        first_layer=number(settings.get("initial_layer_print_height")),
        seam=_word(settings, "seam_position"),
        walls=_whole(number(settings.get("wall_loops"))),
        top_layers=_whole(number(settings.get("top_shell_layers"))),
        bottom_layers=_whole(number(settings.get("bottom_shell_layers"))),
        infill=number(settings.get("sparse_infill_density")),
        pattern=_word(settings, "sparse_infill_pattern"),
        supports=supports,
        supports_manual="manual" in way,
        supports_angle=_whole(number(settings.get("support_threshold_angle"))) or None,
        supports_on_plate=profiles.one(settings, "support_on_build_plate_only") == "1",
        brim=_brim(settings),
        brim_width=number(settings.get("brim_width")),
        raft=_whole(number(settings.get("raft_layers"))),
        extras=[name for name, on in extras.items() if on],
        bed=bed,
        outer_wall_speed=number(settings.get("outer_wall_speed")) or None,
        infill_speed=number(settings.get("sparse_infill_speed")) or None,
    )


def _prusa(settings: Settings) -> Slicing:
    style = profiles.one(settings, "support_material_style")
    tree = style in {"tree", "organic"}
    width = number(settings.get("brim_width"))
    extras = {
        "ironing": profiles.one(settings, "ironing") == "1",
        "fuzzy_skin": profiles.one(settings, "fuzzy_skin") not in {"", "none"},
        "spiral": profiles.one(settings, "spiral_vase") == "1",
    }
    # Some are a share of another one.
    first = _share(settings, "first_layer_height", "layer_height")
    outer = _share(settings, "external_perimeter_speed", "perimeter_speed")
    return Slicing(
        first_layer=first,
        seam=_word(settings, "seam_position"),
        walls=_whole(number(settings.get("perimeters"))),
        top_layers=_whole(number(settings.get("top_solid_layers"))),
        bottom_layers=_whole(number(settings.get("bottom_solid_layers"))),
        infill=number(settings.get("fill_density")),
        pattern=_word(settings, "fill_pattern"),
        supports=_supports(profiles.one(settings, "support_material"), tree=tree),
        supports_manual=profiles.one(settings, "support_material_auto") == "0",
        supports_angle=_whole(number(settings.get("support_material_threshold"))) or None,
        supports_on_plate=profiles.one(settings, "support_material_buildplate_only") == "1",
        brim=_brim(settings) if width else "none",
        brim_width=width,
        raft=_whole(number(settings.get("raft_layers"))),
        extras=[name for name, on in extras.items() if on],
        outer_wall_speed=outer or None,
        infill_speed=number(settings.get("infill_speed")) or None,
    )


def _compare_with_profile(settings: Settings, found: Slicing, about: dict[str, str]) -> None:
    """What departs from the official profile. PrusaSlicer does not say it."""
    # One entry for each profile, and each of them a list written "a;b".
    changed = {
        name
        for entry in texts(settings.get("different_settings_to_system"))
        for name in entry.split(";")
    }
    # Those that change nothing to what is shown would be a mystery next to it.
    silent = {"brim_width"} if found.brim in {"auto", "none"} else set[str]()
    if found.supports == Supports.NONE:
        silent |= {name for name, subject in about.items() if subject == "supports"}
        silent.discard("enable_support")
    silent |= {temperature for _, temperature in _BEDS.values()} - {_bed(settings)[1]}
    kept = told({name: settings[name] for name in sorted(changed) if name in settings})
    seen = {about[name] for name in kept if name in about and name not in silent}
    found.changed = sorted(seen)
    others = [name for name in kept if name not in about or name in silent]
    found.others = {name: shown(name, kept[name]) for name in others[:_MOST_OTHERS]}


def _bed(settings: Settings) -> tuple[str | None, str]:
    """The plate that was chosen, and the setting with its temperature."""
    return _BEDS.get(profiles.one(settings, "curr_bed_type"), (None, "hot_plate_temp"))


def _place(settings: Settings, found: Value | None, filament: int) -> int:
    """Where the value of a filament is, when each kind of nozzle has its own."""
    owners, owner = parts(settings.get("filament_self_index")), str(filament + 1)
    told = owner in owners and len(owners) == len(parts(found))
    return owners.index(owner) if told else filament


def _brim(settings: Settings) -> str | None:
    kind = _word(settings, "brim_type")
    return _BRIMS.get(kind, kind) if kind else None


def _supports(on: str, *, tree: bool) -> Supports | None:
    if not on:
        return None
    return Supports.NONE if on == "0" else Supports.TREE if tree else Supports.NORMAL


def _share(settings: Settings, name: str, of: str) -> float | None:
    value = number(settings.get(name))
    if value is None or "%" not in profiles.one(settings, name):
        return value
    whole = number(settings.get(of))
    return round(whole * value / 100, 3) if whole else None


def _word(settings: Settings, name: str) -> str | None:
    """The same thing has a new name in OrcaSlicer."""
    word = values.words(profiles.one(settings, name))
    return {"stars": "tri-hexagon", "rear": "back"}.get(word, word) if word else None


def _whole(value: float | None) -> int | None:
    return None if value is None else round(value)
