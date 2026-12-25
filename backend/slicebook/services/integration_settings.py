"""The settings of integrations: their form, their secrets, and starting one with them."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, get_origin

from pydantic import BaseModel, SecretStr, ValidationError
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
    material_name,
)
from slicebook.integrations.outgoing import IS_ADDRESS

type Values = dict[str, Any]


class Kind(StrEnum):
    """What to type in a field."""

    TEXT = "text"
    URL = "url"
    SECRET = "secret"  # noqa: S105 - the kind of a field
    NUMBER = "number"
    # A price of a kilogram for each material (``MaterialPrices``).
    MATERIALS = "materials"


@dataclass(frozen=True)
class FormField:
    """A setting of an integration, for a form made by the interface."""

    name: str
    kind: Kind
    required: bool
    # Never the one of a secret, only whether there is one.
    value: str | float | dict[str, float] | None
    known: bool
    # Those of a group come one after the other.
    group: str | None = None
    suggestion: Suggestion | None = None
    # Whether an empty field is an answer of its own, and not a zero.
    nullable: bool = False


def start(name: str, settings: Values) -> Integration:
    """An integration, ready to answer."""
    kind = catalogue.load(name)
    try:
        opened = _open(kind.settings_type, settings)
        return kind(kind.settings_type.model_validate(opened))  # type: ignore[call-arg]
    except ValidationError as exc:
        raise IntegrationError(Problem.SETTINGS) from exc


def validated(name: str, old: Values, new: Values) -> Values:
    """The settings to keep. Refuses those that the integration would not accept."""
    return accepted(catalogue.load(name).settings_type, old, new)


def accepted(model: type[BaseModel], old: Values, new: Values) -> Values:
    """The same, for anything that is typed in a form."""
    settings = _merged(model, old, new)
    try:
        model.model_validate(_open(model, settings))
    except ValidationError as exc:
        raise AppError(ErrorCode.WRONG_SETTINGS, "Check the settings", 422) from exc
    return settings


def retyped(name: str, old: Values, new: Values) -> bool:
    """Whether a secret was typed, be it the same as before."""
    typed = catalogue.load(name).settings_type.model_fields.items()
    return any(_kind(field) == Kind.SECRET and new.get(key) != old.get(key) for key, field in typed)


def _kind(field: FieldInfo) -> Kind:
    if field.annotation in {SecretStr, SecretStr | None}:
        return Kind.SECRET
    if field.annotation in {int, float, float | None}:
        return Kind.NUMBER
    if get_origin(field.annotation) is dict:
        return Kind.MATERIALS
    return Kind.URL if IS_ADDRESS in field.metadata else Kind.TEXT


def form(name: str, settings: Values) -> list[FormField]:
    """What to type, and what is saved."""
    return fields(catalogue.load(name).settings_type, settings)


def fields(model: type[BaseModel], settings: Values) -> list[FormField]:
    """The same, for anything that is typed in a form."""
    found = []
    for key, field in model.model_fields.items():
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
                nullable=field.annotation == float | None,
            )
        )
    return found


def _merged(model: type[BaseModel], old: Values, new: Values) -> Values:
    """What to keep: a secret that is not given stays, unless it would go to another address."""
    kinds = {key: _kind(field) for key, field in model.model_fields.items()}
    if unknown := new.keys() - kinds.keys():
        raise AppError(ErrorCode.WRONG_SETTINGS, f"Unknown settings: {sorted(unknown)}", 422)
    moved = any(
        kind == Kind.URL and key in new and new[key] != old.get(key) for key, kind in kinds.items()
    )
    merged: Values = {}
    for key, kind in kinds.items():
        if kind == Kind.MATERIALS:
            merged[key] = _by_material(old.get(key) or {}, new.get(key) or {})
        elif kind != Kind.SECRET:
            if key in new or key in old:
                merged[key] = new.get(key, old.get(key))
        elif new.get(key):
            merged[key] = crypto.encrypt(str(new[key]))
        elif new.get(key) is None and key in old and not moved:
            merged[key] = old[key]
    return merged


def _by_material(old: Values, new: Any) -> Values:
    """The prices of materials. One that is not given stays, one that is emptied goes."""
    if not isinstance(new, dict):
        raise AppError(ErrorCode.WRONG_SETTINGS, "Not a price for each material", 422)
    changed = {material_name(name): price for name, price in new.items()}
    return {name: price for name, price in {**old, **changed}.items() if price is not None}


def _open(model: type[BaseModel], settings: Values) -> Values:
    """The settings as the integration reads them."""
    opened = dict(settings)
    for key, field in model.model_fields.items():
        if _kind(field) == Kind.SECRET and opened.get(key):
            opened[key] = _decrypt(opened[key])
    return opened


def _decrypt(value: str) -> str | None:
    try:
        return crypto.decrypt(value)
    except crypto.InvalidToken:
        # The key of the instance was lost: the secret has to be typed again.
        return None
