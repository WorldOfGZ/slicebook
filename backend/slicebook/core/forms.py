"""A form with a file in it, read while it arrives.

Slicers send a whole file at once, as an old web page does. It can be larger than the memory of the
server, so it is given piece by piece, and what comes around it has to be short.
"""

import re
from collections.abc import Callable

# The words around a file: its name, and a few answers.
_LONGEST = 8 * 1024
_MOST = 20
_BOUNDARY = re.compile(
    r'multipart/form-data\s*;.*\bboundary=(?:"([^"]{1,200})"|([^\s;"]{1,200}))', re.I
)
_NAME = re.compile(rb'[;\s]name="([^"]*)"', re.I)
_FILENAME = re.compile(rb'[;\s]filename="((?:\\.|[^"\\])*)"', re.I)


class Malformed(ValueError):
    """What arrives is not a form."""


def boundary_of(content_type: str) -> bytes:
    """What separates the parts of a form."""
    found = _BOUNDARY.match(content_type)
    if found is None:
        raise Malformed("Not a form")
    return (found[1] or found[2]).encode()


class Form:
    """Give it the bytes as they come. The first file goes to ``keep``, the rest to ``fields``."""

    def __init__(self, boundary: bytes, keep: Callable[[bytes], None]) -> None:
        self.fields: dict[str, str] = {}
        self.filename: str | None = None
        self.done = False
        self._keep = keep
        self._mark = b"\r\n--" + boundary
        # The first mark has no line before it.
        self._waiting = bytearray(b"\r\n")
        self._in_heading = False
        self._field: str | None = None
        self._in_file = False

    def feed(self, data: bytes) -> None:
        """Read what can be, and keep the rest until more comes."""
        if self.done:
            return
        self._waiting += data
        while self._advance():
            pass

    def _advance(self) -> bool:
        return self._read_heading() if self._in_heading else self._read_content()

    def _read_heading(self) -> bool:
        end = self._waiting.find(b"\r\n\r\n")
        if (len(self._waiting) if end < 0 else end) > _LONGEST:
            raise Malformed("A heading that is too long")
        if end < 0:
            return False
        heading = bytes(self._waiting[:end])
        del self._waiting[: end + 4]
        self._in_heading = False
        name, filename = _NAME.search(heading), _FILENAME.search(heading)
        self._in_file = filename is not None and self.filename is None
        self._field = _words(name[1]) if name and filename is None else None
        if self._in_file and filename:
            self.filename = _plain(_words(filename[1]))
        if self._field is not None:
            self.fields[self._field] = ""
        if len(self.fields) > _MOST:
            raise Malformed("Too many words around the file")
        return True

    def _read_content(self) -> bool:
        at = self._waiting.find(self._mark)
        if at < 0:
            # The end may be the start of a mark.
            self._give(len(self._waiting) - len(self._mark) + 1)
            return False
        self._give(at)
        after = len(self._mark)
        if len(self._waiting) < after + 2:
            return False
        follows = bytes(self._waiting[after : after + 2])
        if follows not in {b"\r\n", b"--"}:
            raise Malformed("A mark in the middle of a line")
        del self._waiting[: after + 2]
        self.done = follows == b"--"
        self._in_heading = not self.done
        return self._in_heading

    def _give(self, length: int) -> None:
        if length <= 0:
            return
        content = bytes(self._waiting[:length])
        del self._waiting[:length]
        if self._in_file:
            self._keep(content)
        elif self._field is not None:
            self.fields[self._field] += content.decode(errors="replace")
            if len(self.fields[self._field]) > _LONGEST:
                raise Malformed("Too many words around the file")


def _words(written: bytes) -> str:
    try:
        return written.decode()
    except UnicodeDecodeError:
        return written.decode("latin-1")


def _plain(name: str) -> str:
    """A name without what protects its quotes, nor the folders before it."""
    whole = re.sub(r"\\(.)", r"\1", name.replace("%22", '"'))
    return re.split(r"[/\\]", whole)[-1]
