"""Integrations, as the interface shows them."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from slicebook.integrations.contract import Capability, Problem, Suggestion
from slicebook.schemas.filament import FilamentLook
from slicebook.services.integration_settings import Kind

type SettingValue = str | float | dict[str, float | None] | None


class SettingField(BaseModel):
    """A setting to type. Its texts are ``<name>`` and ``<name>_hint`` in the integration's."""

    model_config = ConfigDict(from_attributes=True)

    name: str
    kind: Kind
    required: bool
    value: str | float | dict[str, float] | None = Field(
        description="Never given for a secret. For ``materials``, a price for each of them"
    )
    known: bool = Field(description="Whether something is saved: the only thing said of a secret")
    group: str | None = Field(description="Its title is ``group_<group>`` in the texts")
    suggestion: Suggestion | None = Field(description="What can help to choose, when it is known")
    nullable: bool = Field(description="Whether an empty number means something, unlike a zero")


class Suggested(BaseModel):
    """A value that the application proposes, and how many times it was seen."""

    value: float
    count: int


class IntegrationState(BaseModel):
    """How the last exchange went."""

    model_config = ConfigDict(from_attributes=True)

    problem: Problem | None = Field(description="Null when it works")
    at: datetime


class IntegrationView(BaseModel):
    """An integration, switched on or not."""

    id: str
    capabilities: list[Capability]
    outgoing: bool = Field(description="Whether it talks to something else")
    enabled: bool
    fields: list[SettingField]
    state: IntegrationState | None = Field(description="Null until something was asked")
    texts: dict[str, dict[str, str]] = Field(description="By language: name, summary, help...")
    suggestions: dict[Suggestion, Suggested] = Field(
        description="For the fields that ask for one. Absent when too little is known"
    )


class IntegrationUpdate(BaseModel):
    """Switch an integration on or off, and change its settings."""

    enabled: bool
    settings: dict[str, SettingValue] = Field(
        default={},
        max_length=50,
        description="What is absent stays, and so does each material. A secret stays too, unless "
        "the address changes",
    )


class TriedSettings(BaseModel):
    """Settings to try without saving them. What is absent is as it was saved."""

    settings: dict[str, SettingValue] = Field(default={}, max_length=50)


class MaterialView(BaseModel):
    """A material of the sliced files, and what the spools at hand say of its price."""

    model_config = ConfigDict(from_attributes=True)

    name: str = Field(description="In capitals")
    files: int
    spools: int
    unpriced: int = Field(description="The spools whose price is not known")
    lowest: float | None = Field(
        description="Of a kilogram. Null when no spool has a price: the settings then say it"
    )
    highest: float | None
    zero: list[str] = Field(
        description="The names of the spools that are given as worth nothing, and count at the "
        "price of their filament"
    )


class SpoolView(BaseModel):
    """A spool at hand."""

    id: str = Field(description="Never the one of another spool, even once this one is gone")
    number: str = Field(description="What it is called where it is managed")
    name: str
    material: str | None
    color: str | None = Field(description="As #rrggbb. The first one when there are several")
    look: FilamentLook | None = Field(description="Null when it is one plain colour")
    left: float | None = Field(description="In grams")
    full: float | None = Field(description="What a new one holds, in grams")
    price_per_kg: float | None
    location: str | None = Field(description="Where it is stored")
    brand: str | None = Field(description="The name starts with it")
    used_at: datetime | None
    page: str | None = Field(description="Where a browser finds it in its manager")
    source: str | None = Field(description="The name of its manager")
    zero_price: bool = Field(
        description="Whether its manager says that it is worth nothing. Its filament then gives "
        "the price"
    )
