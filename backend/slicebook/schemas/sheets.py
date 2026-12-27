"""What is left to print and to buy for some objects of a project."""

import uuid
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from slicebook.models import ArticleShape
from slicebook.services.articles import MOST as MOST_ARTICLES
from slicebook.services.sheets import MOST

type Objects = Annotated[int, Field(ge=1, le=MOST)]


class SheetPrint(BaseModel):
    """A file to print, or one of its plates, and how many times."""

    file_id: uuid.UUID
    number: int = Field(description="The version to print: the good one, or the last")
    plate: int | None = Field(description="Null when the file has only one")
    needed: int = Field(description="How many prints it takes for all the objects")
    ticked: list[int] = Field(description="The boxes that are ticked, from 1 to ``needed``")
    noted: int = Field(description="How many of them good prints of the journal ticked")


class SheetArticle(BaseModel):
    """An article to buy, and how many."""

    hardware_id: uuid.UUID
    shape: ArticleShape = Field(description="How the interface draws it")
    needed: int = Field(description="How many it takes for all the objects")
    have: int = Field(
        description="How many someone said to have. Its box is ticked when there are enough"
    )


class SheetFilament(BaseModel):
    """A filament that the spools lack, which someone has all the same."""

    filament: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    grams: float = Field(ge=0, le=100_000_000, description="0 when there is none any more")


class Sheet(BaseModel):
    """What is left to print and to buy, with what is ticked."""

    objects: int = Field(description="How many objects it is for")
    prints: list[SheetPrint]
    articles: list[SheetArticle]
    filaments: list[SheetFilament]


class SheetUpdate(BaseModel):
    """Say how many objects it is for."""

    objects: Objects


class SheetTick(BaseModel):
    """Tick the box of a print, or untick it."""

    file_id: uuid.UUID
    plate: int | None = Field(default=None, ge=1, le=1000)
    box: int = Field(ge=1, le=MOST * 999)
    ticked: bool


class SheetHave(BaseModel):
    """Say how many of an article one has."""

    have: int = Field(ge=0, le=MOST * MOST_ARTICLES)
