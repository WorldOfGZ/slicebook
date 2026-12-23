"""What a sliced file, a slicer project or the file of a CAD program says about itself."""

from enum import StrEnum

from pydantic import BaseModel, Field


class Personal(StrEnum):
    """Something about a person that a program wrote in a file."""

    ACCOUNT = "account"
    AUTHOR = "author"
    DATES = "dates"
    PATHS = "paths"


class Filament(BaseModel):
    """What one filament does on a plate."""

    type: str | None = None
    color: str | None = Field(default=None, description="As #rrggbb")
    grams: float | None = None
    metres: float | None = None


class Plate(BaseModel):
    """One print. The numbers are missing when the file is not sliced."""

    number: int
    name: str = ""
    seconds: int | None = None
    grams: float | None = None
    layers: int | None = None
    filaments: list[Filament] = []
    objects: list[str] = Field(default=[], description="Names given by the slicer")
    picture: bool = False


# A file could bring hundreds of them.
MOST_PHOTOS = 24


class Details(BaseModel):
    """Everything that was read from a file."""

    slicer: str | None = None
    printer: str | None = None
    nozzle: float | None = Field(default=None, description="In mm")
    layer_height: float | None = Field(default=None, description="In mm")
    plates: list[Plate] = Field(
        default=[], description="A CAD file has one, with its preview and nothing else"
    )
    personal: list[Personal] = Field(
        default=[],
        description="What the file says about people. Removed from public downloads, for the "
        "formats that can be cleaned",
    )
    program: str | None = Field(default=None, description="The CAD program that wrote the file")
    material: str | None = None
    mass: float | None = Field(default=None, description="Worked out by a CAD program, in grams")
    variant: str | None = Field(default=None, description="The one that was saved last")
    photos: int = Field(
        default=0,
        ge=0,
        le=MOST_PHOTOS,
        description="Photos of the object that a 3MF brings along, its cover first",
    )
    variants: list[str] = Field(default=[], description="When the file holds several of an object")
