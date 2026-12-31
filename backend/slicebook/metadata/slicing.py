"""The settings that people look at, in the same words whichever slicer wrote them.

The names and values come from src/libslic3r/PrintConfig.cpp, in OrcaSlicer and in PrusaSlicer.
Bambu Studio, Snapmaker Orca and the others write what OrcaSlicer writes. Those of Cura come from
resources/definitions/fdmprinter.def.json.
"""

import re
from collections.abc import Collection, Iterable
from dataclasses import dataclass

from slicebook.metadata import cura, profiles, values
from slicebook.metadata.details import Loaded, ObjectSettings, Slicing, Supports
from slicebook.metadata.settings import NAMED, PRIVATE, Settings, Value, number, parts, texts
from slicebook.metadata.settings import values as every

_CURA_BED = "material_bed_temperature"
# Neither of these tells how to print.
_LEFT_OUT = re.compile(
    rf"{PRIVATE}|{NAMED}|\w*inherits\w*|different_settings_to_system|filament_ids|"
    r"filament_self_index|\w*extruder_variant\w*|\w*colour\w*|thumbnails\w*|version|\w*_version|"
    # Of Cura: the material is named already, and some are only there for its own window.
    r"cura_\w+|definition|material_(?:brand|guid|id|name|type)",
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
    "seam_slope_type": "seam",
    "print_sequence": "sequence",
    "wall_loops": "walls",
    "wall_generator": "walls",
    "sparse_infill_density": "infill",
    "sparse_infill_pattern": "infill",
    "top_shell_layers": "shells",
    "bottom_shell_layers": "shells",
    "enable_support": "supports",
    "support_type": "supports",
    "support_threshold_angle": "supports",
    "support_on_build_plate_only": "supports",
    "support_top_z_distance": "support_gap",
    "support_interface_top_layers": "support_gap",
    "xy_hole_compensation": "sizes",
    "xy_contour_compensation": "sizes",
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
    "scarf_seam_placement": "seam",
    "complete_objects": "sequence",
    "perimeters": "walls",
    "perimeter_generator": "walls",
    "fill_density": "infill",
    "fill_pattern": "infill",
    "top_solid_layers": "shells",
    "bottom_solid_layers": "shells",
    "support_material": "supports",
    "support_material_auto": "supports",
    "support_material_style": "supports",
    "support_material_threshold": "supports",
    "support_material_buildplate_only": "supports",
    "support_material_contact_distance": "support_gap",
    "support_material_interface_layers": "support_gap",
    "xy_size_compensation": "sizes",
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
_CURA = {
    "filament_type": "filament",
    "layer_height": "layer_height",
    "layer_height_0": "first_layer",
    "adaptive_layer_height_enabled": "adaptive_layers",
    "z_seam_type": "seam",
    "print_sequence": "sequence",
    "wall_line_count": "walls",
    "wall_thickness": "walls",
    "infill_sparse_density": "infill",
    "infill_pattern": "infill",
    "top_layers": "shells",
    "bottom_layers": "shells",
    "top_bottom_thickness": "shells",
    "support_enable": "supports",
    "support_structure": "supports",
    "support_type": "supports",
    "support_angle": "supports",
    "support_z_distance": "support_gap",
    "support_top_distance": "support_gap",
    "hole_xy_offset": "sizes",
    "xy_offset": "sizes",
    "adhesion_type": "brim",
    "brim_width": "brim",
    "brim_location": "brim",
    "ironing_enabled": "ironing",
    "magic_fuzzy_skin_enabled": "fuzzy_skin",
    "magic_spiralize": "spiral",
    "material_print_temperature": "nozzle",
    "material_bed_temperature": "bed",
    "speed_wall_0": "outer_wall_speed",
    "speed_infill": "infill_speed",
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
# For OrcaSlicer, then for PrusaSlicer, then for Cura.
_SEQUENCES = {
    "by layer": "layer",
    "by object": "object",
    "0": "layer",
    "1": "object",
    "all_at_once": "layer",
    "one_at_a_time": "object",
}
_OF_SUPPORTS = {"supports", "support_gap"}
_CORRECTION = re.compile(r"-?\d{1,3}(?:\.\d{1,9})?")
_BRIMS = {
    "auto_brim": "auto",
    "brim_ears": "ears",
    "inner_only": "inner",
    "no_brim": "none",
    "outer_and_inner": "both",
    "outer_only": "outer",
    "painted": "painted",
}
# For Cura, with what a G-code does not say: which kind of supports, and where the brim is.
_KINDS = ("", "normal", "tree")
_HELD = {("False", kind): Supports.NONE for kind in _KINDS} | {
    ("True", ""): Supports.ON,
    ("True", "normal"): Supports.NORMAL,
    ("True", "tree"): Supports.TREE,
}
_PLACES = {"": "on", "everywhere": "both", "inside": "inner", "outside": "outer"}
_UNDER = {("brim", place): word for place, word in _PLACES.items()} | {
    (kind, place): "none" for kind in ("none", "raft", "skirt") for place in _PLACES
}
# The same thing has another name elsewhere.
_WORDS = {
    "stars": "tri-hexagon",
    "trihexagon": "tri-hexagon",
    "rear": "back",
    "shortest": "nearest",
}
# What turns supports on.
_HOLDING = {"enable_support", "support_enable"}


@dataclass
class Chosen:
    """What an object of a project has for itself, everywhere or between two heights in mm."""

    name: str
    settings: dict[str, str]
    bottom: float | None = None
    top: float | None = None


def subjects(settings: Settings) -> dict[str, str]:
    """What each setting is about, in the words of the slicer that wrote them. Empty for others."""
    if "wall_loops" in settings:
        return _ORCA | {temperature: "bed" for _, temperature in _BEDS.values()}
    if "perimeters" in settings:
        return _PRUSA
    return _CURA if cura.DEFINITION in settings else {}


def told(settings: Settings) -> Settings:
    """Those that tell how to print."""
    return {name: value for name, value in settings.items() if not _LEFT_OUT.fullmatch(name)}


def shown(name: str, value: Value | None) -> str | None:
    """A value for someone to read, or nothing when it is a program or a page of numbers."""
    text = ", ".join(filter(None, every(value)))
    unreadable = "gcode" in name or "\n" in text or "\\n" in text or len(text) > _LONGEST
    return None if unreadable else text


def describe(settings: Settings, used: Collection[int] | None = None) -> Slicing | None:
    """The settings of a file. ``used`` are the filaments that it prints with, from 0."""
    about = subjects(settings)
    if not about:
        return None
    if about is _PRUSA:
        found, nozzle, bed = _prusa(settings), "temperature", "bed_temperature"
    elif about is _CURA:
        found, nozzle, bed = _cura(settings), "material_print_temperature", _CURA_BED
        # Only those that print are there.
        used = None
    else:
        found, nozzle, bed = _orca(settings), "nozzle_temperature", _bed(settings)[1]
    process, *filaments, _printer = profiles.parents(settings)
    found.profile = values.words(process[0])
    found.based_on = values.words(process[1]) if process[1] != process[0] else None
    types = _types(settings, len(filaments))
    beds, nozzles = settings.get(bed), settings.get(nozzle)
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


def objects(settings: Settings, own: Iterable[Chosen]) -> list[ObjectSettings]:
    """The settings that some objects have for themselves, once for those that have the same."""
    found: list[ObjectSettings] = []
    for one in own:
        kept = {
            key: shown(key, value)
            for key, value in told({**one.settings}).items()
            if key in settings
        }
        if not kept:
            continue
        this = ObjectSettings(names=[], bottom=one.bottom, top=one.top, settings=kept)
        same = next((each for each in found if _alike(each, this)), None)
        if same is None:
            if len(found) == _MOST_OBJECTS:
                break
            found.append(same := this)
        if one.name not in same.names and len(same.names) < _MOST_OBJECTS:
            same.names.append(one.name)
    return found


def _alike(one: ObjectSettings, other: ObjectSettings) -> bool:
    return (one.settings, one.bottom, one.top) == (other.settings, other.bottom, other.top)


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
        scarf=profiles.one(settings, "seam_slope_type") not in {"", "none"},
        sequence=_SEQUENCES.get(profiles.one(settings, "print_sequence")),
        walls=_whole(number(settings.get("wall_loops"))),
        generator=_word(settings, "wall_generator"),
        top_layers=_whole(number(settings.get("top_shell_layers"))),
        bottom_layers=_whole(number(settings.get("bottom_shell_layers"))),
        infill=number(settings.get("sparse_infill_density")),
        pattern=_word(settings, "sparse_infill_pattern"),
        supports=supports,
        supports_manual="manual" in way,
        supports_angle=_whole(number(settings.get("support_threshold_angle"))) or None,
        supports_on_plate=profiles.one(settings, "support_on_build_plate_only") == "1",
        support_gap=number(settings.get("support_top_z_distance")),
        support_interface=_whole(number(settings.get("support_interface_top_layers"))),
        holes=_correction(settings, "xy_hole_compensation"),
        outside=_correction(settings, "xy_contour_compensation"),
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
    # One for both: a hole gets smaller by what the outside gets larger.
    size = _correction(settings, "xy_size_compensation")
    return Slicing(
        first_layer=first,
        seam=_word(settings, "seam_position"),
        scarf=profiles.one(settings, "scarf_seam_placement") not in {"", "nowhere"},
        sequence=_SEQUENCES.get(profiles.one(settings, "complete_objects")),
        walls=_whole(number(settings.get("perimeters"))),
        generator=_word(settings, "perimeter_generator"),
        top_layers=_whole(number(settings.get("top_solid_layers"))),
        bottom_layers=_whole(number(settings.get("bottom_solid_layers"))),
        infill=number(settings.get("fill_density")),
        pattern=_word(settings, "fill_pattern"),
        supports=_supports(profiles.one(settings, "support_material"), tree=tree),
        supports_manual=profiles.one(settings, "support_material_auto") == "0",
        supports_angle=_whole(number(settings.get("support_material_threshold"))) or None,
        supports_on_plate=profiles.one(settings, "support_material_buildplate_only") == "1",
        support_gap=number(settings.get("support_material_contact_distance")),
        support_interface=_whole(number(settings.get("support_material_interface_layers"))),
        holes=-size if size else None,
        outside=size,
        brim=_brim(settings) if width else "none",
        brim_width=width,
        raft=_whole(number(settings.get("raft_layers"))),
        extras=[name for name, on in extras.items() if on],
        outer_wall_speed=outer or None,
        infill_speed=number(settings.get("infill_speed")) or None,
    )


def _cura(settings: Settings) -> Slicing:
    """The same for Cura. A G-code only has what was changed: the rest stays unknown."""
    settings = {name: value for name, value in settings.items() if not _formula(settings, name)}

    def word(name: str) -> str:
        return profiles.one(settings, name)

    def first(*names: str) -> float | None:
        found = (number(settings.get(name)) for name in names)
        return next((one for one in found if one is not None), None)

    extras = {
        "adaptive_layers": "adaptive_layer_height_enabled",
        "ironing": "ironing_enabled",
        "fuzzy_skin": "magic_fuzzy_skin_enabled",
        "spiral": "magic_spiralize",
    }
    raft = _whole(first(cura.RAFT))
    if raft is None and word("adhesion_type") not in {"", "raft"}:
        raft = 0
    walls = _whole(first("wall_line_count"))
    top, bottom = _whole(first("top_layers")), _whole(first("bottom_layers"))
    # A hole also gets smaller by what the outside gets larger.
    outside = _correction(settings, "xy_offset")
    holes = round((_correction(settings, "hole_xy_offset") or 0) - (outside or 0), 3)
    return Slicing(
        partial=cura.PARTIAL in settings,
        first_layer=first("layer_height_0"),
        seam=_word(settings, "z_seam_type"),
        sequence=_SEQUENCES.get(word("print_sequence")),
        walls=walls,
        wall_thickness=first("wall_thickness") if walls is None else None,
        top_layers=top,
        bottom_layers=bottom,
        shell_thickness=first("top_bottom_thickness") if None in {top, bottom} else None,
        infill=first("infill_sparse_density"),
        pattern=_word(settings, "infill_pattern"),
        supports=_HELD.get((word("support_enable"), word("support_structure"))),
        supports_angle=_whole(first("support_angle")) or None,
        supports_on_plate=word("support_type") == "buildplate",
        support_gap=first("support_top_distance", "support_z_distance"),
        holes=holes or None,
        outside=outside,
        brim=_UNDER.get((word("adhesion_type"), word("brim_location"))),
        brim_width=first("brim_width"),
        raft=raft,
        extras=[name for name, setting in extras.items() if word(setting) == "True"],
        outer_wall_speed=first("speed_wall_0") or None,
        infill_speed=first("speed_infill") or None,
    )


def _formula(settings: Settings, name: str) -> bool:
    return profiles.one(settings, name).startswith("=")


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
        silent |= {name for name, subject in about.items() if subject in _OF_SUPPORTS}
        silent -= _HOLDING
    if not found.scarf:
        silent.add("seam_slope_type")
    if not found.holes and not found.outside:
        silent |= {name for name, subject in about.items() if subject == "sizes"}
    silent |= {temperature for _, temperature in _BEDS.values()} - {_bed(settings)[1]}
    if about is _CURA:
        # What only another extruder has is not shown, nor what a G-code leaves to be worked out.
        silent |= {
            name for name in about if not profiles.one(settings, name) or _formula(settings, name)
        }
    kept = told({name: settings[name] for name in sorted(changed) if name in settings})
    seen = {about[name] for name in kept if name in about and name not in silent}
    if found.raft and "adhesion_type" in kept:
        seen = seen - {"brim"} | {"raft"}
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


def _correction(settings: Settings, name: str) -> float | None:
    """What sizes are corrected by, more or less. Nothing when it is zero, as it often is."""
    found = _CORRECTION.match(profiles.one(settings, name))
    return (float(found[0]) or None) if found else None


def _word(settings: Settings, name: str) -> str | None:
    """The same thing has a new name in OrcaSlicer."""
    word = values.words(profiles.one(settings, name))
    return _WORDS.get(word, word) if word else None


def _whole(value: float | None) -> int | None:
    return None if value is None else round(value)
