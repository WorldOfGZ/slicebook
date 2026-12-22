"""Switching integrations on, and asking them things (docs/adr/0020).

One that fails never takes the rest with it: its state is kept, and shown in the settings. Nothing
is kept in memory but that state, so a change applies at once, without a restart.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import SecretStr, ValidationError
from pydantic.fields import FieldInfo
from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.core import crypto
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
from slicebook.integrations.outgoing import IS_ADDRESS
from slicebook.models import AuditAction, IntegrationConfig, User
from slicebook.models.base import utc_now
from slicebook.services import audit

logger = get_logger(__name__)

type Values = dict[str, Any]


class Kind(StrEnum):
    """What to type in a field."""

    TEXT = "text"
    URL = "url"
    SECRET = "secret"  # noqa: S105 - the kind of a field
    NUMBER = "number"


@dataclass(frozen=True)
class FormField:
    """A setting of an integration, for a form made by the interface."""

    name: str
    kind: Kind
    required: bool
    # Never the one of a secret, only whether there is one.
    value: str | float | None
    known: bool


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


_states: dict[str, State] = {}


def overview(db: Session) -> list[Overview]:
    """Every integration, switched on or not."""
    rows = _rows(db)
    return [
        Overview(
            manifest,
            enabled=name in rows and rows[name].enabled,
            fields=_form(name, rows[name].settings if name in rows else {}),
            state=_states.get(name),
        )
        for name, manifest in catalogue.manifests().items()
    ]


def features(db: Session) -> list[Capability]:
    """What the integrations that are switched on can do."""
    rows = _rows(db)
    return sorted(
        {
            capability
            for name, manifest in catalogue.manifests().items()
            if name in rows and rows[name].enabled
            for capability in manifest.capabilities
        }
    )


def configure(db: Session, actor: User, name: str, *, enabled: bool, values: Values) -> None:
    """Save the settings of an integration, and switch it on or off."""
    if name not in catalogue.manifests():
        raise AppError(ErrorCode.NOT_FOUND, "Unknown integration", 404)
    row = _rows(db).get(name) or IntegrationConfig(integration=name, settings={})
    settings = _merged(name, row.settings, values)
    if enabled or values:
        try:
            catalogue.load(name).settings_type.model_validate(_open(name, settings))
        except ValidationError as exc:
            raise AppError(ErrorCode.WRONG_SETTINGS, "Check the settings", 422) from exc
    row.enabled, row.settings = enabled, settings
    db.add(row)
    _states.pop(name, None)
    detail = f"{name}: {'on' if enabled else 'off'}"
    audit.record(db, AuditAction.INTEGRATION_CHANGED, actor, detail=detail)
    db.commit()


def check(db: Session, name: str) -> None:
    """Try an integration that is switched on. Its state says how it went."""
    row = _rows(db).get(name)
    if row is None or not row.enabled:
        return
    try:
        _asked(name, lambda: _start(name, row.settings).check())
    except IntegrationError:
        # The state says it.
        return


def switched_on[T: Integration](db: Session, kind: type[T]) -> tuple[str, T] | None:
    """The integration that can answer this kind of question, with its name."""
    for name, row in _rows(db).items():
        if not row.enabled or not issubclass(catalogue.load(name), kind):
            continue
        try:
            found = _start(name, row.settings)
        except IntegrationError as exc:
            _states[name] = State(exc.problem, utc_now())
            continue
        if isinstance(found, kind):
            return name, found
    return None


def ask[T: Integration, R](found: tuple[str, T], question: Callable[[T], R]) -> R:
    """Ask something, and remember how it went. Raises ``IntegrationError``, and nothing else."""
    name, integration = found
    return _asked(name, lambda: question(integration))


def _asked[R](name: str, question: Callable[[], R]) -> R:
    try:
        answer = question()
    except IntegrationError as exc:
        _states[name] = State(exc.problem, utc_now())
        logger.warning("integration", integration=name, problem=exc.problem.value)
        raise
    except Exception as exc:
        # A mistake of ours stays inside too.
        _states[name] = State(Problem.INTERNAL, utc_now())
        logger.error("integration", integration=name, error=type(exc).__name__)
        raise IntegrationError(Problem.INTERNAL, done=None) from exc
    _states[name] = State(None, utc_now())
    return answer


def _start(name: str, settings: Values) -> Integration:
    kind = catalogue.load(name)
    try:
        return kind(kind.settings_type.model_validate(_open(name, settings)))  # type: ignore[call-arg]
    except ValidationError as exc:
        raise IntegrationError(Problem.SETTINGS) from exc


def _rows(db: Session) -> dict[str, IntegrationConfig]:
    known = catalogue.manifests()
    rows = db.scalars(select(IntegrationConfig).order_by(IntegrationConfig.integration))
    # One that was removed from the application leaves its row.
    return {row.integration: row for row in rows if row.integration in known}


# Settings


def _fields(name: str) -> dict[str, FieldInfo]:
    return catalogue.load(name).settings_type.model_fields


def _kind(field: FieldInfo) -> Kind:
    if field.annotation == SecretStr | None:
        return Kind.SECRET
    if field.annotation in {int, float}:
        return Kind.NUMBER
    return Kind.URL if IS_ADDRESS in field.metadata else Kind.TEXT


def _form(name: str, settings: Values) -> list[FormField]:
    found = []
    for key, field in _fields(name).items():
        kind = _kind(field)
        value = settings.get(key, None if field.is_required() else field.default)
        secret = kind == Kind.SECRET
        found.append(
            FormField(key, kind, field.is_required(), None if secret else value, known=bool(value))
        )
    return found


def _merged(name: str, old: Values, new: Values) -> Values:
    """What to keep: a secret that is not given stays, unless it would go to another address."""
    fields = {key: _kind(field) for key, field in _fields(name).items()}
    if unknown := new.keys() - fields.keys():
        raise AppError(ErrorCode.WRONG_SETTINGS, f"Unknown settings: {sorted(unknown)}", 422)
    moved = any(
        kind == Kind.URL and key in new and new[key] != old.get(key) for key, kind in fields.items()
    )
    merged: Values = {}
    for key, kind in fields.items():
        if kind != Kind.SECRET:
            if key in new or key in old:
                merged[key] = new.get(key, old.get(key))
        elif new.get(key):
            merged[key] = crypto.encrypt(str(new[key]))
        elif new.get(key) is None and key in old and not moved:
            merged[key] = old[key]
    return merged


def _open(name: str, settings: Values) -> Values:
    """The settings as the integration reads them."""
    opened = dict(settings)
    for key, field in _fields(name).items():
        if _kind(field) == Kind.SECRET and opened.get(key):
            opened[key] = _decrypt(opened[key])
    return opened


def _decrypt(value: str) -> str | None:
    try:
        return crypto.decrypt(value)
    except crypto.InvalidToken:
        # The key of the instance was lost: the secret has to be typed again.
        return None
