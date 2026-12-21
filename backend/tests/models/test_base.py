"""Columns shared by every table."""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.exc import StatementError
from sqlalchemy.orm import Session

from slicebook.core.database import get_engine, upgrade_database
from slicebook.models import Setting


@pytest.fixture
def session() -> Session:
    upgrade_database()
    return Session(get_engine())


def test_identifiers_sort_by_creation(session: Session) -> None:
    """UUIDv7 keys follow insertion order, which keeps indexes compact."""
    with session:
        for index in range(5):
            session.add(Setting(key=f"key-{index}", value=index))
            session.flush()
        keys = session.scalars(select(Setting.key).order_by(Setting.id)).all()
    assert keys == [f"key-{index}" for index in range(5)]


def test_dates_come_back_in_utc(session: Session) -> None:
    """Whatever zone a date is written in, it is read back as UTC."""
    paris = datetime(2026, 12, 21, 18, 0, tzinfo=timezone(timedelta(hours=1)))
    with session:
        session.add(Setting(key="date", value=None, created_at=paris))
        session.commit()
        session.expire_all()
        stored = session.scalars(select(Setting)).one().created_at
    assert stored == paris
    assert stored.tzinfo is UTC


def test_a_date_without_timezone_is_refused(session: Session) -> None:
    """Guessing the zone would silently shift dates."""
    with session, pytest.raises(StatementError, match="naive datetime refused"):
        session.add(Setting(key="date", value=None, created_at=datetime(2026, 12, 21)))
        session.flush()
