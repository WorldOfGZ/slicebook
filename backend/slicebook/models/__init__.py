"""SQLAlchemy models. Import every model here so that Alembic sees it."""

from slicebook.models.base import Base
from slicebook.models.setting import Setting

__all__ = ["Base", "Setting"]
