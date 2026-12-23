"""The settings of integrations: their form, their secrets, and starting one with them."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from pydantic import SecretStr, ValidationError
from pydantic.fields import FieldInfo

from slicebook.core import crypto
from slicebook.core.errors import AppError, ErrorCode
from slicebook.integrations import catalogue
from slicebook.integrations.contract import (
    Group,
    Integration,
    IntegrationError,
    Problem,
    Suggestion,
)
from slicebook.integrations.outgoing import IS_ADDRESS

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
    # Those of a group come one after the other.
    group: str | None = None
    suggestion: Suggestion | None = None


def start(name: str, settings: Values) -> Integration:
    """An integration, ready to answer."""
    kind = catalogue.load(name)
    try:
        return kind(kind.settings_type.model_validate(_open(name, settings)))  # type: ignore[call-arg]
    except ValidationError as exc:
        raise IntegrationError(Problem.SETTINGS) from exc


def validated(name: str, old: Values, new: Values) -> Values:
    """The settings to keep. Refuses those that the integration would not accept."""
    settings = _merged(name, old, new)
    try:
        catalogue.load(name).settings_type.model_validate(_open(name, settings))
    except ValidationError as exc:
        raise AppError(ErrorCode.WRONG_SETTINGS, "Check the settings", 422) from exc
    return settings


def _fields(name: str) -> dict[str, FieldInfo]:
    return catalogue.load(name).settings_type.model_fields


def _kind(field: FieldInfo) -> Kind:
    if field.annotation == SecretStr | None:
        return Kind.SECRET
    if field.annotation in {int, float}:
        return Kind.NUMBER
    return Kind.URL if IS_ADDRESS in field.metadata else Kind.TEXT


def form(name: str, settings: Values) -> list[FormField]:
    """What to type, and what is saved."""
    found = []
    for key, field in _fields(name).items():
        kind = _kind(field)
        value = settings.get(key, None if field.is_required() else field.default)
        secret = kind == Kind.SECRET
        found.append(
            FormField(
                key,
                kind,
                field.is_required(),
                None if secret else value,
                known=bool(value),
                group=next((one.name for one in field.metadata if isinstance(one, Group)), None),
                suggestion=next(
                    (one for one in field.metadata if isinstance(one, Suggestion)), None
                ),
            )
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
