"""What administrators chose for each integration (docs/adr/0020)."""

from typing import Any

from sqlalchemy import JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from slicebook.models.base import Base


class IntegrationConfig(Base):
    """One integration of the catalogue. No row: it was never switched on."""

    __tablename__ = "integrations"

    integration: Mapped[str] = mapped_column(String(40), unique=True)
    enabled: Mapped[bool] = mapped_column(default=False)
    # Passwords are encrypted (core/crypto.py).
    settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
