"""What is bought ready made for an object, such as its screws and its magnets (docs/adr/0035).

A project says how many it takes. What each one is, and its price, is said once for all of them
(services/articles.py).
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import Article, Hardware, TrashKind, User
from slicebook.services import articles, changes, trash


def add(
    db: Session, project_id: uuid.UUID, user: User, wanted: Sequence[tuple[uuid.UUID, int]]
) -> list[Hardware]:
    """Take articles of the list, each so many times. What the object has already adds up."""
    with changes.to(db, project_id) as project, articles.alone():
        lines = [
            articles.need(project, articles.find(db, article_id), quantity, user.id)
            for article_id, quantity in wanted
        ]
        db.commit()
    return lines


@dataclass(frozen=True)
class Named:
    """What someone types."""

    name: str
    quantity: int
    # Of one.
    price: float | None
    # A token that reaches one project does not change the price of an article: all of them have it.
    alone: bool = False


def add_named(db: Session, project_id: uuid.UUID, user: User, named: Named) -> Hardware:
    """The same by its name, for who does not know the list."""
    with changes.to(db, project_id) as project, articles.alone():
        line = articles.need(project, _article(db, user, named), named.quantity, user.id)
        db.commit()
    return line


def change(
    db: Session, project_id: uuid.UUID, user: User, hardware_id: uuid.UUID, named: Named
) -> Hardware:
    """Take another article instead, or another number of it."""
    with changes.to(db, project_id) as project, articles.alone():
        line = changes.child(project.hardware, hardware_id)
        article = _article(db, user, named)
        if any(one.article_id == article.id for one in project.hardware if one is not line):
            raise AppError(ErrorCode.ARTICLE_EXISTS, "Another line has this article", 409)
        line.article, line.quantity = article, named.quantity
        db.commit()
    return line


def _article(db: Session, user: User, named: Named) -> Article:
    """The article that someone names, with the price of one. No price changes nothing."""
    if named.alone and named.price is not None:
        there = articles.named(db, named.name)
        if there and there.each != named.price:
            raise AppError(
                ErrorCode.FORBIDDEN,
                "This token is limited to one project, and all of them share the price of articles",
                403,
            )
    article = articles.pick(db, user.id, articles.Described(named.name, price=named.price))
    if named.price is not None and named.price != article.each:
        articles.cost(db, article, named.price)
    return article


def count(db: Session, project_id: uuid.UUID, hardware_id: uuid.UUID, quantity: int) -> Hardware:
    """Say how many an object takes."""
    with changes.to(db, project_id) as project:
        line = changes.child(project.hardware, hardware_id)
        line.quantity = quantity
    return line


def delete(db: Session, project_id: uuid.UUID, actor: User, hardware_id: uuid.UUID) -> None:
    """Move it to the trash. The article stays on the list."""
    with changes.to(db, project_id) as project:
        line = changes.child(project.hardware, hardware_id)
        content = trash.content_of(hardware=[line])
        trash.put(db, project, actor, kind=TrashKind.HARDWARE, title=line.name, content=content)
