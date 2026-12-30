"""Numbers, durations and colours, as slicers write them."""

import re
from itertools import islice

_DURATION = re.compile(r"(\d{1,9})\s*([dhms])")
_SECONDS = {"d": 86400, "h": 3600, "m": 60, "s": 1}
_COLOR = re.compile(r"#[0-9A-Fa-f]{6}")
_MAX_TEXT = 100
# More grams, seconds or layers than that is a mistake, or a trap: sums and dates cannot hold it.
MOST = 1e9
# How many numbers of a list are read: one for each filament of a plate.
_LONGEST_LIST = 256


def number(text: object) -> float | None:
    """The first number of a value such as "0.4,0.4" or ["0.4"]. Zero is no information."""
    if isinstance(text, list):
        text = text[0] if text else ""
    found = re.match(r"\s*(\d+(?:\.\d+)?)", str(text))
    return _sane(float(found[1])) or None if found else None


def numbers(text: str) -> list[float]:
    """The numbers of a list such as "1.68, 0.00"."""
    found = islice(re.finditer(r"\d+(?:\.\d+)?", text), _LONGEST_LIST)
    # Each one keeps its place, which says of which filament it is.
    return [_sane(float(one[0])) for one in found]


def seconds(text: str) -> int | None:
    """A duration such as "1d 2h 36m 5s"."""
    found = islice(_DURATION.finditer(text), len(_SECONDS))
    return round(_sane(sum(int(one[1]) * _SECONDS[one[2]] for one in found))) or None


def _sane(value: float) -> float:
    return value if value <= MOST else 0


def sane[T: (int, float)](value: T | None) -> T | None:
    """A number that adds up with others, or nothing. For what was kept before it was looked at."""
    return value if value is not None and 0 <= value <= MOST else None


def plate(text: str) -> int | None:
    """The number of a plate. A project has a few dozens of them, that are looked at often."""
    return int(text) if re.fullmatch(r"[0-9]{1,3}", text) else None


def color(text: str) -> str | None:
    """A colour without its transparency."""
    found = _COLOR.match(text.strip())
    return found[0].lower() if found else None


def words(text: object) -> str | None:
    """A short text on one line."""
    if isinstance(text, list):
        text = text[0] if text else ""
    return " ".join(str(text).strip('"').split())[:_MAX_TEXT] or None


def program(text: object) -> str | None:
    """A program and its version, written "BambuStudio-02.09" by some and "Cura 5.10" by others."""
    name = words(text)
    return re.sub(r"-(?=\d)", " ", name.replace("_", " "), count=1) if name else None


def at[T](values: list[T], index: int) -> T | None:
    """One value of a list that may be shorter than expected."""
    return values[index] if index < len(values) else None
