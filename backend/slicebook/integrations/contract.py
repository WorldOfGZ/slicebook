"""What the application expects from an integration, and gives to it.

An integration knows nothing of the database nor of the accounts: it answers questions, and none of
them changes anything elsewhere (docs/adr/0028). A new kind of question is a new class here, and a
new word in ``Capability``.
"""

from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Annotated, ClassVar

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints


class Capability(StrEnum):
    """What an integration can do."""

    # Knows the spools at hand, and what is left of them.
    FILAMENT_SOURCE = "filament_source"
    # Says what a print costs.
    COST_PROVIDER = "cost_provider"
    # Says what a printer is doing. Only that: no order is ever given to it.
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
    # A printer of the right kind answers, and it is not the one that was there before.
    ANOTHER = "another"
    # What was saved does not fit any more.
    SETTINGS = "settings"
    # A mistake in the integration itself.
    INTERNAL = "internal"


class IntegrationError(Exception):
    """The other side did not answer what was asked."""

    def __init__(self, problem: Problem) -> None:
        super().__init__(problem.value)
        self.problem = problem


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

    def close(self) -> None:  # noqa: B027 - most hold nothing
        """Let go of what is held open. It may still be asked something, and then opens it again."""

    def check(self) -> None:  # noqa: B027 - most have nothing to check
        """Raise ``IntegrationError`` when it cannot work."""


class Finish(StrEnum):
    """How a filament takes the light, or what is in it. The interface translates it."""

    SILK = "silk"
    GLOSSY = "glossy"
    MATTE = "matte"
    TRANSLUCENT = "translucent"
    SPARKLE = "sparkle"
    MARBLE = "marble"
    GLOW = "glow"


@dataclass(frozen=True)
class Look:
    """What a filament looks like, when it is not one plain colour."""

    # Every colour as #rrggbb, when there are several.
    colors: tuple[str, ...] = ()
    # Whether they run next to each other in the filament. Otherwise, one comes after the other.
    side_by_side: bool = False
    finishes: tuple[Finish, ...] = ()


@dataclass(frozen=True)
class Spool:
    """A spool of filament."""

    # Its prints keep it, so it is never the one of another spool. Where the number of a spool that
    # is gone is given again, a dash and what tells them apart follow it (``number_of``).
    id: str
    name: str
    material: str | None
    # As #rrggbb. The first one when there are several.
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
    added_at: datetime | None = None
    # Its page where it is managed, for a browser: http or https, and without any password.
    page: str | None = None
    # Whether it is given there as worth nothing. Its price is then the one of its kind: a price
    # that nobody typed looks the same as a gift, and people are told.
    zero_price: bool = False
    # None when it is one plain colour, or when nothing more is known.
    look: Look | None = None


def number_of(spool_id: str) -> str:
    """What people know a spool by, where it is managed."""
    return spool_id.partition("-")[0]


class FilamentSource(Integration):
    """Knows the spools. Only read: what a print used says too little of what is left on one."""

    @abstractmethod
    def spools(self) -> list[Spool]:
        """Those that can be used."""


def material_name(text: str) -> str:
    """A material as it is compared: "pla  cf" is "PLA CF". Nothing is guessed further."""
    return " ".join(text.split()).upper()


# The price of a kilogram of each material, for the settings of a ``CostProvider``. The form has one
# field for each material that people use, except those whose spools have a price.
MaterialPrices = dict[
    Annotated[str, StringConstraints(min_length=1, max_length=100), AfterValidator(material_name)],
    Annotated[float, Field(ge=0, le=10_000)],
]


@dataclass(frozen=True)
class Used:
    """Filament of a print."""

    grams: float
    # The one of its spool, or of those of its material. None when no spool says it.
    price_per_kg: float | None = None
    # As ``material_name`` writes it.
    material: str | None = None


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
    # The price of what is bought ready made for it, such as screws (docs/adr/0035).
    hardware: float = 0


@dataclass(frozen=True)
class Sale:
    """What it would sell for: the cost and the margin, then the tax."""

    price: float
    before_tax: float
    margin: float
    tax: float


class PriceOf(StrEnum):
    """Where the price of a filament comes from."""

    # It came with the question.
    GIVEN = "given"
    # What was typed for its material.
    MATERIAL = "material"
    # What was typed for all the others.
    USUAL = "usual"


@dataclass(frozen=True)
class FilamentCost:
    """What one filament of a print costs."""

    price: float
    price_per_kg: float
    price_of: PriceOf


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
    # One for each ``Work.filament``, in the same order. Empty when they cannot be told apart.
    filaments: Sequence[FilamentCost] = ()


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
class Traces:
    """What the file of a job has in common with the project that it was sliced from."""

    plate: int
    # As in ``Drawn`` (metadata/details.py).
    drawings: Sequence[str] = ()
    md5: str | None = None


@dataclass(frozen=True)
class Job:
    """The file that a printer works on."""

    file: str
    size: int | None = None
    slicer: str | None = None
    # For the printers that send something else than the file of the project, and let it be read.
    # It may come a moment after the name: the job is the same.
    traces: Traces | None = field(default=None, compare=False)


@dataclass(frozen=True)
class Loaded:
    """What a printer has in one of its heads. Never what tells one spool from its twins."""

    material: str | None
    # As #rrggbb.
    color: str | None
    brand: str | None = None


@dataclass(frozen=True)
class LeftOut:
    """The objects of a plate that were stopped, while the printer went on with the others."""

    file: str
    # What the printer knows them by, as in ``Piece.label`` (metadata/pieces.py).
    labels: Sequence[str]


@dataclass(frozen=True)
class PrinterState:
    """What a printer is doing now. Shown, and never kept."""

    activity: PrinterActivity
    job: Job | None = None
    # From 0 to 1.
    progress: float | None = None
    # In seconds.
    left: int | None = None
    # One for each ``Finished.filament`` that the job will have, in the same order. None for a head
    # that says nothing, and empty for the printers that never do.
    loaded: Sequence[Loaded | None] = ()
    # Of the job under way, or of the last one while the printer remembers it.
    left_out: LeftOut | None = None


@dataclass(frozen=True)
class JobFilament:
    """A filament that a job used."""

    material: str | None
    color: str | None
    grams: float
    brand: str | None = None
    # Whether this was really in the printer. Otherwise, it is only what the file asked for.
    loaded: bool = False


@dataclass(frozen=True)
class Finished:
    """A job that ended."""

    id: str
    job: Job
    worked: bool
    # None when nobody was there to see it end, and the printer does not say.
    ended_at: datetime | None
    seconds: int | None
    filament: list[JobFilament] = field(default_factory=list)


class PrinterSource(Integration):
    """Knows what a printer is doing."""

    def expect(self, known: Callable[[str], bool]) -> None:
        """Be given what recognises the right printer by its ``proof``.

        To ask at each connection, before the printer is told any secret. When it is not the right
        one, raise ``Problem.ANOTHER``.
        """

    def proof(self) -> str | None:
        """What this printer alone can prove, such as the serial number of its certificate.

        None until it has answered, and for the printers that prove nothing.
        """
        return None

    @abstractmethod
    def state(self) -> PrinterState:
        """What it is doing now."""

    @abstractmethod
    def last_job(self) -> str:
        """The last job that ended. Those before it are never looked at."""

    @abstractmethod
    def finished(self, after: str | None = None) -> list[Finished]:
        """The jobs that ended after this one, or all it remembers, the oldest first.

        May be asked by several threads at once, also while it says its ``state``.
        """

    @abstractmethod
    def digest(self, job: Job) -> str:
        """The SHA-256 of a file that is on the printer. Only asked of a job that has a size."""
