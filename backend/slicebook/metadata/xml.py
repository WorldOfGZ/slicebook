"""XML of files that come from anywhere."""

from collections.abc import Callable
from xml.parsers import expat

type Attributes = dict[str, str]
type OnStart = Callable[[str, Attributes], None]
type OnWord = Callable[[str], None]
Broken = expat.ExpatError


class Enough(Exception):
    """The rest of the document does not matter."""


def parse(
    content: bytes,
    on_start: OnStart,
    on_text: OnWord | None = None,
    on_end: OnWord | None = None,
) -> None:
    """Read XML without entities, which can make a small document explode."""
    parser = expat.ParserCreate()
    parser.StartElementHandler = on_start
    if on_text:
        parser.CharacterDataHandler = on_text
    if on_end:
        parser.EndElementHandler = on_end

    def refuse(*_declaration: object) -> None:
        raise ValueError("entities are refused")

    parser.EntityDeclHandler = refuse
    try:
        parser.Parse(content, True)
    except Enough:
        return
