"""What a G-code of Cura says between its movements: its objects, its supports, where it stops.

Other slicers mark both (pieces.py). Cura names the object that it prints, and its scripts leave a
few comments around what they add. The height is only in the movements.
"""

import re

from slicebook.metadata import values
from slicebook.metadata.by_hand import lowest
from slicebook.metadata.details import Stop, StopKind

_MOST = 200
# Cura writes where in this order. "++" never comes back: a line can be as long as its author wants.
_MOVE = rb"G[01](?: F[\d.]++)?(?: X-?[\d.]++)?(?: Y-?[\d.]++)?"
_HEIGHT = rb" Z(\d{1,4}(?:\.\d{1,9})?)"
_MARKS = (
    rb"^(?:;LAYER:(-?\d)"
    rb"|;MESH:([^\n]{1,200})"
    rb"|(;TYPE:CUSTOM-++; Pause|;script: \w{0,40}?PauseAtHeight)"
    # The last ones are those of the printers of BQ, of RepRap, of Prusa, and of OctoPrint.
    rb"|(M600|M0|M25|M226|M601|@pause)\b ?([^;\n]{0,200})"
    rb"|M117 ([^;\n]{1,200})"
    rb"|;TYPE:(SUPPORT)"
    rb"|" + _MOVE + _HEIGHT
)
_ORDINARY = re.compile(_MARKS + rb")", re.MULTILINE)
# After a stop, the first line that lays something down says at which height it goes on.
_AFTER = re.compile(
    _MARKS + rb"(?![^\n]* E)|(G1)(?: F[\d.]++)?(?= [XY])(?: X-?[\d.]++)?(?: Y-?[\d.]++)?"
    rb"(?:" + _HEIGHT + rb")? E)",
    re.MULTILINE,
)
_LAYER, _MESH, _PAUSE, _COMMAND, _SAID, _MESSAGE, _HELD, _RAISED, _LAID, _LAID_AT = range(1, 11)


class Layers:
    """What was read so far."""

    def __init__(self) -> None:
        self.objects: list[str] = []
        self.stops: list[Stop] | None = None
        self.supports = False
        # The layers of a raft are below zero, and they are written as supports.
        self._raft = False
        self._height = 0.0
        # A stop whose height is not known yet, and whether what follows is still about it.
        self._due: Stop | None = None
        self._open = False

    def take(self, text: bytes) -> None:
        """Whole lines."""
        at = 0
        while found := (_AFTER if self._due else _ORDINARY).search(text, at):
            at = found.end()
            if found[_LAYER]:
                self.stops = self.stops or []
                self._open, self._raft = False, found[_LAYER].startswith(b"-")
            elif found[_HELD]:
                self.supports = self.supports or not self._raft
            elif found[_MESH]:
                self._name(found[_MESH])
            elif found[_RAISED]:
                self._height = float(found[_RAISED])
            elif found[_PAUSE]:
                self._stop(StopKind.PAUSE)
            elif found[_COMMAND]:
                self._command(found[_COMMAND], found[_SAID])
            elif found[_MESSAGE]:
                self._say(found[_MESSAGE])
            else:
                self._go_on(found[_LAID_AT])

    def _name(self, name: bytes) -> None:
        said = values.words(name.decode(errors="replace")) or ""
        if said not in {"", "NONMESH", *self.objects} and len(self.objects) < _MOST:
            self.objects.append(said)

    def _stop(self, kind: StopKind) -> None:
        # Before the first layer, it is the start of every print of this printer.
        if self.stops is not None and len(self.stops) < _MOST:
            self._due = self._due or Stop(kind=kind, height=0)
            self._open = True

    def _command(self, name: bytes, said: bytes) -> None:
        self._stop(StopKind.COLOR if name == b"M600" else StopKind.PAUSE)
        if self._due and name == b"M600":
            # It can also be what a pause was told to do.
            self._due.kind = StopKind.COLOR
        elif name == b"M0":
            self._say(said)

    def _say(self, said: bytes) -> None:
        """What the printer shows, when it is about a pause."""
        if self._due and self._open and self._due.kind == StopKind.PAUSE:
            self._due.message = self._due.message or values.words(said.decode(errors="replace"))

    def _go_on(self, height: bytes | None) -> None:
        self._height = float(height) if height else self._height
        if self._due and self.stops is not None:
            self._due.height = round(self._height, 2)
            self.stops.append(self._due)
        self._due = None

    def lowest(self) -> list[Stop] | None:
        """Where it stops, from the lowest height. Nothing when no layer was seen."""
        return None if self.stops is None else lowest(self.stops)
