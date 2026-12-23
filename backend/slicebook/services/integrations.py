"""Switching integrations on, and asking them things (docs/adr/0020).

One that fails never takes the rest with it: its state is kept, and shown in the settings. Nothing
else is kept in memory but the last answer to what every page asks (``lately``). Both are forgotten
when the settings change, which applies at once, without a restart.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from threading import Lock
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.core.logging import get_logger
from slicebook.integrations import catalogue
from slicebook.integrations.contract import (
    Capability,
    Integration,
    IntegrationError,
    Manifest,
    Problem,
)
from slicebook.models import AuditAction, IntegrationConfig, Printer, User
from slicebook.models.base import utc_now
from slicebook.services import audit, integration_settings
from slicebook.services.integration_settings import FormField, Values

logger = get_logger(__name__)


@dataclass(frozen=True)
class State:
    """How the last exchange went."""

    problem: Problem | None
    at: datetime


@dataclass(frozen=True)
class Overview:
    """An integration of the catalogue, as an administrator sees it."""

    manifest: Manifest
    enabled: bool
    fields: list[FormField]
    # None until something was asked.
    state: State | None


@dataclass(frozen=True)
class _Answer:
    """What an integration said, and until when nobody asks it again."""

    given: Any
    until: float


# In seconds. Longer when it does not answer: people would wait for nothing at each page.
_FRESH: Final = 60
_AWAY: Final = 300

_states: dict[str, State] = {}
_answers: dict[str, _Answer] = {}
_asking = Lock()


def forget() -> None:
    """Forget everything that is kept in memory."""
    _states.clear()
    _answers.clear()


def overview(db: Session) -> list[Overview]:
    """Every integration, switched on or not."""
    rows = _rows(db)
    return [
        Overview(
            manifest,
            enabled=name in rows and rows[name].enabled,
            fields=integration_settings.form(name, rows[name].settings if name in rows else {}),
            state=_states.get(name),
        )
        for name, manifest in catalogue.manifests().items()
        if not manifest.several
    ]


def features(db: Session) -> list[Capability]:
    """What the integrations that are switched on can do."""
    rows = _rows(db)
    printers = db.scalar(select(Printer.id).where(Printer.integration.is_not(None)).limit(1))
    return sorted(
        {
            capability
            for name, manifest in catalogue.manifests().items()
            if name in rows and rows[name].enabled
            for capability in manifest.capabilities
        }
        | ({Capability.PRINTER_SOURCE} if printers else set())
    )


def configure(db: Session, actor: User, name: str, *, enabled: bool, values: Values) -> None:
    """Save the settings of an integration, and switch it on or off."""
    if name not in catalogue.manifests() or catalogue.manifests()[name].several:
        raise AppError(ErrorCode.NOT_FOUND, "Unknown integration", 404)
    row = _rows(db).get(name) or IntegrationConfig(integration=name, settings={})
    if enabled or values:
        row.settings = integration_settings.validated(name, row.settings, values)
    row.enabled = enabled
    db.add(row)
    _states.pop(name, None)
    _answers.pop(name, None)
    detail = f"{name}: {'on' if enabled else 'off'}"
    audit.record(db, AuditAction.INTEGRATION_CHANGED, actor, detail=detail)
    db.commit()


def check(db: Session, name: str) -> None:
    """Try an integration that is switched on. Its state says how it went."""
    row = _rows(db).get(name)
    if row is None or not row.enabled:
        return
    _answers.pop(name, None)
    try:
        _asked(name, lambda: integration_settings.start(name, row.settings).check())
    except IntegrationError:
        # The state says it.
        return


def switched_on[T: Integration](db: Session, kind: type[T]) -> tuple[str, T] | None:
    """The integration that can answer this kind of question, with its name."""
    for name, row in _rows(db).items():
        if not row.enabled or not issubclass(catalogue.load(name), kind):
            continue
        try:
            found = integration_settings.start(name, row.settings)
        except IntegrationError as exc:
            _states[name] = State(exc.problem, utc_now())
            continue
        if isinstance(found, kind):
            return name, found
    return None


def tried[T: Integration](db: Session, name: str, kind: type[T], values: Values) -> T:
    """An integration with settings that are not saved, to see what they would give."""
    if name not in catalogue.manifests() or not issubclass(catalogue.load(name), kind):
        raise AppError(ErrorCode.NOT_FOUND, "Unknown integration", 404)
    row = _rows(db).get(name)
    settings = integration_settings.validated(name, row.settings if row else {}, values)
    found = integration_settings.start(name, settings)
    if not isinstance(found, kind):  # pragma: no cover - its class was looked at above
        raise TypeError(name)
    return found


def ask[T: Integration, R](found: tuple[str, T], question: Callable[[T], R]) -> R:
    """Ask something, and remember how it went. Raises ``IntegrationError``, and nothing else."""
    name, integration = found
    return _asked(name, lambda: question(integration))


def lately[T: Integration, R](found: tuple[str, T], question: Callable[[T], R], unknown: R) -> R:
    """The same, for the one question of an integration that every page asks. Never raises.

    The answer may be a minute old, or older while the other side is away. ``unknown`` is for one
    that never answered.
    """
    name, _integration = found

    def recent() -> _Answer | None:
        known = _answers.get(name)
        return known if known and time.monotonic() < known.until else None

    if known := recent():
        return known.given
    # One at a time: those who wait take the answer that the first one gets.
    with _asking:
        if known := recent():
            return known.given
        try:
            answer = _Answer(ask(found, question), time.monotonic() + _FRESH)
        except IntegrationError:
            last = _answers.get(name)
            answer = _Answer(last.given if last else unknown, time.monotonic() + _AWAY)
        _answers[name] = answer
    return answer.given


def _asked[R](name: str, question: Callable[[], R]) -> R:
    started = time.monotonic()
    try:
        answer = question()
    except IntegrationError as exc:
        _states[name] = State(exc.problem, utc_now())
        logger.warning("an integration failed", integration=name, problem=exc.problem.value)
        raise
    except Exception as exc:
        # A mistake of ours stays inside too.
        _states[name] = State(Problem.INTERNAL, utc_now())
        logger.error(
            "an integration failed", integration=name, error=type(exc).__name__, exc_info=exc
        )
        raise IntegrationError(Problem.INTERNAL, done=None) from exc
    _states[name] = State(None, utc_now())
    seconds = round(time.monotonic() - started, 2)
    logger.debug("an integration answered", integration=name, seconds=seconds)
    return answer


def _rows(db: Session) -> dict[str, IntegrationConfig]:
    known = catalogue.manifests()
    rows = db.scalars(select(IntegrationConfig).order_by(IntegrationConfig.integration))
    # One that was removed from the application leaves its row.
    return {row.integration: row for row in rows if row.integration in known}
