"""What changes between the settings of two files, in a process of its own.

All of them are looked at, and not only those that the interface knows. Nothing of it is kept.

    python -m slicebook.metadata.compare <file> <extension> <file before> <its extension>
"""

import sys
from pathlib import Path

from slicebook.metadata import bgcode, gcode, limit, slicing, threemf
from slicebook.metadata.details import Comparison, SettingChange
from slicebook.metadata.settings import Settings, Value, values

_MOST = 200
_READERS = {".gcode": gcode.options, ".gco": gcode.options, ".bgcode": bgcode.options}
_PROJECTS = frozenset({".3mf", ".gcode.3mf"})
EXTENSIONS = _PROJECTS | _READERS.keys()

type Own = dict[str, dict[str, str]]


def _read(path: Path, extension: str) -> tuple[Settings, Own]:
    """The settings of a file, then those of some of its objects."""
    if extension not in _PROJECTS:
        return _READERS[extension](path), {}
    settings, objects = threemf.options(path)
    own: Own = {}
    for name, chosen in objects:
        kept = {key: value for key, value in chosen.items() if key in settings}
        if not kept:
            continue
        # Copies of an object have its name.
        number, unique = 1, name
        while unique in own and len(own) < _MOST:
            number += 1
            unique = f"{name} ({number})"
        own[unique] = kept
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


def compare(now: tuple[Settings, Own], before: tuple[Settings, Own]) -> Comparison:
    """The settings that both files have, and that differ."""
    (settings, own), (older, own_before) = now, before
    about = slicing.subjects(settings)
    if not about or about != slicing.subjects(older):
        return Comparison(comparable=False)
    changes: list[SettingChange] = []

    def look(name: str, new: Value | None, old: Value | None, owner: str | None = None) -> None:
        if not _same(new, old):
            changes.append(
                SettingChange(
                    name=name,
                    subject=None if owner else about.get(name),
                    object=owner,
                    before=slicing.shown(name, old),
                    after=slicing.shown(name, new),
                )
            )

    for name, value in sorted(slicing.told(settings).items()):
        # A newer slicer has settings that the older one had not. They are no change of anyone.
        if name in older:
            look(name, value, older[name])
    for owner in sorted(own.keys() | own_before.keys()):
        new, old = own.get(owner, {}), own_before.get(owner, {})
        for name in sorted(slicing.told({**new, **old})):
            # Without one of its own, an object has the setting of the others.
            look(name, new.get(name, settings.get(name)), old.get(name, older.get(name)), owner)
    return Comparison(comparable=True, changes=changes[:_MOST], more=max(0, len(changes) - _MOST))


def main(path: Path, extension: str, before: Path, extension_before: str) -> str:
    """Return the comparison as JSON."""
    return compare(_read(path, extension), _read(before, extension_before)).model_dump_json()


if __name__ == "__main__":
    limit.apply()
    sys.stdout.write(main(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), sys.argv[4]))
