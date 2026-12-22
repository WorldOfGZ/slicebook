"""The changelog as data: what each version changed.

Its format is fixed: ``scripts/changelog_release.py`` writes it, and a test reads the real one. A
tag is made before its entries leave ``[Unreleased]``: in the file of a version, they are the ones
of that version.
"""

import re
from dataclasses import dataclass, field
from datetime import date

GROUPS = {"Features": "features", "Fixes": "fixes", "Breaking changes": "breaking"}
_NOTHING = "None."
_HEADING = re.compile(r"^## (?:\[Unreleased\]|v?(\d+\.\d+\.\d+) \((\d{4}-\d{2}-\d{2})\))$")
_NUMBER = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)")
# A link to another file of the repository.
_INSIDE = re.compile(r"\]\((?!https?:|mailto:|#)([^)\s]+)\)")


@dataclass(frozen=True)
class Release:
    """A version, and what it changed. Each entry is a line of Markdown, in English."""

    version: str
    date: date | None = None
    features: list[str] = field(default_factory=list)
    fixes: list[str] = field(default_factory=list)
    breaking: list[str] = field(default_factory=list)


def number(version: str) -> tuple[int, ...]:
    """What to compare. A development version comes before every other."""
    found = _NUMBER.match(version)
    return tuple(int(part) for part in found.groups()) if found else (0, 0, 0)


def read(text: str, version: str, day: date | None = None, site: str = "") -> list[Release]:
    """The releases of the changelog of a version, the last one first.

    ``site`` is where links to other files of the repository lead.
    """
    found: list[Release] = []
    entries: list[str] | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("## "):
            entries = None
            heading = _HEADING.match(line)
            if heading:
                named, written = heading.groups()
                when = date.fromisoformat(written) if written else day
                found.append(Release(named or version, when))
        elif line.startswith("### "):
            group = GROUPS.get(line[4:])
            entries = getattr(found[-1], group) if group and found else None
        elif entries is not None and line.startswith("- "):
            entries.append(line[2:])
        elif entries and line:
            entries[-1] += f" {line}"
    for release in found:
        for group in GROUPS.values():
            own: list[str] = getattr(release, group)
            own[:] = [_INSIDE.sub(rf"]({site}/\1)", one) for one in own if one != _NOTHING]
    # Between two versions, nothing may be waiting.
    return [one for one in found if one.features or one.fixes or one.breaking]
