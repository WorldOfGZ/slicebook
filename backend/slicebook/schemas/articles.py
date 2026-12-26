"""What is bought ready made, once for every project."""

import uuid
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from slicebook.models import ArticleShape
from slicebook.schemas.projects import Origin, Title

type CategoryName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)
]


class NewArticle(BaseModel):
    """Describe an article. Changing one replaces all of it."""

    name: Title
    category: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] = Field(
        default="", description="Its name. One that nobody wrote yet is made"
    )
    shape: ArticleShape = Field(
        default=ArticleShape.BOX, description="What a category looks like when it is made"
    )
    reference: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = Field(
        default="", description="As the shop or the standard calls it, such as DIN 912"
    )
    link: Origin = Field(default="", description="Where it is bought. The server never visits it")
    price: float | None = Field(
        default=None, ge=0, le=100_000, description="Of a pack, in the currency of the costs"
    )
    pack: int = Field(default=1, ge=1, le=100_000, description="How many are in a pack")


class ArticleUse(BaseModel):
    """A project that takes an article."""

    model_config = ConfigDict(from_attributes=True)

    project_id: uuid.UUID
    project: str = Field(description="Its title")
    quantity: int


class Article(BaseModel):
    """Something that is bought ready made. Every account sees it."""

    id: uuid.UUID
    name: str
    category_id: uuid.UUID | None
    reference: str
    link: str
    price: float | None = Field(description="Of a pack, in the currency of the costs")
    pack: int
    each: float | None = Field(description="The price of one")
    uses: list[ArticleUse] = Field(description="The projects that take it and that the caller sees")
    elsewhere: int = Field(description="How many others take it")


class ArticleCategory(BaseModel):
    """A word that puts articles together. It goes with its last article."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    shape: ArticleShape


class CategoryUpdate(BaseModel):
    """Rename a category, or have it look otherwise."""

    name: CategoryName
    shape: ArticleShape


class Articles(BaseModel):
    """All the articles, by name."""

    articles: list[Article]
    categories: list[ArticleCategory]
    currency: str | None = Field(
        description="Null while no integration works costs out: nobody asks for a price then"
    )
