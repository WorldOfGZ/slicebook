"""The settings of a project of Cura, which has nowhere the value of all of them.

It holds what they come from. For the printer, then for each of its extruders, a list of containers
goes from what was changed last to the definition of the printer, and the first one that has a
setting wins. Most settings are formulas over others (formulas.py). The rules are those of
ContainerStack.py in Uranium, then of GlobalStack.py and ExtruderStack.py in Cura.
"""

import json
import re
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from typing import Any
from zipfile import ZipFile

from slicebook.metadata import cura, values
from slicebook.metadata.by_hand import Item, lowest
from slicebook.metadata.cura import Container, Material, Profile, official
from slicebook.metadata.details import Stop, StopKind
from slicebook.metadata.formulas import Function, Known, Unknown, literal, work_out
from slicebook.metadata.settings import LONGEST_NAME, Settings, number
from slicebook.metadata.xml import Attributes, parse

VERSION = "Cura/version.ini"

_FILE = re.compile(r"Cura/(.+)\.(inst\.cfg|global\.cfg|extruder\.cfg|def\.json|xml\.fdm_material)")
# What the containers of a list are for, by their place in it.
_USER, _CHANGES, _INTENT, _QUALITY, _MATERIAL, _VARIANT, _MACHINE = map(str, range(7))
_LAST = "7"
_MINE = (_USER, _CHANGES)
_MOST_SETTINGS = 3000
# Values to work out. A printer with two extruders has some 4000 of them.
_MOST_VALUES = 100_000

# The kinds of settings whose value is a word.
_WORDS = {"str", "enum", "extruder", "optional_extruder"}

type _Definitions = dict[str, dict[str, Any]]
# None for the printer, otherwise the number of an extruder.
type _Whose = int | None


class _Files:
    """The files of a project, by the identifier of what they hold."""

    def __init__(self, archive: ZipFile) -> None:
        self._archive = archive
        self.names = {
            (match[2], match[1]): name
            for name in archive.namelist()
            if (match := _FILE.fullmatch(name))
        }

    def read(self, kind: str, identifier: str) -> bytes:
        """The content of a file, or nothing when it is not there: "empty_intent" never is."""
        name = self.names.get((kind, identifier))
        return cura.take(self._archive, name) if name else b""

    def container(self, kind: str, identifier: str) -> Container:
        return cura.container(self.read(kind, identifier).decode(errors="replace"))

    def every(self, kind: str) -> list[Container]:
        return [self.container(kind, name) for found, name in self.names if found == kind]

    def definitions(self, identifier: str) -> tuple[str, _Definitions]:
        """The name of a printer and its settings, or those that only an extruder has."""
        told = json.loads(self.read("def.json", identifier) or b"{}")
        found: _Definitions = {}
        _gather(told.get("settings", {}), found)
        return str(told.get("name", "")), found

    def material(self, identifier: str) -> Material:
        """The name of its file, then the printer and the nozzle that it is for."""
        files = [name for kind, name in self.names if kind == "xml.fdm_material"]
        known = [name for name in files if f"{identifier}_".startswith(f"{name}_")]
        if not known:
            return Material()
        name = max(known, key=len)
        return cura.material(self.read("xml.fdm_material", name), identifier[len(name) + 1 :])


def _gather(told: Mapping[str, Any], found: _Definitions) -> None:
    """Settings are inside of each other, as the interface of Cura shows them."""
    waiting: list[Iterator[tuple[str, Any]]] = [iter(told.items())]
    while waiting:
        name, one = next(waiting[-1], ("", None))
        if one is None:
            waiting.pop()
        elif isinstance(one, dict) and len(name) <= LONGEST_NAME:
            if len(found) == _MOST_SETTINGS:
                raise ValueError("more settings than Cura has")
            children = one.get("children", {})
            found[name] = {**found.get(name, {}), **one}
            if isinstance(children, dict):
                waiting.append(iter(children.items()))


class _Stack:
    """The containers of a printer, or of one of its extruders."""

    def __init__(self, files: _Files, about: Container) -> None:
        places = about.get("containers", {})
        self.containers: dict[str, dict[str, str]] = {}
        self.names: dict[str, str] = {}
        for place in (_USER, _CHANGES, _INTENT, _QUALITY, _VARIANT, _MACHINE):
            one = files.container("inst.cfg", places.get(place, ""))
            self.containers[place] = one.get("values", {})
            self.names[place] = one.get("general", {}).get("name", "")
        self.material = files.material(places.get(_MATERIAL, ""))
        self.containers[_MATERIAL] = self.material.settings
        self.definition = places.get(_LAST, "")
        self.title, self.definitions = files.definitions(self.definition)

    def asked(self, name: str) -> str | None:
        """What the first of the containers says of a setting."""
        found = (self.containers[place].get(name) for place in sorted(self.containers))
        return next((one for one in found if one is not None), None)

    def changed(self) -> set[str]:
        """What someone changed, in a profile or on the way."""
        return {name for place in _MINE for name in self.containers[place]}


class _Project:
    """Works out the value of each setting, for each extruder.

    Where a formula is read from matters: the names in it are those of the extruder that asked
    first, and some settings are always those of another extruder. ``_at`` says it as ``root`` and
    ``limit``.
    """

    def __init__(self, archive: ZipFile) -> None:
        files = _Files(archive)
        whole = next(iter(files.every("global.cfg")), {})
        self.name = whole.get("general", {}).get("name", "")
        self.printer = _Stack(files, whole)
        self.extruders: dict[int, _Stack] = {}
        for one in files.every("extruder.cfg")[: cura.MOST_EXTRUDERS]:
            about = one.get("metadata", {})
            position = about.get("position", "")
            if re.fullmatch(r"\d{1,2}", position) and about.get("enabled") != "False":
                self.extruders[int(position)] = _Stack(files, one)
        self._known: dict[tuple[object, ...], Known | None] = {}
        self._resolving: set[str] = set()
        self._functions: dict[str, Function] = {
            "anyExtruderWithMaterial": lambda _name: str(self.first),
            "defaultExtruderPosition": lambda: str(self.first),
            "extruderValue": self._of_extruder,
            "extruderValues": lambda name: [self._own(one, name) for one in sorted(self.extruders)],
            "resolveOrValue": lambda name: self.value(None, name),
        }

    def profile(self) -> Profile:
        """The profile that was chosen, and the printer, with the official name of both."""
        own, name = (official(self.printer.names[one]) for one in (_CHANGES, _QUALITY))
        name_of_printer, kind = official(self.name), self.printer.title
        printer = name_of_printer, "" if name_of_printer in kind else kind
        return Profile(own or name, name if own else "", own=bool(own), printer=printer)

    def known(self, whose: _Whose, name: str) -> Known | None:
        """The same as ``value``, and nothing when it cannot be worked out."""
        try:
            return self.value(whose, name)
        except Unknown:
            return None

    @property
    def first(self) -> int:
        """The extruder that prints when nobody chose one."""
        return min(self.extruders, default=0)

    def value(self, whose: _Whose, name: str) -> Known:
        """A setting, as Cura shows it for an extruder, or for the printer."""
        if whose is None or not self._each(name):
            return self._at(None, None, name)
        return self._at(whose, self._limit(whose, name), name)

    def _each(self, name: str) -> bool:
        """Whether each extruder can have its own value."""
        about = self.printer.definitions.get(name, {})
        return str(about.get("settable_per_extruder")) != "False"

    def _limit(self, whose: _Whose, name: str) -> _Whose:
        """The only extruder that a setting is for, if there is one."""
        asked = self.printer.definitions.get(name, {}).get("limit_to_extruder")
        if asked is None:
            return None
        found = str(self._told(asked, "extruder", lambda other: self.value(whose, other)))
        return int(found) if found.isdecimal() and int(found) in self.extruders else None

    def _at(self, root: _Whose, limit: _Whose, name: str) -> Known:
        def work() -> Known:
            if root is not None and self._each(name):
                return self._read(root if limit is None else limit, name, look)
            resolve = self.printer.definitions.get(name, {}).get("resolve")
            if resolve and name not in self._resolving and name not in self.printer.changed():
                self._resolving.add(name)
                try:
                    return self._told(resolve, self._kind(name), look)
                finally:
                    self._resolving.discard(name)
            owner = self._limit(None, name) if self._each(name) else None
            return self._read(None, name, look) if owner is None else self.value(owner, name)

        def look(other: str) -> Known:
            return self._at(root, limit, other)

        return self._once((root, limit, name, name in self._resolving), work)

    def _own(self, whose: int, name: str) -> Known:
        """What an extruder has, whatever the printer makes of it."""

        def work() -> Known:
            return self._read(whose, name, lambda other: self.value(whose, other))

        return self._once((whose, name), work)

    def _of_extruder(self, number: Known, name: str) -> Known:
        """The function "extruderValue", which gives words without capitals."""
        asked = int(str(number))
        found = self._own(asked if asked in self.extruders else self.first, name)
        return found.lower() if isinstance(found, str) else found

    def _once(self, about: tuple[object, ...], work: Callable[[], Known]) -> Known:
        """Work out a value a single time. One that depends on itself is unknown."""
        if about not in self._known:
            if len(self._known) == _MOST_VALUES:
                raise ValueError("more to work out than Cura has")
            self._known[about] = None
            with suppress(Unknown):
                self._known[about] = work()
        found = self._known[about]
        if found is None:
            raise Unknown
        return found

    def _read(self, whose: _Whose, name: str, look: Callable[[str], Known]) -> Known:
        """The first container that has a setting, then the definition of the printer."""
        for stack in [self.printer] if whose is None else [self.extruders[whose], self.printer]:
            about = stack.definitions.get(name, {})
            for said in (stack.asked(name), about.get("value"), about.get("default_value")):
                if said is not None:
                    return self._told(said, self._kind(name), look)
        raise Unknown

    def _kind(self, name: str) -> str:
        return str(self.printer.definitions.get(name, {}).get("type", ""))

    def _told(self, said: object, kind: str, look: Callable[[str], Known]) -> Known:
        """A value as the files write it, where everything is text, or the formula that gives it."""
        text = str(said)
        if text.startswith("="):
            return work_out(text[1:], look, self._functions)
        if kind == "bool":
            return text in {"True", "true", "yes", "Yes"}
        return text if kind in _WORDS else literal(text)


@dataclass
class Model:
    """The objects of a project, and what it says of itself."""

    # Those that someone looks at in Cura, a place without supports among them.
    objects: list[Item] = field(default_factory=list[Item])
    # The names of those that are printed.
    printed: list[str] = field(default_factory=list[str])
    extruders: set[int] = field(default_factory=set[int])
    texts: dict[str, str] = field(default_factory=dict[str, str])
    # Where the picture of each painted object is in the archive, by its number.
    pictures: dict[str, str] = field(default_factory=dict[str, str])


@dataclass
class Shape:
    """An object of the model, with what someone chose for it in Cura."""

    name: str = ""
    own: dict[str, str] = field(default_factory=dict[str, str])
    # The objects that it is made of, and where.
    parts: list[tuple[str, str]] = field(default_factory=list[tuple[str, str]])
    # What leads to the picture that was painted on it.
    group: str = ""

    def on(self, setting: str) -> bool:
        return self.own.get(setting) == "True"


# An object that is not printed: what it is for, then what it is called in other slicers.
_TOOLS = {"anti_overhang_mesh": "support_blocker", "support_mesh": "support_mesh"}
# The same, for those that only change the others.
_CHANGERS = ("infill_mesh", "cutting_mesh")
# What Cura keeps with an object and that tells nothing of how it is printed.
_KEPT = {"drop_to_buildplate", "print_order", "extruder_nr", *_TOOLS}
_CURA = "cura:"
_MOST_OBJECTS = 1000
_CHUNK = 1024 * 1024
# In bytes, without the shapes. A project with a thousand objects has less.
_MOST_KEPT = 4 * 1024 * 1024
# Where nearly all of a model is: shapes, and where each corner is in the picture that was painted.
_LONG = re.compile(rb"<(?:(mesh)\b|((?:\w{1,20}:)?texture2dgroup)\b([^<>]*+)>)")
_LONGEST_TAG = 256
# In the triangles of a shape: its group of corners, which leads to its picture.
_GROUP = re.compile(rb' pid="(\d{1,9})"')


def skeleton(archive: ZipFile, name: str) -> bytes:
    """A model without its shapes: a few lines, where it had hundreds of thousands.

    What leads to a picture stays: the group of a painted shape, and the picture of each group.
    """
    kept, rest, end, looking = bytearray(), b"", b"", False
    with archive.open(name) as file:
        while content := file.read(_CHUNK):
            rest, at = rest + content, 0
            while True:
                if end:
                    found = rest.find(end, at)
                    until = found if found >= 0 else len(rest)
                    if looking and (group := _GROUP.search(rest, at, until)):
                        kept += b'<mesh pid="' + group[1] + b'"/>'
                        looking = False
                    if found < 0:
                        # The start of the end may be there.
                        at = max(at, len(rest) - len(end))
                        break
                    at, end = found + len(end), b""
                elif shape := _LONG.search(rest, at):
                    kept += rest[at : shape.start()]
                    at, end = shape.end(), b"</" + (shape[1] or shape[2]) + b">"
                    looking = bool(shape[1])
                    if shape[2]:
                        kept += b"<texture2dgroup" + shape[3].rstrip(b"/") + b"/>"
                else:
                    last = max(at, len(rest) - _LONGEST_TAG)
                    kept += rest[at:last]
                    at = last
                    break
            rest = rest[at:]
            if len(kept) > _MOST_KEPT:
                raise ValueError("too much around the shapes")
    return bytes(kept + rest)


def model(archive: ZipFile, name: str) -> Model:
    """Read the objects that are on the bed."""
    shapes: dict[str, Shape] = {}
    placed: list[tuple[str, str]] = []
    groups: dict[str, str] = {}
    paths: dict[str, str] = {}
    found = Model()
    current: Shape | None = None
    said = ""

    def start(tag: str, attributes: Attributes) -> None:
        nonlocal current, said
        said = attributes.get("name", "")[:LONGEST_NAME] if tag == "metadata" else ""
        place = attributes.get("objectid", ""), attributes.get("transform", "")
        if tag == "object":
            current = shapes[attributes.get("id", "")] = Shape(attributes.get("name", ""))
        elif tag == "component" and current:
            current.parts.append(place)
        elif tag == "mesh" and current:
            current.group = attributes.get("pid", "")
        elif tag == "texture2dgroup":
            groups[attributes.get("id", "")] = attributes.get("texid", "")
        elif tag.endswith("texture2d"):
            paths[attributes.get("id", "")] = attributes.get("path", "").lstrip("/")
        elif tag == "build":
            current = None
        elif tag == "item":
            placed.append(place)

    def text(characters: str) -> None:
        if said:
            where = current.own if current else found.texts
            where[said] = (where.get(said, "") + characters)[:LONGEST_NAME]

    parse(skeleton(archive, name), start, text)
    for shape in shapes.values():
        shape.own = {
            key.removeprefix(_CURA): value.strip()
            for key, value in shape.own.items()
            if key.startswith(_CURA)
        }
    for which, _ in placed:
        _stand(found, shapes, which)
    for one in found.objects:
        if path := paths.get(groups.get(_group(shapes, one.number), "")):
            found.pictures[one.number] = path
    return found


def _group(shapes: Mapping[str, Shape], which: str) -> str:
    """Of the object, or of its own shape once it has something else with it."""
    own = (shapes.get(part) for part, _ in shapes[which].parts)
    apart = (one.group for one in own if one and not one.name and not _tool(one))
    return shapes[which].group or next(filter(None, apart), "")


def _stand(found: Model, shapes: Mapping[str, Shape], first: str) -> None:
    """Add what stands somewhere on the bed: an object, or several that move together."""
    waiting, seen = [first], set[str]()
    while waiting and len(found.objects) < _MOST_OBJECTS:
        which = waiting.pop()
        shape = shapes.get(which)
        if shape is None or which in seen:
            continue
        seen.add(which)
        own = {key: value for key, value in shape.own.items() if key not in _KEPT}
        this = Item(which, {**own, "name": shape.name})
        tool = _tool(shape)
        if tool:
            this.parts.append((tool, {}))
        alone = not shape.parts
        for part, place in shape.parts:
            one = shapes.get(part)
            if one is None:
                continue
            if kind := _tool(one):
                this.parts.append((kind, {"matrix": place}))
            elif one.name:
                waiting.append(part)
            else:
                # Its own shape, which is apart as soon as it has something else with it.
                alone = True
        if not alone:
            continue
        found.objects.append(this)
        if not tool and not any(map(shape.on, _CHANGERS)):
            found.printed.append(shape.name)
        if (extruder := shape.own.get("extruder_nr", "")).isdecimal():
            found.extruders.add(int(extruder[:4]))


def _tool(shape: Shape) -> str | None:
    return next((kind for setting, kind in _TOOLS.items() if shape.on(setting)), None)


def version(archive: ZipFile) -> str | None:
    """The version of Cura that wrote a project."""
    if VERSION not in archive.namelist():
        return None
    told = cura.container(cura.take(archive, VERSION).decode(errors="replace"))
    return told.get("versions", {}).get("cura_version", "")


def settings(archive: ZipFile, printing: Iterable[int]) -> Settings:
    """The value of every setting that can be worked out, for the extruders that print."""
    project = _Project(archive)
    names = [
        name
        for name, about in project.printer.definitions.items()
        if about.get("type") != "category"
    ]
    whole = {name: value for name in names if (value := project.known(None, name)) is not None}
    used = {one for one in printing if one in project.extruders} or {project.first}
    if whole.get("support_enable"):
        used |= {one for name in _HOLDING if (one := _extruder(whole.get(name))) is not None}
    used = sorted(used & project.extruders.keys())
    extruders = [
        {name: value for name in names if (value := project.known(one, name)) is not None}
        for one in used
    ] or [whole]
    stacks = [project.printer, *(project.extruders[one] for one in used)]
    changed = {name for one in stacks for name in one.changed()}
    materials = [project.extruders[one].material for one in used]
    kind = project.printer.definition
    return cura.written(kind, project.profile(), extruders, changed, materials)


_HOLDING = ("support_infill_extruder_nr", "support_roof_extruder_nr")


def _extruder(value: Known | None) -> int | None:
    return int(str(value)) if str(value).isdecimal() else None


# How a script is written among the others, where the end of a line is escaped.
_LINE_END = "\\\\\\n"
_NUMBER = re.compile(r"\d{1,4}(?:\.\d{1,3})?")
_SCRIPTS = re.compile(r"^\[", re.MULTILINE)


def stops(archive: ZipFile, chosen: Settings) -> list[Stop] | None:
    """What the scripts of a project ask for. Nothing when a height cannot be told from here."""
    whole = next(iter(_Files(archive).every("global.cfg")), {})
    written = whole.get("metadata", {}).get("post_processing_scripts", "")
    found: list[Stop] = []
    for script in _SCRIPTS.split(written)[1:_MOST_SETTINGS]:
        for name, asked in cura.container("[" + script.replace(_LINE_END, "\n")).items():
            told = _pauses(asked, chosen) if name == "PauseAtHeight" else None
            if name == "FilamentChange" and asked.get("enable_filament_change") != "False":
                layers = asked.get("layer_number", "").split(",")
                told = [(StopKind.COLOR, _after(chosen, one, -1), None) for one in layers]
            for kind, height, message in told or ():
                if height is None:
                    return None
                found.append(Stop(kind=kind, height=height, message=message))
    return lowest(found)


type _Asked = tuple[StopKind, float | None, str | None]


def _pauses(asked: Mapping[str, str], chosen: Settings) -> list[_Asked]:
    if asked.get("enable_pause_at_height") == "False":
        return []
    message = values.words(asked.get("display_text", ""))
    if asked.get("pause_at") == "height":
        found = _NUMBER.fullmatch(asked.get("pause_height", ""))
        return [(StopKind.PAUSE, round(float(found[0]), 2) if found else None, message)]
    layers = asked.get("pause_layer", "").split(",")
    return [(StopKind.PAUSE, _after(chosen, one, 0), message) for one in layers]


def _after(chosen: Settings, layer: str, more: int) -> float | None:
    """Up to where the layer goes that is printed after a stop. ``layer`` is counted from 1."""
    first, each = (number(chosen.get(name)) for name in ("layer_height_0", "layer_height"))
    uneven = chosen.get("adaptive_layer_height_enabled") != "False" or cura.RAFT in chosen
    asked = _NUMBER.fullmatch(layer.strip())
    if first is None or each is None or uneven or asked is None:
        return None
    return round(first + (float(asked[0]) + more) * each, 2)
