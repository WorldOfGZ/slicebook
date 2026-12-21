"""What a browser measures and draws. The server does not read geometry (docs/adr/0016)."""

from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-f]{6}$")]
_Length = Annotated[float, Field(gt=0, le=100_000)]


class Shape(BaseModel):
    """Size and volume of an object."""

    x: _Length = Field(description="In mm, like the others")
    y: _Length
    z: _Length
    volume: float = Field(ge=0, le=1e12, description="In mm3")


class Drawing(Shape):
    """What comes with the picture of an object."""

    scale: float = Field(gt=0, le=1000, description="Size of a pixel, in mm")
    color: Color


class Picture(BaseModel):
    """A picture of an object on nothing, with its shadow. Always from the same angle."""

    width: int
    height: int
    scale: float = Field(description="Size of a pixel, in mm")
    color: str
    tag: str = Field(description="Changes with the picture")
