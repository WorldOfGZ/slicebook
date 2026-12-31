"""What a G-code holds between its movements: objects, supports, and where it stops.

The objects are told apart for a printer that can leave one out (docs/adr/0038).

Slicers mark where each object starts and stops, for the printers that can skip one that came
loose: Klipper (EXCLUDE_OBJECT_*), Marlin and those of Prusa (M486), and comments in OrcaSlicer,
PrusaSlicer and Bambu Studio. What is extruded between two marks is the weight of the object.
Nothing else says it.
"""

import re
import time
from collections import defaultdict
from collections.abc import Callable, Iterator, Mapping
from typing import Protocol

from slicebook.metadata import values
from slicebook.metadata.by_hand import lowest
from slicebook.metadata.details import Piece, Plate, Point, Stop, StopKind
from slicebook.metadata.settings import Settings, texts

_CHUNK = 4 * 1024 * 1024
# In seconds. What the file says of the print matters more.
PATIENCE = 20
# More than anyone would tell apart, and too much to send with every page.
_MOST = 200
_CORNERS = 32
_LINE = re.compile(
    rb"^(?:"
    # Every movement that lays filament down. Slicers write where before how much.
    # There are no spaces in those of a binary G-code. "++" and "?+" never come back: without a
    # space to end a number, each part of it would be tried again.
    rb"G[0-3](?!\d) ?+(?:X(-?[\d.]++) ?+)?+(?:Y(-?[\d.]++) ?+)?+[^;\n]*?E(-?[\d.]+)"
    rb"|G92(?!\d)[^;\n]*?E(-?[\d.]+)"
    rb"|(M8[23])\b"
    rb"|EXCLUDE_OBJECT_(START|DEFINE) NAME='?([^\s']+)([^\n]*)"
    rb"|(EXCLUDE_OBJECT_END)"
    rb"|; printing object ([^\n]+)"
    rb"|; start printing object, unique label id: (\d+)"
    rb"|(; stop printing object)"
    # What is laid down, how high, and what someone asked for there. Bambu Studio adds a space.
    rb"|;(?:TYPE:| FEATURE: )([^\n]{0,40})"
    rb"|;(?:Z:| Z_HEIGHT: )(\d{1,4}(?:\.\d{1,9})?)"
    rb"|; ?(PAUSE_PRINT|COLOR_CHANGE|CUSTOM_GCODE)[^\n]*(?:\nM117 ([^\n]{0,200}))?"
    # The number of an object, below zero at its end, and its name once and for all.
    rb"|M486 (?:S(-?\d+)(?: A([^\n]+))?|A([^\n]+))"
    rb")",
    re.MULTILINE,
)
_STOPS = {
    b"PAUSE_PRINT": StopKind.PAUSE,
    b"COLOR_CHANGE": StopKind.COLOR,
    b"CUSTOM_GCODE": StopKind.GCODE,
}
_CORNER = re.compile(rb"\[\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\]")
_POINT = re.compile(r"\s*(-?\d+(?:\.\d+)?)x(-?\d+(?:\.\d+)?)\s*")
# What slicers put after a name: "arm.stl id:0 copy 1", "arm.stl_id_0_copy_1".
_ADDED = re.compile(r"[ _]id[:_](\d+)[ _]copy[ _](\d+)$", re.IGNORECASE)
# "arm.stl (Instance 2)", or "arm_stl_(Instance_2)" for Klipper, which has no dots either.
_INSTANCE = re.compile(r"[ _]\(Instance[ _]\d+\)$")
_FORMATS = "3mf|amf|drc|obj|ply|step|stl|stp|svg"
_EXTENSION = re.compile(rf"\.(?:{_FORMATS})$", re.IGNORECASE)
_WITHOUT_DOT = re.compile(rf"_({_FORMATS})(?=$|_\(Instance_\d+\)$)", re.IGNORECASE)


class Readable(Protocol):
    """A file, or what is read as one."""

    def read(self, size: int, /) -> bytes:
        """What comes next, and nothing at the end."""
        ...


class _Reading:
    """What was read so far."""

    def __init__(self) -> None:
        self.lengths: defaultdict[str, float] = defaultdict(float)
        self.total = 0.0
        self.names: dict[str, str] = {}
        self.outlines: dict[str, list[Point]] = {}
        # What was laid down of an object that has no outline: left, top, right, bottom.
        self.reach: dict[str, tuple[float, float, float, float]] = {}
        self.current = ""
        # Unknown until the slicer says something of it.
        self.supports: bool | None = None
        self.stops: list[Stop] | None = None
        self._height = 0.0
        # Klipper calls an object by a name of its own, which has no spaces.
        self._klipper = self._comments = False
        self._said = ""
        self._relative = True
        self._last = 0.0

    def take(self, text: bytes) -> None:
        """Whole lines."""
        for found in _LINE.finditer(text):
            kind = found.lastindex
            if kind == _LAID:
                self._lay(found)
            elif found[_TYPE] is not None:
                self.supports = self.supports or found[_TYPE].lower().startswith(b"support")
            elif found[_HEIGHT]:
                self._height = round(float(found[_HEIGHT]), 2)
                self.stops = self.stops or []
            elif found[_STOP]:
                self._stop(_STOPS[found[_STOP]], found[_MESSAGE])
            else:
                self._mark(found)

    def _lay(self, found: re.Match[bytes]) -> None:
        position = float(found[_LAID])
        length = position if self._relative else position - self._last
        self._last = position
        self.total += length
        if not self.current:
            return
        self.lengths[self.current] += length
        if length > 0 and found[1] and found[2] and not self._klipper:
            x, y = float(found[1]), float(found[2])
            left, top, right, bottom = self.reach.get(self.current) or (x, y, x, y)
            # Nearly every line stays inside of what is known: there are millions of them.
            if not (left < x < right and top < y < bottom):
                self.reach[self.current] = min(left, x), min(top, y), max(right, x), max(bottom, y)

    def _mark(self, found: re.Match[bytes]) -> None:
        if found[4]:
            self._last = float(found[4])
        elif found[5]:
            self._relative = found[5] == b"M83"
        elif found[6]:
            self._klipper = True
            name = _text(found[7])
            label = name.upper()
            if found[6] == b"START":
                self._start(label, self._said or _WITHOUT_DOT.sub(r".\1", name))
            elif outline := [_point(x, y) for x, y in _CORNER.findall(found[8])]:
                self.outlines[label] = outline
        elif found[10]:
            self._comments = True
            self._said = _text(found[10])
            if not self._klipper:
                self._start(self._said, self._said)
        elif found[11]:
            if not self._klipper and not self._comments:
                self._start(_text(found[11]), "")
        elif found[_NUMBER] or found[_NAME]:
            if not self._klipper and not self._comments:
                self._number(found)
        # Where Klipper has its own marks, the comments around them say nothing more.
        elif found[9] or not self._klipper:
            self.current = ""

    def _number(self, found: re.Match[bytes]) -> None:
        """Prusa gives each object a number, and says its name before the print starts."""
        if number := _text(found[_NUMBER] or b""):
            self.current = "" if number.startswith("-") else number
        name = _text(found[_NAME] or found[_NUMBERED] or b"").strip('"')
        if self.current:
            self.names[self.current] = name or self.names.get(self.current, "")

    def _stop(self, kind: StopKind, message: bytes | None) -> None:
        """Only once its height is known, and as many as anyone would read."""
        if self.stops is not None and len(self.stops) < _MOST:
            said = values.words(_text(message or b"")) if kind == StopKind.PAUSE else None
            self.stops.append(Stop(kind=kind, height=self._height, message=said))

    def _start(self, label: str, name: str) -> None:
        self.current = label
        self.names.setdefault(label, name)


# The groups of what is looked for.
_LAID = 3
_TYPE, _HEIGHT, _STOP, _MESSAGE = 13, 14, 15, 16
_NUMBER, _NUMBERED, _NAME = 17, 18, 19


def describe(  # noqa: PLR0913 - a plate, its G-code, and what is known of both
    plate: Plate,
    file: Readable,
    *,
    metres: float,
    names: Mapping[str, str] | None = None,
    until: float | None = None,
    also: Callable[[bytes], None] | None = None,
) -> None:
    """Add to a plate what its G-code says of it.

    ``metres`` are those of the whole plate, ``names`` those of the labels of Bambu Studio. Nothing
    is added when reading takes too long: a part would be wrong. ``also`` is given all of the file,
    in whole lines.
    """
    until = until or time.monotonic() + PATIENCE
    reading = _Reading()
    for text in _lines(file):
        reading.take(text)
        if also:
            also(text)
        if time.monotonic() > until:
            return
    plate.pieces = _pieces(reading, plate.grams, metres, names or {})
    if reading.supports is not None:
        plate.supports = reading.supports
    plate.stops = reading.stops if reading.stops is None else lowest(reading.stops)


def _pieces(
    reading: _Reading, grams: float | None, metres: float, names: Mapping[str, str]
) -> list[Piece]:
    """The objects, in the order of the slicer."""
    whole = metres * 1000 or reading.total
    found = [
        Piece(
            label=label,
            name=named(name or names.get(label, "")),
            grams=round(length / whole * grams, 2) if grams and whole > 0 else None,
            outline=_outline(reading, label),
        )
        for label, name in sorted(reading.names.items(), key=_rank)
        if (length := reading.lengths[label]) > 0
    ]
    return found if len(found) <= _MOST else []


def _rank(one: tuple[str, str]) -> tuple[int, int]:
    """Printers go from one object to the closest one: another order for each plate."""
    label, _name = one
    if added := _ADDED.search(label):
        return int(added[1]), int(added[2])
    return (int(label), 0) if label.isdecimal() else (0, 0)


def bed(settings: Settings) -> list[Point]:
    """The corners of the bed, or the points of a round one."""
    for name in ("printable_area", "bed_shape"):
        points = [
            (float(point[1]), float(point[2]))
            for text in texts(settings.get(name))
            for part in text.split(",")
            if (point := _POINT.fullmatch(part))
        ]
        if len(points) > 2:  # noqa: PLR2004 - a line has no inside
            return _fewer(points)
    return []


def named(text: str) -> str:
    """The name of an object without what slicers add to it."""
    return values.words(_EXTENSION.sub("", _INSTANCE.sub("", _ADDED.sub("", text)))) or ""


def _lines(file: Readable) -> Iterator[bytes]:
    rest = b""
    while content := file.read(_CHUNK):
        whole, _, rest = (rest + content).rpartition(b"\n")
        yield whole
    yield rest


def _text(found: bytes) -> str:
    return found.decode(errors="replace").strip()


def _point(x: bytes, y: bytes) -> Point:
    return round(float(x), 1), round(float(y), 1)


def _outline(reading: _Reading, label: str) -> list[Point]:
    if known := reading.outlines.get(label):
        return _fewer(known)
    if not (reach := reading.reach.get(label)):
        return []
    left, top, right, bottom = (round(one, 1) for one in reach)
    return [(left, top), (right, top), (right, bottom), (left, bottom)]


def _fewer(points: list[Point]) -> list[Point]:
    """Without the last corner when it is the first one again, and with no more than needed."""
    if len(points) > 1 and points[0] == points[-1]:
        points = points[:-1]
    step = max(1, len(points) / _CORNERS)
    return [points[int(at * step)] for at in range(min(len(points), _CORNERS))]
