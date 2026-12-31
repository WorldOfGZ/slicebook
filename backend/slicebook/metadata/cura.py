"""What the files of Cura say of their settings: a G-code, a project, and the ".ufp" of UltiMaker.

- A G-code only holds what was changed from its profile, in comments at its end. What it does not
  say stays unknown: nobody can tell it without Cura.
- A project holds the profiles, the materials and the definition of the printer, whose formulas are
  worked out here (cura_project.py).
- A .ufp holds the value of every setting.

All of them become the same thing: settings with the names of Cura, one value for each extruder that
prints, and next to them the names of the profiles, the materials and what was changed, written as
OrcaSlicer does (settings.py). The rest of the application then reads them as any other.
"""

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any
from zipfile import ZipFile

from slicebook.metadata import values
from slicebook.metadata.settings import LONGEST_NAME, Settings, number
from slicebook.metadata.xml import Attributes, parse

# In all the settings of Cura, and in no other: the kind of printer.
DEFINITION = "definition"
# When someone gave its name to the profile.
OWN = "cura_own_profile"
# When a file only says what was changed.
PARTIAL = "cura_partial"
# How many layers of a raft there are. No setting of Cura says it.
RAFT = "cura_raft_layers"
MOST_EXTRUDERS = 32
# In bytes. The definition of a printer has some 600 000 of them, and nothing else is as long.
_LIMIT = 8 * 1024 * 1024

_SECTION = re.compile(r"\[([\w ]{1,40})\]")
_WRITTEN = re.compile(r"^;SETTING_\d{1,3} (.*)$", re.MULTILINE)
_ESCAPED = re.compile(r"\\(.)")
# "Fast #2" is the official profile "Fast", in a list where it is already.
_AGAIN = re.compile(r" #\d{1,4}$")
# Without the number of an extruder, it is the one that prints, which can change.
_NOZZLE = re.compile(r"^M10[49] S([1-9]\d{1,2})\b", re.MULTILINE)
_BED = re.compile(r"^M1[49]0 S(\d{1,3})\b", re.MULTILINE)
# The layers of a raft are below the first one.
_BELOW = re.compile(r"^;LAYER:(-\d{1,3})$", re.MULTILINE)
_BY = re.compile(
    r"^;(?:Generated with Cura_SteamEngine|GENERATOR\.NAME:Cura_SteamEngine\n;GENERATOR\.VERSION:)"
    r" ?([\w.+-]{1,40})",
    re.MULTILINE,
)
# For most printers, then for those of UltiMaker, where it is a volume.
_LENGTHS = re.compile(r"^;Filament used: ([^\n]{1,1000})$", re.MULTILINE)
_VOLUME = re.compile(
    r"^;EXTRUDER_TRAIN\.(\d{1,2})\.MATERIAL\.VOLUME_USED:(\d{1,9}(?:\.\d{1,9})?)$", re.MULTILINE
)
# What the script "Display Info on LCD" writes, which comes with Cura.
_USED = re.compile(r"^; {1,4}Filament used: ([\d.]{1,30})m \(([\d.]{1,30})g\)$", re.MULTILINE)
_PRINTER = re.compile(r"^;TARGET_MACHINE\.NAME:([^\n]{1,200}?) / [^\n]*$", re.MULTILINE)
_TYPE = re.compile(r"^; {1,4}Filament Type: ([^\n;]{0,60})$", re.MULTILINE)
_FIRST = re.compile(r"^;Initial Layer Height: (\d{1,2}\.\d{1,3})$", re.MULTILINE)
_KIND = re.compile(r"^;Base Quality Name {0,4}: '([^'\n]{1,80})'$", re.MULTILINE)
_NAMED = {"brand", "color", "color_code", "diameter", "GUID", "label", "material"}

type Container = dict[str, dict[str, str]]


@dataclass
class Material:
    """What an extruder is loaded with."""

    type: str = ""
    name: str = ""
    color: str = ""
    # What tells it from any other one.
    guid: str = ""
    # Its settings, for the printer that was looked for.
    settings: dict[str, str] = field(default_factory=dict[str, str])


@dataclass
class Profile:
    """The one that was chosen, and the official one that it comes from when it is not."""

    name: str
    parent: str = ""
    # Whether someone named it. A G-code can say so, without its official one.
    own: bool = False
    # The name of the printer, then of its kind.
    printer: tuple[str, str] = ("", "")


def container(text: str) -> Container:
    """The sections of a file of Cura, which are written "name = value"."""
    found: dict[str, dict[str, list[str]]] = {}
    section: dict[str, list[str]] = {}
    value: list[str] = []
    for line in text.split("\n"):
        if title := _SECTION.fullmatch(line):
            section = found.setdefault(title[1], {})
        # What goes on from the line before starts with a space: a program for the printer.
        elif line[:1].isspace():
            value.append(line.strip())
        elif line:
            name, _, first = line.partition("=")
            value = [first.strip()]
            if len(name) <= LONGEST_NAME:
                section[name.strip()] = value
    return {
        title: {name: "\n".join(value) for name, value in section.items()}
        for title, section in found.items()
    }


def written(
    kind: str,
    profile: Profile,
    extruders: Sequence[Mapping[str, object]],
    changed: Iterable[str],
    materials: Sequence[Material] = (),
) -> Settings:
    """Settings that the rest of the application can read.

    ``extruders`` hold the settings of each one that prints, and ``kind`` is that of the printer.
    """
    found: Settings = {}
    for name in sorted({name for one in extruders for name in one if len(name) <= LONGEST_NAME}):
        each = [_text(one.get(name, "")) for one in extruders]
        found[name] = each[0] if len(set(each)) == 1 else each
    layers = [number(found.get(f"raft_{which}_layers")) for which in ("interface", "surface")]
    if found.get("adhesion_type") == "raft" and None not in layers:
        # And the one that touches the bed, which has no setting.
        found[RAFT] = str(1 + round(sum(one or 0 for one in layers)))
    loaded = [*materials] or [Material()] * len(extruders)
    if profile.own:
        found[OWN] = "1"
    found |= {
        DEFINITION: kind,
        "print_settings_id": profile.name,
        "filament_settings_id": [one.name for one in loaded],
        "printer_settings_id": profile.printer[0],
        "inherits_group": [profile.parent, *("" for _ in loaded), profile.printer[1]],
        "different_settings_to_system": [";".join(sorted(changed))],
        "filament_colour": [one.color for one in loaded],
    }
    # Unknown, and not nothing.
    return found | ({"filament_type": [one.type for one in loaded]} if materials else {})


def _text(value: object) -> str:
    text = json.dumps(value) if isinstance(value, (dict, list)) else str(value)
    # Some lists of angles are written "[ ]", and "[45,-45]".
    return text.replace(" ", "").replace(",", ", ") if text.startswith("[") else text


def official(name: str) -> str:
    """A name without the number that Cura gives to what it has already."""
    return _AGAIN.sub("", name)


def wrote(content: str) -> str | None:
    """The version of Cura that a G-code comes from, or nothing when it is of another slicer."""
    found = _BY.search(content)
    return found[1] if found else None


def pairs(content: str) -> dict[str, str]:
    """What the script "Display Info on LCD" adds, under the names that other slicers use.

    Alone, Cura only gives the length of the filaments.
    """
    told = _USED.findall(content)
    if not told:
        return {}
    printer = _PRINTER.search(content)
    return {
        "filament used": ", ".join(length for length, _ in told),
        "filament used [g]": ", ".join(weight for _, weight in told),
        "filament_type": ";".join(_TYPE.findall(content)),
        # It also adds the name that someone gave to the printer.
        **({"target_machine.name": printer[1]} if printer else {}),
    }


def used(content: str) -> set[int]:
    """The extruders that print, from 0. Empty when nothing says it."""
    volumes = _VOLUME.findall(content)
    lengths = _LENGTHS.search(content)
    each = enumerate(values.numbers(lengths[1])) if lengths else []
    return {int(at) for at, volume in volumes if float(volume)} | {at for at, one in each if one}


def of_gcode(content: str) -> Settings:
    """What was changed from the profile, and the little that the movements say."""
    whole, each = _changes(content)
    about, common = whole.get("general", {}), whole.get("values", {})
    printing = used(content)
    extruders: list[dict[str, str]] = [
        {**common, **one.get("values", {})}
        for at, one in enumerate(each)
        if not printing or at in printing
    ] or [{**common}]
    changed = {name for one in extruders for name in one}
    # The first layer has temperatures of its own.
    beginning = content.partition("\n;LAYER:2\n")[0]
    if degrees := _BED.findall(beginning):
        for one in extruders:
            one["material_bed_temperature"] = degrees[-1]
    if len(each) <= 1 and len(printing) <= 1 and (degrees := _NOZZLE.findall(beginning)):
        extruders[0]["material_print_temperature"] = degrees[-1]
    if below := {*_BELOW.findall(content)}:
        extruders[0][RAFT] = str(len(below))
    if first := _FIRST.search(content):
        extruders[0].setdefault("layer_height_0", first[1])
    name, kind = about.get("name", ""), _KIND.search(content)
    if name and not _AGAIN.search(name):
        profile = Profile(name, kind[1] if kind else "", own=True)
    else:
        profile = Profile(official(name) or (kind[1] if kind else ""))
    types = [Material(type=one.strip()) for one in _TYPE.findall(content)]
    materials = types if len(types) == len(extruders) else []
    found = written(about.get(DEFINITION, ""), profile, extruders, changed, materials)
    return {**found, PARTIAL: "1"}


def _changes(content: str) -> tuple[Container, list[Container]]:
    """What was changed for the printer, then for each extruder."""
    joined = "".join(_WRITTEN.findall(content))
    ends = {"n": "\n", "r": "\r"}
    try:
        told: Any = json.loads(_ESCAPED.sub(lambda one: ends.get(one[1], one[1]), joined))
        each = told.get("extruder_quality", [])[:MOST_EXTRUDERS]
        return container(told["global_quality"]), [container(one) for one in each]
    # Nothing was, or it is cut short.
    except AttributeError, KeyError, RecursionError, TypeError, ValueError:
        return {}, []


def material(content: bytes, machine: str = "") -> Material:
    """What a file says of a material, with its settings for one printer and its nozzle.

    ``machine`` is what follows the name of the file in the identifier of a material, such as
    "ultimaker_s5_AA_0.4".
    """
    found = Material()
    named: dict[str, str] = {}
    key = said = ""
    # For whom the settings are: 0 for all, 1 for this printer, 2 for this nozzle, None for others.
    scopes: list[int | None] = [0]

    def start(tag: str, attributes: Attributes) -> None:
        nonlocal key, said
        key, said = attributes.get("key", ""), ""
        if tag in {"machine", "buildplate"}:
            scopes.append(None)
        elif tag == "machine_identifier" and _fits(attributes.get("product", ""), machine):
            scopes[-1] = 1
        elif tag == "hotend":
            nozzle = attributes.get("id", "").replace(" ", "_")
            scopes.append(2 if scopes[-1] and machine.endswith("_" + nozzle) else None)

    def text(characters: str) -> None:
        nonlocal said
        if len(said) < LONGEST_NAME:
            said += characters

    def end(tag: str) -> None:
        if tag in {"machine", "buildplate", "hotend"}:
            scopes.pop()
        elif tag in _NAMED:
            named[tag] = said.strip()
        elif scopes[-1] is not None and tag == "setting" and key in _OF_MATERIALS:
            found.settings[_OF_MATERIALS[key]] = said.strip()
        elif scopes[-1] is not None and tag == "cura:setting" and len(key) <= LONGEST_NAME:
            found.settings[key] = {"yes": "True", "no": "False"}.get(said.strip(), said.strip())

    parse(content, start, text, end)
    found.type = values.words(named.get("material", "")) or ""
    found.color, found.guid = named.get("color_code", ""), named.get("GUID", "")
    if "diameter" in named:
        found.settings["material_diameter"] = named["diameter"]
    # As Cura shows it: "Generic PLA", "Ultimaker Blue PLA".
    color, brand = named.get("color", "Generic"), named.get("brand", "")
    called = named.get("label") or (found.type if color == "Generic" else f"{color} {found.type}")
    found.name = values.words(called if called.startswith(brand) else f"{brand} {called}") or ""
    return found


# From XmlMaterialProfile.py.
_OF_MATERIALS = {
    "print temperature": "default_material_print_temperature",
    "heated bed temperature": "default_material_bed_temperature",
    "standby temperature": "material_standby_temperature",
    "print cooling": "cool_fan_speed",
    "retraction amount": "retraction_amount",
    "retraction speed": "retraction_speed",
    "adhesion tendency": "material_adhesion_tendency",
    "surface energy": "material_surface_energy",
    "build volume temperature": "build_volume_temperature",
    "anti ooze retract position": "material_anti_ooze_retracted_position",
    "anti ooze retract speed": "material_anti_ooze_retraction_speed",
    "break preparation position": "material_break_preparation_retracted_position",
    "break preparation speed": "material_break_preparation_speed",
    "break preparation temperature": "material_break_preparation_temperature",
    "break position": "material_break_retracted_position",
    "flush purge speed": "material_flush_purge_speed",
    "flush purge length": "material_flush_purge_length",
    "end of filament purge speed": "material_end_of_filament_purge_speed",
    "end of filament purge length": "material_end_of_filament_purge_length",
    "maximum park duration": "material_maximum_park_duration",
    "no load move factor": "material_no_load_move_factor",
    "break speed": "material_break_speed",
    "break temperature": "material_break_temperature",
}


def _fits(product: str, machine: str) -> bool:
    """Whether a printer is the one that was looked for. "Ultimaker S5" is "ultimaker_s5"."""
    name = product.lower().replace(" ", "_")
    return bool(name) and (machine == name or machine.startswith(name + "_"))


def take(archive: ZipFile, name: str, most: int | None = None) -> bytes:
    """One of the files of an archive, unless it is there to fill the memory."""
    most = most or _LIMIT
    with archive.open(name) as file:
        content = file.read(most + 1)
    if len(content) > most:
        raise ValueError("too large once unpacked")
    return content
