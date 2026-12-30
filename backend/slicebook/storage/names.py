"""Names that stay valid wherever a library may be read: Linux, Windows, macOS, NFS, SMB.

A name sent by a browser is never used as it comes. Two names that only differ by their case are
the same name, because they are on Windows and on most network shares.
"""

import re
import unicodedata
from collections.abc import Callable

# A folder name takes at most 255 bytes on most systems, and a version adds "v001_".
_MAX_BYTES = 100
_FORBIDDEN = re.compile(r'[<>:"/\\|?*]')
_RESERVED = re.compile(r"(con|prn|aux|nul|conin\$|conout\$|(com|lpt)[0-9])(\..*)?", re.IGNORECASE)
_ACCENTS = re.compile("[\u0300-\u036f]")
# The slicers use two extensions for a sliced 3MF, which is not a mesh.
_DOUBLE = ".gcode.3mf"
_MAX_EXTENSION = 12


def split(name: str) -> tuple[str, str]:
    """The name and its extension, with the dot: ("plate", ".gcode.3mf")."""
    if name.lower().endswith(_DOUBLE):
        cut = len(name) - len(_DOUBLE)
        return name[:cut], name[cut:]
    stem, dot, extension = name.rpartition(".")
    if not stem or not extension.isalnum() or len(extension) > _MAX_EXTENSION:
        return name, ""
    return stem, dot + extension


def key(name: str) -> str:
    """What two names have in common when a share cannot tell them apart."""
    return unicodedata.normalize("NFC", name).casefold()


def clean(name: str, fallback: str) -> str:
    """The same name without what some system refuses, cut to a safe length."""
    # Bidirectional marks and the like can make a name read as another one.
    spaced = " ".join(unicodedata.normalize("NFC", name).split())
    visible = "".join(character for character in spaced if _is_visible(character))
    stem, extension = split(_FORBIDDEN.sub("-", visible))
    # A leading dot hides a file, a leading underscore is for the folders of the application.
    stem = _shorten(stem.lstrip("._ "), _MAX_BYTES - len(extension.encode())).rstrip(". ")
    result = (stem or fallback) + extension
    return f"_{result}" if _RESERVED.fullmatch(result) else result


def slug(title: str, fallback: str) -> str:
    """A title as a name: "Desk lamp, v2" gives "desk-lamp-v2"."""
    plain = _ACCENTS.sub("", unicodedata.normalize("NFKD", title))
    words = re.findall(r"\w+", unicodedata.normalize("NFC", plain).lower().replace("_", " "))
    return clean("-".join(words), fallback)


def ascii_only(name: str) -> str:
    """A name for programs that only read plain letters: "Été 2.3mf" gives "Ete_2.3mf"."""
    plain = _ACCENTS.sub("", unicodedata.normalize("NFKD", name)).encode("ascii", "ignore").decode()
    stem, extension = split(plain)
    return (re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("_.") or "file") + extension


def free(name: str, taken: Callable[[str], bool]) -> str:
    """``name``, or the first of "name-2", "name-3"... that is not taken."""
    stem, extension = split(name)
    candidate, count = name, 1
    while taken(candidate):
        count += 1
        candidate = f"{stem}-{count}{extension}"
    return candidate


class Given:
    """Names given one after the other, each of them once.

    The same one can be asked for thousands of times: it goes on from where it was.
    """

    def __init__(self) -> None:
        self._taken: set[str] = set()
        self._counts: dict[str, int] = {}

    def has(self, name: str) -> bool:
        """Whether it is taken."""
        return key(name) in self._taken

    def give(self, name: str) -> str:
        """``name``, or the first of "name-2", "name-3"... that is not taken."""
        stem, extension = split(name)
        candidate, count = name, self._counts.get(key(name), 1)
        while self.has(candidate):
            count += 1
            candidate = f"{stem}-{count}{extension}"
        self._counts[key(name)] = count
        self._taken.add(key(candidate))
        return candidate


def _is_visible(character: str) -> bool:
    return unicodedata.category(character)[0] != "C"


def _shorten(text: str, size: int) -> str:
    return text.encode()[:size].decode(errors="ignore")
