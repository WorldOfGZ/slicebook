"""Numbers, durations and colours, as slicers write them."""

import re

_DURATION = re.compile(r"(\d{1,9})\s*([dhms])")
_SECONDS = {"d": 86400, "h": 3600, "m": 60, "s": 1}
_COLOR = re.compile(r"#[0-9A-Fa-f]{6}")
_MAX_TEXT = 100


def number(text: object) -> float | None:
    """The first number of a value such as "0.4,0.4" or ["0.4"]. Zero is no information."""
    if isinstance(text, list):
        text = text[0] if text else ""
    found = re.match(r"\s*(\d+(?:\.\d+)?)", str(text))
    return float(found[1]) or None if found else None


def numbers(text: str) -> list[float]:
    """The numbers of a list such as "1.68, 0.00"."""
    return [float(part) for part in re.findall(r"\d+(?:\.\d+)?", text)]


def seconds(text: str) -> int | None:
    """A duration such as "1d 2h 36m 5s"."""
    return sum(int(count) * _SECONDS[unit] for count, unit in _DURATION.findall(text)) or None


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
