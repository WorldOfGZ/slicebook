"""What changes between the settings of two files, in a process of its own.

All of them are looked at, and not only those that the interface knows. Nothing of it is kept.

    python -m slicebook.metadata.compare <file> <extension> <file before> <its extension>
"""

import sys
from pathlib import Path

from slicebook.metadata import bgcode, cura, gcode, limit, profiles, slicing, threemf, ufp
from slicebook.metadata.details import Comparison, SettingChange
from slicebook.metadata.settings import Settings, Value, values

_MOST = 200
_READERS = {
    ".gcode": gcode.options,
    ".gco": gcode.options,
    ".bgcode": bgcode.options,
    ".ufp": ufp.options,
}
_PROJECTS = frozenset({".3mf", ".gcode.3mf"})
EXTENSIONS = _PROJECTS | _READERS.keys()

type Heights = tuple[float, float]
# By the name of an object, and the part of its height when it is not for all of it.
type Own = dict[tuple[str, Heights], dict[str, str]]
_ALL: Heights = (0, 0)


# The settings of a file, then those of some of its objects, which a G-code cannot tell.
type Told = tuple[Settings, Own | None]


def _read(path: Path, extension: str) -> Told:
    if extension not in _PROJECTS:
        return _READERS[extension](path), None
    settings, objects = threemf.options(path)
    own: Own = {}
    for one in objects:
        kept = {key: value for key, value in one.settings.items() if key in settings}
        if not kept:
            continue
        # Copies of an object have its name.
        number, unique = 1, one.name
        heights = (one.bottom or 0, one.top) if one.top else _ALL
        while (unique, heights) in own and len(own) < _MOST:
            number += 1
            unique = f"{one.name} ({number})"
        own[unique, heights] = kept
    return settings, own


def _same(now: Value | None, before: Value | None) -> bool:
    """Whether a slicer does the same with both. Some write 0.20 where others write 0.2."""
    left, right = values(now), values(before)
    if left == right:
        return True
    try:
        return [float(one) for one in left] == [float(one) for one in right]
    except ValueError:
        return False


def _names(now: Settings, before: Settings) -> list[str]:
    """The settings that can be compared.

    A newer slicer has some that the older one had not: they are no change of anyone. But two files
    of Cura that only hold what was changed from a profile tell something by what they leave out.
    """
    both = now.keys() & before.keys()
    if cura.PARTIAL in both:
        both |= {
            name
            for one in (now, before)
            for name in profiles.one(one, "different_settings_to_system").split(";")
        }
    return sorted(slicing.told({**before, **now}).keys() & both)


def compare(now: Told, before: Told) -> Comparison:
    """The settings that differ between two files."""
    (settings, own), (older, own_before) = now, before
    about = slicing.subjects(settings)
    if not about or about != slicing.subjects(older):
        return Comparison(comparable=False)
    changes: list[SettingChange] = []

    def look(
        name: str,
        new: Value | None,
        old: Value | None,
        owner: str | None = None,
        heights: Heights = _ALL,
    ) -> None:
        if not _same(new, old):
            everywhere = heights == _ALL
            changes.append(
                SettingChange(
                    name=name,
                    subject=None if owner else about.get(name),
                    object=owner,
                    bottom=None if everywhere else heights[0],
                    top=None if everywhere else heights[1],
                    before=slicing.shown(name, old),
                    after=slicing.shown(name, new),
                )
            )

    for name in _names(settings, older):
        look(name, settings.get(name), older.get(name))
    if own is None or own_before is None:
        own = own_before = {}
    for one in sorted(own.keys() | own_before.keys()):
        new, old = own.get(one, {}), own_before.get(one, {})
        for name in sorted(slicing.told({**new, **old})):
            # Without one of its own, an object has the setting of the others.
            after, was = new.get(name, settings.get(name)), old.get(name, older.get(name))
            look(name, after, was, *one)
    return Comparison(
        comparable=True,
        partial=cura.PARTIAL in settings and cura.PARTIAL in older,
        changes=changes[:_MOST],
        more=max(0, len(changes) - _MOST),
    )


def main(path: Path, extension: str, before: Path, extension_before: str) -> str:
    """Return the comparison as JSON."""
    return compare(_read(path, extension), _read(before, extension_before)).model_dump_json()


if __name__ == "__main__":
    limit.apply()
    limit.answer(main(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), sys.argv[4]))
