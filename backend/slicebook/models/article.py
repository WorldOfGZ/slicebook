"""What is bought ready made, once for every project (docs/adr/0048)."""

import uuid
from enum import StrEnum

from sqlalchemy import Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from slicebook.models.account import text_enum
from slicebook.models.base import Base


class ArticleShape(StrEnum):
    """What the articles of a category look like. The interface draws them."""

    SCREW = "screw"
    NUT = "nut"
    WASHER = "washer"
    INSERT = "insert"
    STANDOFF = "standoff"
    DISC = "disc"
    BEARING = "bearing"
    SPRING = "spring"
    ROD = "rod"
    CABLE = "cable"
    BOARD = "board"
    BOTTLE = "bottle"
    BOX = "box"


class ArticleCategory(Base):
    """A word of the people who use it. It goes with its last article."""

    __tablename__ = "article_categories"

    name: Mapped[str] = mapped_column(String(60))
    shape: Mapped[ArticleShape] = mapped_column(text_enum(ArticleShape))


class Article(Base):
    """Something that is bought, such as a screw. Every account sees it."""

    __tablename__ = "articles"

    name: Mapped[str] = mapped_column(String(120))
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("article_categories.id", ondelete="SET NULL"), default=None
    )
    # As the shop or the standard calls it, such as DIN 912.
    reference: Mapped[str] = mapped_column(String(80), default="")
    # Only ever opened by a person.
    link: Mapped[str] = mapped_column(String(2000), default="")
    # Of a pack, in the currency of the costs (integrations/cost).
    price: Mapped[float | None] = mapped_column(Float, default=None)
    pack: Mapped[int] = mapped_column(default=1)

    category: Mapped[ArticleCategory | None] = relationship(lazy="joined")

    @property
    def each(self) -> float | None:
        """What one costs."""
        return None if self.price is None else round(self.price / self.pack, 6)
