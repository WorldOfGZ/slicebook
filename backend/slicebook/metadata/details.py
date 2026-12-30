"""What a sliced file, a slicer project or the file of a CAD program says about itself."""

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, Field, WithJsonSchema

from slicebook.metadata.values import sane


def _measured(value: object) -> object:
    """What cannot be a weight nor a time says nothing, and the rest of the file still does."""
    return sane(value) if isinstance(value, (int, float)) else value


type Amount = Annotated[float | None, BeforeValidator(_measured)]
type Count = Annotated[int | None, BeforeValidator(_measured)]


class Personal(StrEnum):
    """Something about a person that a program wrote in a file."""

    ACCOUNT = "account"
    AUTHOR = "author"
    DATES = "dates"
    PATHS = "paths"
    PROFILES = "profiles"


class Filament(BaseModel):
    """What one filament does on a plate."""

    type: str | None = None
    color: str | None = Field(default=None, description="As #rrggbb")
    grams: Amount = None
    metres: Amount = None


# Described as a list: many programs that read the API have no word for a pair.
type Point = Annotated[
    tuple[float, float],
    WithJsonSchema(
        {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2},
    ),
]


class Piece(BaseModel):
    """An object that a printer can leave out, while it goes on with the others."""

    label: str = Field(description="What the printer knows it by")
    name: str = Field(description="Empty when the file does not say it")
    grams: Amount = Field(default=None, description="Its part of the weight of the plate")
    outline: list[Point] = Field(default=[], description="Seen from above, in mm on the bed")


class Plate(BaseModel):
    """One print. The numbers are missing when the file is not sliced."""

    number: int
    name: str = ""
    seconds: Count = None
    grams: Amount = None
    layers: Count = None
    filaments: list[Filament] = []
    objects: list[str] = Field(default=[], description="Names given by the slicer")
    picture: bool = False
    pieces: list[Piece] = Field(
        default=[],
        description="Its objects one by one. Empty when the file is not sliced, or does not tell "
        "them apart",
    )


class Supports(StrEnum):
    """What holds up what hangs in the air."""

    NONE = "none"
    NORMAL = "normal"
    TREE = "tree"


class Loaded(BaseModel):
    """A filament, as its profile prints it. Those that have the same settings are one."""

    type: str | None = None
    profile: str | None = None
    nozzle: int | None = Field(default=None, description="In degrees Celsius")
    bed: int | None = Field(default=None, description="In degrees Celsius")


class ObjectSettings(BaseModel):
    """What some objects of a project have for themselves, whatever the settings of the others."""

    names: list[str]
    settings: dict[str, str | None] = Field(
        description="As the slicer writes them. Without a value, it is too long to be read"
    )


class Slicing(BaseModel):
    """How a file is sliced, in the same words whichever slicer wrote it."""

    profile: str | None = None
    based_on: str | None = Field(
        default=None, description="The official profile that a personal one comes from"
    )
    first_layer: float | None = Field(default=None, description="In mm")
    seam: str | None = None
    walls: int | None = None
    top_layers: int | None = None
    bottom_layers: int | None = None
    infill: float | None = Field(default=None, description="From 0 to 100")
    pattern: str | None = Field(default=None, description="As the slicer writes it")
    supports: Supports | None = None
    supports_manual: bool = Field(
        default=False, description="Only where someone asked for them in the slicer"
    )
    supports_angle: int | None = Field(default=None, description="In degrees")
    supports_on_plate: bool = False
    brim: str | None = None
    brim_width: float | None = Field(default=None, description="In mm")
    raft: int | None = Field(default=None, description="In layers")
    extras: list[str] = Field(
        default=[], description="ironing, fuzzy_skin or spiral, when they are on"
    )
    bed: str | None = Field(default=None, description="The surface of the build plate")
    outer_wall_speed: float | None = Field(default=None, description="In mm/s")
    infill_speed: float | None = Field(default=None, description="In mm/s")
    filaments: list[Loaded] = []
    changed: list[str] = Field(
        default=[],
        description="What departs from the official profile, among the above and layer_height. "
        "Not every slicer says it",
    )
    others: dict[str, str | None] = Field(
        default={},
        description="The same for the settings that are not above, as the slicer writes them",
    )
    objects: list[ObjectSettings] = []


class SettingChange(BaseModel):
    """A setting that is not the same in two files."""

    name: str = Field(description="As the slicer writes it")
    subject: str | None = Field(
        default=None, description="What it is about, in the words of Slicing.changed"
    )
    object: str | None = Field(default=None, description="The only object that it applies to")
    before: str | None = Field(default=None, description="Missing when it is too long to be read")
    after: str | None = None


class Comparison(BaseModel):
    """What changes between the settings of two files."""

    comparable: bool = Field(description="False when two slicers have their own words")
    changes: list[SettingChange] = []
    more: int = Field(default=0, description="How many changes are left out of the list")


# A file could bring hundreds of them.
MOST_PHOTOS = 24
# The same for the pictures of its plates. The slicers stop well before.
MOST_PLATES = 100


class Details(BaseModel):
    """Everything that was read from a file."""

    slicer: str | None = None
    printer: str | None = None
    nozzle: Amount = Field(default=None, description="In mm")
    layer_height: Amount = Field(default=None, description="In mm")
    plates: list[Plate] = Field(
        default=[], description="A CAD file has one, with its preview and nothing else"
    )
    bed: list[Point] = Field(
        default=[],
        description="The corners of the bed, in mm, when the objects of a plate are known",
    )
    personal: list[Personal] = Field(
        default=[],
        description="What the file says about people. Removed from public downloads, for the "
        "formats that can be cleaned",
    )
    program: str | None = Field(default=None, description="The CAD program that wrote the file")
    material: str | None = None
    mass: Amount = Field(default=None, description="Worked out by a CAD program, in grams")
    variant: str | None = Field(default=None, description="The one that was saved last")
    photos: int = Field(
        default=0,
        ge=0,
        le=MOST_PHOTOS,
        description="Photos of the object that a 3MF brings along, its cover first",
    )
    variants: list[str] = Field(default=[], description="When the file holds several of an object")
    slicing: Slicing | None = Field(
        default=None, description="Missing when the slicer is not known, or says too little"
    )


class Drawn(BaseModel):
    """What a plate has in common with the file that a slicer sends to a printer (sent.py)."""

    plate: int
    # Fingerprints of the pictures that the slicer drew of it.
    drawings: list[str] = []
    # Of its G-code, as the slicer wrote it.
    md5: str | None = None


class Read(Details):
    """All that is kept of a file. The API only gives ``Details``: nobody else needs the rest."""

    drawn: list[Drawn] = []
