"""What is bought ready made for an object, such as its screws and its magnets (docs/adr/0035).

A project says how many it takes. What each one is, and its price, is said once for all of them
(services/articles.py).
"""

import uuid
from collections.abc import Sequence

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


def add_named(  # noqa: PLR0913, PLR0917 - what someone types
    db: Session, project_id: uuid.UUID, user: User, name: str, quantity: int, price: float | None
) -> Hardware:
    """The same by its name, for who does not know the list."""
    with changes.to(db, project_id) as project, articles.alone():
        line = articles.need(project, _named(db, user, name, price), quantity, user.id)
        db.commit()
    return line


def change(  # noqa: PLR0913, PLR0917 - what someone types
    db: Session,
    project_id: uuid.UUID,
    user: User,
    hardware_id: uuid.UUID,
    name: str,
    quantity: int,
    price: float | None,
) -> Hardware:
    """Take another article instead, or another number of it."""
    with changes.to(db, project_id) as project, articles.alone():
        line = changes.child(project.hardware, hardware_id)
        article = _named(db, user, name, price)
        if any(one.article_id == article.id for one in project.hardware if one is not line):
            raise AppError(ErrorCode.ARTICLE_EXISTS, "Another line has this article", 409)
        line.article, line.quantity = article, quantity
        db.commit()
    return line


def _named(db: Session, user: User, name: str, price: float | None) -> Article:
    """The article that someone names, with the price of one. No price changes nothing."""
    article = articles.pick(db, user.id, articles.Described(name, price=price))
    if price is not None and price != article.each:
        articles.cost(db, article, price)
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
