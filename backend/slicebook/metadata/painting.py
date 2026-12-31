"""What someone paints on an object in a slicer, which is written on each triangle of its shape.

Filaments, supports, the seam and the fuzzy skin. The names come from src/libslic3r/Format, in
bbs_3mf.cpp for OrcaSlicer and Bambu Studio, and in 3mf.cpp for PrusaSlicer.
"""

import hashlib
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from zipfile import ZipFile

# In a triangle, for all of them but the filaments: here, and here not.
WANTED, REFUSED = 1, 2
# Supports that are printed even when the settings turn them off.
HELD = "held"

_CHUNK = 1024 * 1024
# A large triangle that is painted finely takes some thousands of digits. No tag is as long as this.
_ENDLESS = 4 * _CHUNK
# One of these is in every file with some paint. Most files have none, and are not read further.
_PAINT = (b"paint_", b"slic3rpe:custom_", b"slic3rpe:fuzzy_skin")
_LONGEST = max(map(len, _PAINT))
# The number of a painted filament goes on in the next digit, and once again.
_MORE, _EVEN_MORE = 0b11, 0b1111
# In the geometry: where an object starts, what it is made of, and a painted triangle.
_SHAPE = rb"<object\s([^<>]*+)|<component\s([^<>]*+)"
_BARE = re.compile(_SHAPE)
_MARK = re.compile(
    _SHAPE + rb"|\b(?:paint_|slic3rpe:(?:custom_)?)(color|supports|seam|fuzzy_skin)"
    rb'="([0-9A-Fa-f]*+)"'
)
_ID = re.compile(rb'\bid="(\d+)"')
_PATH, _TARGET = re.compile(rb'\bp:path="/?([^"]*)"'), re.compile(rb'\bobjectid="(\d+)"')
_CORNERS = re.compile(rb'\bv1="(\d+)"\s+v2="(\d+)"\s+v3="(\d+)"')
# Between the start of a triangle and its paint.
_BEFORE = 256


@dataclass
class Paint:
    """What is painted on one object."""

    filaments: set[int] = field(default_factory=set[int])
    # By what it is for and what it asks, a mark that is not the same once it is painted otherwise.
    marks: dict[tuple[str, int], str] = field(default_factory=dict[tuple[str, int], str])


class _Strokes:
    """The painted triangles of one shape."""

    def __init__(self) -> None:
        self.filaments: set[int] = set()
        self.seen: dict[tuple[str, int], hashlib.blake2b] = {}

    def take(self, what: str, code: bytes, corners: bytes) -> None:
        if what == "color":
            self.filaments.update(_leaves(code))
            return
        for asked in {*_leaves(code)} & {WANTED, REFUSED}:
            if (what, asked) not in self.seen:
                self.seen[what, asked] = hashlib.blake2b(digest_size=8)
            self.seen[what, asked].update(corners + b":" + code + b";")


def read(archive: ZipFile, model: str) -> dict[str, Paint]:
    """What is painted on each object, by its number in the model."""
    models = [name for name in archive.namelist() if name.endswith(".model")]
    touched = {name for name in models if any(map(_painted, _chunks(archive, name)))}
    if not touched:
        return {}
    own: dict[tuple[str, str], _Strokes] = {}
    made: dict[str, list[tuple[str, str]]] = {}
    for name in touched | {model} & set(models):
        current = ""
        for shape, component, what, code, corners in _marks(archive, name):
            if shape:
                found = _ID.search(shape)
                current = found[1].decode() if found else ""
            elif component:
                path, target = _PATH.search(component), _TARGET.search(component)
                if name == model and target:
                    where = path[1].decode(errors="replace") if path else model
                    made.setdefault(current, []).append((where, target[1].decode()))
            elif code:
                strokes = own.setdefault((name, current), _Strokes())
                strokes.take(what.decode(), code, corners)
    places = {number: [(name, number)] for name, number in own if name == model}
    for number, components in made.items():
        places.setdefault(number, []).extend(components)
    return {
        number: _together([own[one] for one in at if one in own]) for number, at in places.items()
    }


def _together(parts: list[_Strokes]) -> Paint:
    """An object may be made of several shapes."""
    paint = Paint()
    for part in parts:
        paint.filaments |= part.filaments
        for asked, seen in part.seen.items():
            paint.marks[asked] = paint.marks.get(asked, "") + seen.hexdigest()
    return paint


def _leaves(code: bytes) -> Iterator[int]:
    """What a painted triangle asks for, cut or not: see TriangleSelector::deserialize."""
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


def _painted(text: bytes) -> bool:
    return any(word in text for word in _PAINT)


def _chunks(archive: ZipFile, name: str) -> Iterator[bytes]:
    """A file in pieces that overlap a little: what is looked for may be cut between two."""
    kept = b""
    with archive.open(name) as file:
        while content := file.read(_CHUNK):
            kept += content
            yield kept
            kept = kept[-_LONGEST:]


type _Mark = tuple[bytes, bytes, bytes, bytes, bytes]


def _marks(archive: ZipFile, name: str) -> Iterator[_Mark]:
    rest = b""
    with archive.open(name) as file:
        while content := file.read(_CHUNK):
            # The last mark may go on in the next piece.
            whole, _, rest = (rest + content).rpartition(b"<")
            rest = b"<" + rest if len(rest) < _ENDLESS else b""
            yield from _of(whole)
    yield from _of(rest)


def _of(text: bytes) -> Iterator[_Mark]:
    if not _painted(text):
        for mark in _BARE.finditer(text):
            yield mark[1] or b"", mark[2] or b"", b"", b"", b""
        return
    for mark in _MARK.finditer(text):
        corners = b""
        if mark[4]:
            start = text.rfind(b"<", max(0, mark.start() - _BEFORE), mark.start())
            if start >= 0 and (found := _CORNERS.search(text, start, mark.start())):
                corners = b",".join(found.groups())
        yield mark[1] or b"", mark[2] or b"", mark[3] or b"", mark[4] or b"", corners
