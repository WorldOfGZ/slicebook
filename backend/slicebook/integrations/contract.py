"""What the application expects from an integration, and gives to it.

An integration knows nothing of the database nor of the accounts: it answers questions. A new kind
of question is a new class here, and a new word in ``Capability``.
"""

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class Capability(StrEnum):
    """What an integration can do."""

    # Knows the spools at hand, and what is left of them.
    FILAMENT_SOURCE = "filament_source"
    # Says what a print costs.
    COST_PROVIDER = "cost_provider"


class Problem(StrEnum):
    """Why an integration does not work. The interface translates it."""

    # Nothing answers at the address.
    UNREACHABLE = "unreachable"
    # It answers, but wants another password.
    REFUSED = "refused"
    # Something else answers.
    UNEXPECTED = "unexpected"
    # What was saved does not fit any more.
    SETTINGS = "settings"
    # A mistake in the integration itself.
    INTERNAL = "internal"


class IntegrationError(Exception):
    """The other side did not do what was asked."""

    def __init__(self, problem: Problem, *, done: bool | None = False) -> None:
        super().__init__(problem.value)
        self.problem = problem
        # Whether a change was made all the same. None when nobody can tell.
        self.done = done


class Manifest(BaseModel):
    """What is known of an integration without running it (``manifest.toml``)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    capabilities: list[Capability]
    # Whether it talks to something else. The page of the settings says it.
    outgoing: bool


class Integration(ABC):
    """An integration that is switched on, with its settings."""

    settings_type: ClassVar[type[BaseModel]]

    def check(self) -> None:  # noqa: B027 - most have nothing to check
        """Raise ``IntegrationError`` when it cannot work."""


@dataclass(frozen=True)
class Spool:
    """A spool of filament."""

    id: str
    name: str
    material: str | None
    # As #rrggbb.
    color: str | None
    # In grams. None when the other side does not know.
    left: float | None
    price_per_kg: float | None
    location: str | None


class FilamentSource(Integration):
    """Knows the spools."""

    @abstractmethod
    def spools(self) -> list[Spool]:
        """Those that can be used."""

    @abstractmethod
    def use(self, spool_id: str, grams: float) -> None:
        """Take filament from a spool, or give it back when negative."""


@dataclass(frozen=True)
class Used:
    """Filament of a print."""

    grams: float
    price_per_kg: float | None = None


@dataclass(frozen=True)
class Cost:
    """What a print costs, and why. The parts add up to the total."""

    total: float
    currency: str
    parts: dict[str, float]


class CostProvider(Integration):
    """Knows what a print costs."""

    @abstractmethod
    def cost(self, seconds: int | None, filament: Sequence[Used]) -> Cost | None:
        """The cost of a print, or nothing when too little is known."""
