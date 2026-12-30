"""What a filament looks like, when it is not one plain colour (docs/adr/0043).

Spoolman keeps every colour of a filament, but nothing of its finish. Its catalogue says it, for the
filaments that were added from there. For the others, and where the catalogue is silent, it is in
the name: brands write "Silk" and "Matte" on their boxes.
"""

import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any, Final

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from slicebook.core.logging import get_logger
from slicebook.integrations.bounds import Word
from slicebook.integrations.contract import Finish, IntegrationError, Look

logger = get_logger(__name__)

# The last two digits say how much light it stops.
_COLOR: Final = re.compile(r"#?([0-9a-f]{6})([0-9a-f]{2})?", re.IGNORECASE)
_SOLID: Final = "ff"
# The catalogue goes up to ten.
_MOST: Final = 20
# "Luminous" is not there: it is mostly the name of a bright yellow, that nothing makes glow.
_WORDS: Final = {
    Finish.SILK: re.compile(r"\bsilk", re.IGNORECASE),
    Finish.MATTE: re.compile(r"\bmatt?e?\b", re.IGNORECASE),
    Finish.TRANSLUCENT: re.compile(r"\b(translucent|transparent|clear)\b", re.IGNORECASE),
    Finish.SPARKLE: re.compile(r"\b(sparkl|glitter)", re.IGNORECASE),
    Finish.MARBLE: re.compile(r"\bmarbled?\b", re.IGNORECASE),
    Finish.GLOW: re.compile(r"\bglow\b", re.IGNORECASE),
}

# In seconds. The catalogue weighs megabytes, and Spoolman itself only renews it once in a while.
_FRESH: Final = 24 * 3600
_AWAY: Final = 3600

type Finishes = dict[str, frozenset[Finish]]


class _Catalogued(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: Word
    finish: Word | None = None
    pattern: Word | None = None
    translucent: bool | None = None
    glow: bool | None = None

    def finishes(self) -> frozenset[Finish]:
        """What it says, in the words of the application."""
        said = {
            Finish.MATTE: self.finish == "matte",
            Finish.GLOSSY: self.finish == "glossy",
            Finish.SPARKLE: self.pattern == "sparkle",
            Finish.MARBLE: self.pattern == "marble",
            Finish.TRANSLUCENT: self.translucent,
            Finish.GLOW: self.glow,
        }
        return frozenset(finish for finish, true in said.items() if true)


# It has a few thousand filaments.
_CATALOGUE: Final = TypeAdapter(Annotated[list[_Catalogued], Field(max_length=200_000)])


@dataclass(frozen=True)
class _Known:
    finishes: Finishes
    until: float


# By address: an integration is made again for each question.
_known: dict[str, _Known] = {}


def forget() -> None:
    """Forget what the catalogues said."""
    _known.clear()


def catalogued(address: str, ask: Callable[[], Any]) -> Finishes:
    """The finishes that a catalogue knows, by filament. Never raises: spools do without them."""
    last = _known.get(address)
    if last and time.monotonic() < last.until:
        return last.finishes
    try:
        found = _CATALOGUE.validate_python(ask())
    except (IntegrationError, ValidationError) as exc:
        logger.info("no catalogue of filaments", error=type(exc).__name__, exc_info=exc)
        known = _Known(last.finishes if last else {}, time.monotonic() + _AWAY)
    else:
        finishes = {one.id: said for one in found if (said := one.finishes())}
        known = _Known(finishes, time.monotonic() + _FRESH)
    _known[address] = known
    return known.finishes


def look(
    words: str, hexes: str, *, side_by_side: bool, finishes: frozenset[Finish]
) -> tuple[str | None, Look | None]:
    """The first colour, then the rest when there is more to say."""
    found = [one for text in hexes.split(",") if (one := _COLOR.fullmatch(text.strip()))][:_MOST]
    colors = tuple(f"#{one[1].lower()}" for one in found)
    said = finishes | {finish for finish, word in _WORDS.items() if word.search(words)}
    if any(one[2] and one[2].lower() != _SOLID for one in found):
        said |= {Finish.TRANSLUCENT}
    if Finish.SILK in said:
        # The catalogue has no word for silk, and calls it glossy.
        said -= {Finish.GLOSSY}
    several = colors if len(colors) > 1 else ()
    first = colors[0] if colors else None
    if not several and not said:
        return first, None
    ordered = tuple(finish for finish in Finish if finish in said)
    return first, Look(several, side_by_side and bool(several), ordered)
