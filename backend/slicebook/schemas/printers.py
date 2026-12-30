"""Printers, and the prints that they propose to write down."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from slicebook.integrations.contract import PrinterActivity, Problem
from slicebook.models import Clue, Result
from slicebook.schemas.integrations import SettingField
from slicebook.schemas.projects import Cost, ObjectPicture, Source

PrinterName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class PrinterJob(BaseModel):
    """What a printer works on, when it comes from a project that the caller can see."""

    project_id: uuid.UUID
    project: str
    version: Source
    file_name: str
    plate: int | None
    sure: bool = Field(description="The same content, or someone said so. Otherwise, see ``clue``")
    clue: Clue | None = Field(description="What it was recognised by, when it is only probable")
    object: ObjectPicture | None


class PrinterView(BaseModel):
    """What a printer is doing. Never kept."""

    id: uuid.UUID
    name: str
    activity: PrinterActivity | Literal["away"] = Field(description="Away: it does not answer")
    progress: float | None = Field(description="From 0 to 1")
    left: int | None = Field(description="In seconds, as the slicer foresaw")
    job: PrinterJob | None = Field(description="Null for what comes from no project of the caller")
    unknown: bool = Field(
        description="True when it fits no project, or several: someone may say which one"
    )
    file: str | None = Field(
        description="The name of a job that is unknown. Only for administrators, and never kept"
    )


class FittingFile(BaseModel):
    """A file that what a printer works on may come from."""

    project_id: uuid.UUID
    version: Source
    plate: int | None


class JobClaim(BaseModel):
    """Where a job comes from, as someone says."""

    project_id: uuid.UUID
    version: Source
    plate: int | None = Field(default=None, ge=1, le=1000)


class PrinterKind(BaseModel):
    """A kind of printer that can be added."""

    id: str
    fields: list[SettingField]
    texts: dict[str, dict[str, str]] = Field(description="By language: name, summary, help...")


class PrinterCosts(BaseModel):
    """What a printer costs. Its texts are those of the integration for costs."""

    fields: list[SettingField]
    hour: Cost | None = Field(description="An hour of work: wear and electricity")
    own: bool = Field(description="False while it costs what the settings of costs say")


class NamedPrinter(BaseModel):
    """A printer that sliced files are made for, and that was not described yet."""

    name: str
    files: int


class PrinterSettings(BaseModel):
    """A printer, for those who set it up."""

    id: uuid.UUID
    name: str
    slicer_name: str | None = Field(description="How sliced files call it, if not by its name")
    files: int = Field(description="How many sliced files are made for it")
    costs: PrinterCosts | None = Field(description="Null while costs are switched off")
    kind: str | None = Field(description="What reads it. Null when it is only there for its prices")
    fields: list[SettingField]
    looked: bool = Field(description="False until it was asked something")
    problem: Problem | None


class PrinterSetup(BaseModel):
    """The printers, and what can be added."""

    kinds: list[PrinterKind]
    printers: list[PrinterSettings]
    named: list[NamedPrinter] = Field(
        description="Those that sliced files are made for, besides. Empty while costs are off"
    )
    costs: PrinterCosts | None = Field(description="For one that is not described yet")
    cost_texts: dict[str, dict[str, str]] = Field(description="By language: price, hours...")


class PrinterUpdate(BaseModel):
    """Change a printer."""

    name: PrinterName
    settings: dict[str, str | float | None] = Field(
        default={},
        max_length=50,
        description="What is absent stays. A secret stays too, unless the address changes",
    )
    kind: str | None = Field(
        default=None, description="What reads it. Absent: as before, or nothing for a new one"
    )
    slicer_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = (
        Field(default=None, description="Empty: the same as its name. Absent: it stays")
    )
    costs: dict[str, float | None] = Field(
        default={}, max_length=50, description="What is absent stays. Null: as the others"
    )


class TriedPrices(BaseModel):
    """The prices of a printer, to try without saving them."""

    costs: dict[str, float | None] = Field(max_length=50)


class OfferedFilament(BaseModel):
    """A filament that a print used, as the printer says."""

    model_config = ConfigDict(from_attributes=True)

    material: str | None
    color: str | None
    grams: float
    brand: str | None = Field(default=None, description="Only of what was in the printer")
    loaded: bool = Field(
        default=False,
        description="This was in the printer. Otherwise, it is only what the file asks for",
    )


class RememberedJob(BaseModel):
    """A job that a printer remembers, to fill in a print."""

    printer: str
    printed_at: datetime
    result: Result
    seconds: int | None
    grams: float | None
    filament: list[OfferedFilament]
    file: str | None = Field(description="Only for administrators")
    version: Source | None = Field(description="The one of this project that it may come from")
    plate: int | None
    offer: uuid.UUID | None = Field(description="What was proposed of it, to answer with the print")


class PrinterMemory(BaseModel):
    """What the printers remember, read when it is asked. Slicebook keeps nothing of it."""

    jobs: list[RememberedJob] = Field(
        description="The last ones first, without those that were written down"
    )
    away: list[str] = Field(description="The printers that do not answer")


class OfferView(BaseModel):
    """A print that ended, and that someone may want to write down."""

    id: uuid.UUID
    project_id: uuid.UUID
    project: str
    version: Source | None = Field(description="Null when it is gone")
    file_name: str
    number: int
    plate: int | None
    sure: bool = Field(description="The same content, or someone said so. Otherwise, see ``clue``")
    clue: Clue | None = Field(description="What it was recognised by, when it is only probable")
    printer: str
    printed_at: datetime
    dated: bool = Field(
        description="False when nobody saw it end: ``printed_at`` is then when it was found"
    )
    result: Result
    seconds: int | None
    grams: float | None
    filament: list[OfferedFilament]
    stopped: list[str] = Field(
        description="The ``label`` of the objects that were stopped before the end"
    )
    plates: int = Field(
        description="How many its file has. With several and no ``plate``, someone has to say which"
    )
    pieces: int | None = Field(
        description="How many objects its plate has. Null when the file does not say it"
    )
    object: ObjectPicture | None
