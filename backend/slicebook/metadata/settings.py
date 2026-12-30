"""The settings of a slicer, as it writes them in its files.

A project holds texts and lists of texts. A G-code holds one text for each setting, where a list is
written "a";"b" for names and 1,2 for numbers.
"""

import re

type Value = str | list[str]
type Settings = dict[str, Value]

# Settings that lead to someone's printer or computer.
PRIVATE = (
    r"(?:print_?host\w*|bbl_use_printhost|physical_printer_settings_id|post_process|"
    r"printer_agent|access_code|user_id|project_id|profile_id|model_id|design_id|"
    r"bed_custom_(?:texture|model)|(?:filament_|printer_)?notes)"
)
# Settings that hold the names of profiles.
NAMED = r"(?:\w*settings_id|\w*compatible\w*|default_\w*profile)"

# No slicer has a longer name, and looking for a word in one takes a time that grows faster.
LONGEST_NAME = 80

_LINE = re.compile(r"^; ([a-z]\w{0,79}+) = (.*)$", re.MULTILINE)
_STARTS = ("; CONFIG_BLOCK_START\n", "; prusaslicer_config = begin\n")
_ENDS = ("; CONFIG_BLOCK_END\n", "; prusaslicer_config = end\n")
_ITEM = re.compile(r'\s*+(?:"((?:[^"\\]|\\.)*+)"\s*+|([^;]*+))(?:;|\Z)', re.DOTALL)
_ESCAPED = re.compile(r"\\(.)", re.DOTALL)


def lines(text: str) -> Settings:
    """Those of a G-code, or of a file that is written the same way.

    They are between two marks. Older slicers had none.
    """
    for start, end in zip(_STARTS, _ENDS, strict=True):
        at = text.find(start)
        if at >= 0:
            last = text.find(end, at)
            text = text[at : last if last >= 0 else None]
            break
    found: Settings = {}
    for name, value in _LINE.findall(text):
        found.setdefault(name, value.strip())
    return found


def texts(value: Value | None) -> list[str]:
    """Every name of a list of names."""
    if not value:
        return []
    if isinstance(value, list):
        return value
    found, at = [], 0
    while at < len(value) and (item := _ITEM.match(value, at)):
        quoted, bare = item.groups()
        found.append(bare.strip() if quoted is None else _ESCAPED.sub(r"\1", quoted))
        at = item.end()
    return [*found, ""] if value.endswith(";") else found


def written(names: list[str]) -> str:
    """The other way round."""
    return ";".join('"' + re.sub(r'(["\\])', r"\\\1", name) + '"' for name in names)


def parts(value: Value | None) -> list[str]:
    """Every value of a list, of names or of numbers."""
    if isinstance(value, str):
        value = texts(value) if '"' in value or ";" in value else value.split(",")
    return [one.strip() for one in value or []]


def values(value: Value | None) -> list[str]:
    """The same, and a single one when they are all alike."""
    found = parts(value)
    return found[:1] if len(set(found)) == 1 else found


def number(value: Value | None, at: int = 0) -> float | None:
    """One number of a list, where zero is an answer. The only one when there is one for all."""
    found = values(value)
    text = found[0] if len(found) == 1 else found[at] if at < len(found) else ""
    match = re.match(r"\d{1,9}(?:\.\d{1,9})?", text)
    return float(match[0]) if match else None
