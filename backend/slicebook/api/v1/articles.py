"""What is bought ready made, once for every project (docs/adr/0048)."""

import uuid

from fastapi import APIRouter, BackgroundTasks, status

from slicebook.api.access import CallerDep, Db
from slicebook.schemas.articles import (
    Article,
    ArticleCategory,
    Articles,
    ArticleUse,
    CategoryUpdate,
    NewArticle,
)
from slicebook.services import articles, changes, costs

router = APIRouter(prefix="/articles", tags=["articles"])
_DONE = status.HTTP_204_NO_CONTENT


def _describe(listed: articles.Listed) -> Article:
    one = listed.article
    return Article(
        id=one.id,
        name=one.name,
        category_id=one.category_id,
        reference=one.reference,
        link=one.link,
        price=one.price,
        pack=one.pack,
        each=one.each,
        uses=[ArticleUse.model_validate(use) for use in listed.uses],
        elsewhere=listed.elsewhere,
    )


def _described(body: NewArticle) -> articles.Described:
    return articles.Described(**body.model_dump())


@router.get("", operation_id="listArticles")
def list_articles(db: Db, caller: CallerDep) -> Articles:
    """Every article, with the projects that take it and that the caller sees."""
    return Articles(
        articles=[_describe(one) for one in articles.listed(db, caller.user)],
        categories=[ArticleCategory.model_validate(one) for one in articles.categories(db)],
        currency=costs.currency(db),
    )


@router.post("", operation_id="addArticle", status_code=status.HTTP_201_CREATED)
def add_article(db: Db, caller: CallerDep, body: NewArticle) -> Article:
    """Put an article on the list, for every project."""
    article = articles.add(db, caller.user, _described(body))
    return _describe(articles.one_listed(db, caller.user, article))


@router.put("/{article_id}", operation_id="updateArticle")
def update_article(
    db: Db, caller: CallerDep, article_id: uuid.UUID, body: NewArticle, tasks: BackgroundTasks
) -> Article:
    """Correct an article, for every project that takes it."""
    article = articles.change(db, caller.user, article_id, _described(body))
    tasks.add_task(changes.catch_up_later)
    return _describe(articles.one_listed(db, caller.user, article))


@router.delete("/{article_id}", operation_id="deleteArticle", status_code=_DONE)
def delete_article(db: Db, caller: CallerDep, article_id: uuid.UUID) -> None:
    """Take an article off the list, for good. Refused while a project takes it."""
    articles.delete(db, caller.user, article_id)


@router.put("/categories/{category_id}", operation_id="updateArticleCategory")
def update_article_category(
    db: Db, caller: CallerDep, category_id: uuid.UUID, body: CategoryUpdate, tasks: BackgroundTasks
) -> ArticleCategory:
    """Rename a category, or have it look otherwise."""
    category = articles.change_category(db, caller.user, category_id, body.name, body.shape)
    tasks.add_task(changes.catch_up_later)
    return ArticleCategory.model_validate(category)


@router.delete("/categories/{category_id}", operation_id="deleteArticleCategory", status_code=_DONE)
def delete_article_category(
    db: Db, caller: CallerDep, category_id: uuid.UUID, tasks: BackgroundTasks
) -> None:
    """Forget a category. Its articles stay, without one."""
    articles.delete_category(db, caller.user, category_id)
    tasks.add_task(changes.catch_up_later)
