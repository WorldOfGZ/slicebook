"""What a sliced file, or a slicer project, says about itself."""

from enum import StrEnum

from pydantic import BaseModel, Field


class Personal(StrEnum):
    """Something about a person that a slicer wrote in a file."""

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


class Details(BaseModel):
    """Everything that was read from a file."""

    slicer: str | None = None
    printer: str | None = None
    nozzle: float | None = Field(default=None, description="In mm")
    layer_height: float | None = Field(default=None, description="In mm")
    plates: list[Plate] = []
    personal: list[Personal] = Field(
        default=[], description="What the file says about people. Removed from public downloads"
    )
