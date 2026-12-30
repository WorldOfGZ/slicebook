"""What is bought ready made, such as screws: one list for every project (docs/adr/0048).

Every account sees it, and all but those that can only view change it. It never gives the name of a
project to someone who does not see that project.
"""

import unicodedata
import uuid
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import (
    Article,
    ArticleCategory,
    ArticleShape,
    Hardware,
    Project,
    Role,
    User,
)
from slicebook.services import rights
from slicebook.storage import locks

# As many of one as an object may take.
MOST = 9999


@dataclass(frozen=True)
class Described:
    """An article as someone describes it, or as an export does."""

    name: str
    # The price of a pack, and how many are in it.
    price: float | None = None
    pack: int = 1
    reference: str = ""
    link: str = ""
    # By its name: one that nobody wrote yet is made, and looks like this.
    category: str = ""
    shape: ArticleShape | None = None


@dataclass(frozen=True)
class Use:
    """A project that takes an article."""

    project_id: uuid.UUID
    project: str
    quantity: int


@dataclass(frozen=True)
class Listed:
    """An article, and who needs it."""

    article: Article
    # Among the projects that the account sees.
    uses: Sequence[Use]
    # How many it does not see.
    elsewhere: int


def key(name: str) -> str:
    """What the ways to write a name have in common: "Écrou M4 x 8" is also "ecrou M4x8"."""
    text = unicodedata.normalize("NFKD", name.casefold().replace("\N{MULTIPLICATION SIGN}", "x"))
    return "".join(one for one in text if not one.isspace() and not unicodedata.combining(one))


@contextmanager
def alone() -> Iterator[None]:
    """Work on the list while nobody else does.

    Nothing may be waiting to be saved before, and everything is saved before leaving: the database
    lets a single one write, and would wait for who waits here.
    """
    with locks.held(locks.ARTICLES):
        yield


def _all(db: Session) -> Sequence[Article]:
    """The list as it is now, whatever this session read before."""
    query = select(Article).order_by(Article.id).execution_options(populate_existing=True)
    return db.scalars(query).all()


def named(db: Session, name: str) -> Article | None:
    """The article that has this name, however it is written."""
    wanted = key(name)
    return next((one for one in _all(db) if key(one.name) == wanted), None)


# Reading it


def by_name(db: Session) -> list[Article]:
    """Every article."""
    return sorted(_all(db), key=lambda one: key(one.name))


def listed(db: Session, user: User) -> list[Listed]:
    """Every article by name, with the projects that need it."""
    return _with_uses(db, user, by_name(db))


def one_listed(db: Session, user: User, article: Article) -> Listed:
    """One of them."""
    return _with_uses(db, user, [article])[0]


def _with_uses(db: Session, user: User, articles: Iterable[Article]) -> list[Listed]:
    query = (
        select(Hardware.article_id, Hardware.quantity, Project.id, Project.title)
        .join(Project, Hardware.project_id == Project.id)
        .order_by(Project.title, Project.id)
    )
    seen: defaultdict[uuid.UUID, list[Use]] = defaultdict(list)
    for article_id, quantity, project_id, title in db.execute(rights.visible(query, user)):
        seen[article_id].append(Use(project_id, title, quantity))
    needed = Counter(db.scalars(select(Hardware.article_id)))
    return [
        Listed(one, seen[one.id], max(0, needed[one.id] - len(seen[one.id]))) for one in articles
    ]


def categories(db: Session) -> list[ArticleCategory]:
    """The categories, by name."""
    query = select(ArticleCategory).execution_options(populate_existing=True)
    return sorted(db.scalars(query), key=lambda one: key(one.name))


# Changing it. What projects say of their articles in the library follows (services/changes.py).


def _check(user: User) -> None:
    if user.role == Role.VIEWER:
        raise AppError(ErrorCode.FORBIDDEN, "This account can only view", 403)


def add(db: Session, user: User, described: Described) -> Article:
    """Put an article on the list. A name is there once."""
    _check(user)
    with alone():
        if named(db, described.name):
            raise _exists()
        article = _make(db, user.id, described)
        db.commit()
    return article


def _make(db: Session, author: uuid.UUID | None, described: Described) -> Article:
    article = Article(created_by=author)
    _write(db, article, author, described)
    db.add(article)
    db.flush()
    return article


def change(db: Session, user: User, article_id: uuid.UUID, described: Described) -> Article:
    """Correct an article, for every project that needs it."""
    _check(user)
    with alone():
        article = find(db, article_id)
        other = named(db, described.name)
        if other and other is not article:
            raise _exists()
        _write(db, article, user.id, described)
        db.flush()
        _tidy(db)
        _tell(db, [article.id])
        db.commit()
    return article


def _write(db: Session, article: Article, author: uuid.UUID | None, described: Described) -> None:
    category = _category(db, author, described)
    article.name, article.category = described.name, category
    article.price, article.pack = described.price, described.pack
    article.reference, article.link = described.reference, described.link


def delete(db: Session, user: User, article_id: uuid.UUID) -> None:
    """Take an article off the list, for good. One that a project needs stays."""
    _check(user)
    with alone():
        article = find(db, article_id)
        if db.scalar(select(Hardware.id).where(Hardware.article_id == article_id).limit(1)):
            raise AppError(ErrorCode.ARTICLE_USED, "A project needs this article", 409)
        db.delete(article)
        db.flush()
        _tidy(db)
        db.commit()


def find(db: Session, article_id: uuid.UUID) -> Article:
    """One of the list, or a "not found" error."""
    article = db.get(Article, article_id, populate_existing=True)
    if article is None:
        raise AppError(ErrorCode.NOT_FOUND, "Unknown article", 404)
    return article


def _tell(db: Session, articles: Iterable[uuid.UUID]) -> None:
    """Have the projects that need them write it down. Not a change of theirs: no date moves."""
    needing = select(Hardware.project_id).where(Hardware.article_id.in_(articles))
    db.execute(
        update(Project)
        .where(Project.id.in_(needing))
        .values(copies_due=True, updated_at=Project.updated_at)
        .execution_options(synchronize_session=False)
    )


# For a project. All of these are called alone.


def pick(db: Session, author: uuid.UUID | None, described: Described) -> Article:
    """The article that has this name, made when there is none.

    What is known of it wins over what a project says, except for a price that nobody gave.
    """
    return pick_all(db, author, [described])[0]


def pick_all(
    db: Session, author: uuid.UUID | None, described: Iterable[Described]
) -> list[Article]:
    """The same for several of them. The list is only read once, however long both are."""
    known: dict[str, Article] = {}
    for article in _all(db):
        known.setdefault(key(article.name), article)
    found: list[Article] = []
    for one in described:
        article = known.get(key(one.name))
        if article is None:
            article = known[key(one.name)] = _make(db, author, one)
        elif article.price is None and one.price is not None:
            cost(db, article, one.price, one.pack)
        found.append(article)
    return found


def cost(db: Session, article: Article, price: float, pack: int = 1) -> None:
    """Give an article its price, for every project that needs it."""
    article.price, article.pack = price, pack
    db.flush()
    _tell(db, [article.id])


def need(project: Project, article: Article, quantity: int, author: uuid.UUID | None) -> Hardware:
    """Have an object take an article, or more of it."""
    if line := more(project, article, quantity):
        return line
    line = Hardware(article_id=article.id, article=article, quantity=quantity, created_by=author)
    project.hardware.append(line)
    return line


def more(project: Project, article: Article, quantity: int) -> Hardware | None:
    """The same, only if the object takes some already."""
    for line in project.hardware:
        if line.article_id == article.id:
            line.quantity = min(MOST, line.quantity + quantity)
            return line
    return None


def again(db: Session, row: Mapping[str, Any]) -> Article:
    """The article of a line that was in the trash. It may have gone since, or changed its name."""
    if known := row.get("article_id"):
        article = db.get(Article, uuid.UUID(known), populate_existing=True)
        if article is not None:
            return article
    # Lines that were deleted before v0.5 had a price of their own.
    said = {"price": row["price"], **row.get("article", {})}
    shape = said.pop("shape", None)
    described = Described(name=row["name"], shape=shape and ArticleShape(shape), **said)
    author = row["created_by"]
    return pick(db, author and uuid.UUID(author), described)


# Categories


def _category(
    db: Session, author: uuid.UUID | None, described: Described
) -> ArticleCategory | None:
    """The one that has this name, made when there is none."""
    if not described.category:
        return None
    wanted = key(described.category)
    for one in categories(db):
        if key(one.name) == wanted:
            return one
    made = ArticleCategory(
        name=described.category, shape=described.shape or ArticleShape.BOX, created_by=author
    )
    db.add(made)
    return made


def _tidy(db: Session) -> None:
    """A category goes with its last article."""
    used = set(db.scalars(select(Article.category_id)))
    for one in categories(db):
        if one.id not in used:
            db.delete(one)


def change_category(
    db: Session, user: User, category_id: uuid.UUID, name: str, shape: ArticleShape
) -> ArticleCategory:
    """Rename it, or have it look otherwise."""
    _check(user)
    with alone():
        category = _find_category(db, category_id)
        if any(key(one.name) == key(name) for one in categories(db) if one is not category):
            raise AppError(ErrorCode.CATEGORY_EXISTS, "Another category has this name", 409)
        category.name, category.shape = name, shape
        db.flush()
        _tell(db, _in(db, category_id))
        db.commit()
    return category


def delete_category(db: Session, user: User, category_id: uuid.UUID) -> None:
    """Leave its articles without a category."""
    _check(user)
    with alone():
        category = _find_category(db, category_id)
        articles = _in(db, category_id)
        db.execute(
            update(Article).where(Article.category_id == category_id).values(category_id=None)
        )
        db.delete(category)
        _tell(db, articles)
        db.commit()


def _in(db: Session, category_id: uuid.UUID) -> Sequence[uuid.UUID]:
    return db.scalars(select(Article.id).where(Article.category_id == category_id)).all()


def _find_category(db: Session, category_id: uuid.UUID) -> ArticleCategory:
    category = db.get(ArticleCategory, category_id, populate_existing=True)
    if category is None:
        raise AppError(ErrorCode.NOT_FOUND, "Unknown category", 404)
    return category


def _exists() -> AppError:
    return AppError(ErrorCode.ARTICLE_EXISTS, "Another article has this name", 409)
