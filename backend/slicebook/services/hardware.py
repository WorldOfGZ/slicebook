"""What is bought ready made for an object, such as its screws and its magnets (docs/adr/0035)."""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.models import Hardware, Project, ProjectRole, TrashKind, User
from slicebook.services import changes, copies, trash


@dataclass(frozen=True)
class Article:
    """Something that can be bought, and the price of one."""

    name: str
    price: float | None


def known(db: Session, user: User) -> list[Article]:
    """What is in the projects that someone can see, by name, with the last price that it got."""
    rows = db.scalars(
        select(Hardware)
        .join(Project, Hardware.project_id == Project.id)
        .where(copies.open_to(user, *ProjectRole))
        .order_by(Hardware.updated_at.desc(), Hardware.id.desc())
    )
    found: dict[str, Article] = {}
    for one in rows:
        key = one.name.casefold()
        if key not in found or found[key].price is None:
            found[key] = Article(found[key].name if key in found else one.name, one.price)
    return sorted(found.values(), key=lambda article: article.name.casefold())


def add(
    db: Session, project_id: uuid.UUID, user: User, article: Article, quantity: int
) -> Hardware:
    """Add something to the hardware of an object."""
    with changes.to(db, project_id) as project:
        one = Hardware(
            name=article.name, quantity=quantity, price=article.price, created_by=user.id
        )
        project.hardware.append(one)
    return one


def change(
    db: Session, project_id: uuid.UUID, hardware_id: uuid.UUID, article: Article, quantity: int
) -> Hardware:
    """Correct it."""
    with changes.to(db, project_id) as project:
        one = changes.child(project.hardware, hardware_id)
        one.name, one.quantity, one.price = article.name, quantity, article.price
    return one


def delete(db: Session, project_id: uuid.UUID, actor: User, hardware_id: uuid.UUID) -> None:
    """Move it to the trash."""
    with changes.to(db, project_id) as project:
        one = changes.child(project.hardware, hardware_id)
        content = trash.content_of(hardware=[one])
        trash.put(db, project, actor, kind=TrashKind.HARDWARE, title=one.name, content=content)
