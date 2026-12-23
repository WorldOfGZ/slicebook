"""What the application expects from an integration, and gives to it.

An integration knows nothing of the database nor of the accounts: it answers questions. A new kind
of question is a new class here, and a new word in ``Capability``.
"""

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class Capability(StrEnum):
    """What an integration can do."""

    # Knows the spools at hand, and what is left of them.
    FILAMENT_SOURCE = "filament_source"
    # Says what a print costs.
    COST_PROVIDER = "cost_provider"
    # Says what a printer is doing. Only that: nothing is ever sent to it.
    PRINTER_SOURCE = "printer_source"


class Problem(StrEnum):
    """Why an integration does not work. The interface translates it."""

    # Nothing answers at the address.
    UNREACHABLE = "unreachable"
    # It answers, but wants another password.
    REFUSED = "refused"
    # It is there, but cannot work yet.
    NOT_READY = "not_ready"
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
    # Whether there can be several, each with its own settings, like printers.
    several: bool = False


@dataclass(frozen=True)
class Group:
    """Settings that go together in the form, under a title: ``group_<name>`` in the texts."""

    name: str


class Suggestion(StrEnum):
    """What the application knows that can help to choose a setting. Shown, never typed alone."""

    # Which part of the prints that people wrote down failed, in percent.
    FAILED_PRINTS = "failed_prints"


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
    # Where it is stored, in the words of whoever stores it.
    location: str | None
    # The name starts with it, when it is known.
    brand: str | None = None
    # What a new one holds, in grams: tells how full this one looks.
    full: float | None = None
    used_at: datetime | None = None
    # Its page where it is managed, for a browser: http or https, and without any password.
    page: str | None = None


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
class Work:
    """What is priced: a sliced file, or a print that someone wrote down."""

    seconds: int | None
    filament: Sequence[Used]
    # Each one is a print of its own: the printer is prepared as many times.
    plates: int = 1
    # Those that fail are written down too, with what they cost: this one does not pay for them.
    printed: bool = False
    # What was typed for the printer, as a ``printer_type``. None when nothing was.
    printer: BaseModel | None = None


@dataclass(frozen=True)
class Sale:
    """What it would sell for: the cost and the margin, then the tax."""

    price: float
    before_tax: float
    margin: float
    tax: float


@dataclass(frozen=True)
class Cost:
    """What a print costs, and why. The parts add up to the total."""

    total: float
    currency: str
    parts: dict[str, float]
    # The numbers it was worked out with, so that people can check it.
    basis: dict[str, float] = field(default_factory=dict)
    # Never a part of the cost. None for those who do not sell.
    sale: Sale | None = None


class CostProvider(Integration):
    """Knows what a print costs."""

    # What to type for each printer, next to its name. None when they all cost the same. Every
    # field can be left empty: that printer then costs what the settings say.
    printer_type: ClassVar[type[BaseModel] | None] = None

    @abstractmethod
    def cost(self, work: Work) -> Cost | None:
        """The cost of a print, or nothing when too little is known."""


class PrinterActivity(StrEnum):
    """What a printer is doing."""

    IDLE = "idle"
    PRINTING = "printing"
    PAUSED = "paused"
    # It stopped by itself, and waits for someone.
    STOPPED = "stopped"


@dataclass(frozen=True)
class Job:
    """The file that a printer works on."""

    file: str
    size: int | None = None
    slicer: str | None = None


@dataclass(frozen=True)
class PrinterState:
    """What a printer is doing now. Shown, and never kept."""

    activity: PrinterActivity
    job: Job | None = None
    # From 0 to 1.
    progress: float | None = None
    # In seconds.
    left: int | None = None


@dataclass(frozen=True)
class JobFilament:
    """A filament that a job used."""

    material: str | None
    color: str | None
    grams: float


@dataclass(frozen=True)
class Finished:
    """A job that ended."""

    id: str
    job: Job
    worked: bool
    ended_at: datetime
    seconds: int | None
    filament: list[JobFilament] = field(default_factory=list)


class PrinterSource(Integration):
    """Knows what a printer is doing."""

    @abstractmethod
    def state(self) -> PrinterState:
        """What it is doing now."""

    @abstractmethod
    def last_job(self) -> str:
        """The last job that ended. Those before it are never looked at."""

    @abstractmethod
    def finished(self, after: str) -> list[Finished]:
        """The jobs that ended after this one, the oldest first."""

    @abstractmethod
    def digest(self, job: Job) -> str:
        """The SHA-256 of a file that is on the printer."""
