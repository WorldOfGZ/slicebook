"""Who designed the models in some 3MF files, and under which licence, in a process of its own.

A name is only read when someone asks for it, and nothing of it is kept.

    python -m slicebook.metadata.credits <file> [<file>...]
"""

import re
import sys
from contextlib import suppress
from pathlib import Path
from zipfile import BadZipFile

from pydantic import BaseModel, TypeAdapter

from slicebook.metadata import limit, threemf, values
from slicebook.metadata.xml import Broken

EXTENSIONS = frozenset({".3mf", ".gcode.3mf"})
# "BY-NC-SA" for MakerWorld, "CC BY-NC-SA 4.0" or "CC-BY-NC-SA-4.0" for others.
_CREATIVE = re.compile(r"(?:CC[ -])?(BY(?:-NC)?(?:-SA|-ND)?)(?:[ -](\d\.\d))?", re.IGNORECASE)
_NO_RIGHTS = re.compile(r"CC[ -]?0(?:[ -]1\.0)?", re.IGNORECASE)
_LONGEST = 80


class Credit(BaseModel):
    """What a file says of its model. Empty when it does not say it."""

    designer: str = ""
    license: str = ""


def named(text: str) -> str:
    """A licence, as people write it."""
    words = (values.words(text) or "")[:_LONGEST]
    if _NO_RIGHTS.fullmatch(words):
        return "CC0 1.0"
    if creative := _CREATIVE.fullmatch(words):
        # Sites that leave the number out all mean the last one.
        return f"CC {creative[1].upper()} {creative[2] or '4.0'}"
    return words


def read(path: Path) -> Credit:
    """What the heading of a 3MF says."""
    texts = threemf.heading(path)
    return Credit(
        designer=values.words(texts.get("Designer", "")) or "",
        # The name of the 3MF standard, then the one of Bambu Studio and of those that follow it.
        license=named(texts.get("LicenseTerms", "") or texts.get("License", "")),
    )


def main(paths: list[Path]) -> bytes:
    """One answer for each file, in their order."""
    found: list[Credit] = []
    for path in paths:
        credit = Credit()
        with suppress(BadZipFile, Broken, EOFError, KeyError, OSError, RuntimeError, ValueError):
            credit = read(path)
        found.append(credit)
    return TypeAdapter(list[Credit]).dump_json(found)


if __name__ == "__main__":
    limit.apply()
    sys.stdout.buffer.write(main([Path(one) for one in sys.argv[1:]]))
