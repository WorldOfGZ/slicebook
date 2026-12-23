"""What prints cost: the questions to the integration that knows it (docs/adr/0025).

A printer may have its own prices (docs/adr/0026). They are kept with it, as that integration reads
them. A sliced file names its printer in the words of the slicer, and a print in those of people:
a printer answers to both names.
"""

from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from typing import Any, Final

from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.integrations import catalogue
from slicebook.integrations.contract import (
    Capability,
    CostProvider,
    IntegrationError,
    Used,
    Work,
)
from slicebook.models import FileVersion, Print, Printer
from slicebook.services import integration_settings, integrations
from slicebook.services.integration_settings import FormField, Values

type Cost = dict[str, Any]
type Estimate = Callable[[FileVersion], Cost | None]

# Neither filament nor preparation: only what the printer costs while it works.
_AN_HOUR: Final = Work(3600, [], plates=0, printed=True)


def shown(db: Session) -> bool:
    """Whether costs are shown. Those of prints are kept while the integration is off."""
    return Capability.COST_PROVIDER in integrations.features(db)


# Printers


def _key(name: str) -> str:
    return " ".join(name.split()).casefold()


class Printers:
    """The printers, by the names that they go by."""

    def __init__(self, db: Session) -> None:
        self._given: dict[str, Printer] = {}
        self._sliced: dict[str, Printer] = {}
        for printer in db.scalars(select(Printer).order_by(Printer.name, Printer.id)):
            self._given.setdefault(_key(printer.name), printer)
            if printer.slicer_name:
                self._sliced.setdefault(_key(printer.slicer_name), printer)

    def of_file(self, details: dict[str, Any] | None) -> Printer | None:
        """The one that a sliced file is made for."""
        key = _key((details or {}).get("printer") or "")
        return self._sliced.get(key) or self._given.get(key)

    def of_print(self, name: str) -> Printer | None:
        """The one that someone wrote down."""
        key = _key(name)
        return self._given.get(key) or self._sliced.get(key)


def _typed(provider: CostProvider, values: Values) -> BaseModel | None:
    """What was typed for a printer. None when nothing was, or when nobody can read it now."""
    if provider.printer_type is None:
        return None
    try:
        typed = provider.printer_type.model_validate(values)
    except ValidationError:
        # Typed for another integration.
        return None
    return typed if any(value is not None for _name, value in typed) else None


def _priced(provider: CostProvider, work: Work, printer: Printer | None) -> Cost | None:
    typed = _typed(provider, printer.costs) if printer else None
    found = provider.cost(replace(work, printer=typed))
    if found is None:
        return None
    return {**asdict(found), "printer": printer.name if printer and typed else None}


# Prints and files


def of_print(db: Session, entry: Print) -> Cost | None:
    """What a print costs with the prices of today, kept with it: prices change, not the past."""
    provider = integrations.switched_on(db, CostProvider)
    if provider is None:
        return entry.cost
    filament = [Used(used["grams"], used["price_per_kg"]) for used in entry.spools if used["grams"]]
    rest = (entry.grams or 0) - sum(one.grams for one in filament)
    if rest > 0:
        filament.append(Used(rest))
    work = Work(entry.seconds, filament, printed=True)
    printer = Printers(db).of_print(entry.printer)
    try:
        return integrations.ask(provider, lambda one: _priced(one, work, printer))
    except IntegrationError:
        return entry.cost


def estimator(db: Session) -> Estimate:
    """What a sliced file would cost to print, all its plates together."""
    provider = integrations.switched_on(db, CostProvider)
    printers = Printers(db)

    def estimate(version: FileVersion) -> Cost | None:
        work = _work(version.details)
        if provider is None or work is None:
            return None
        printer = printers.of_file(version.details)
        try:
            return integrations.ask(provider, lambda one: _priced(one, work, printer))
        except IntegrationError:
            return None

    return estimate


def trial(db: Session, name: str, values: Values) -> Estimate:
    """The same, with settings that someone is typing."""
    provider = integrations.tried(db, name, CostProvider, values)
    printers = Printers(db)

    def estimate(version: FileVersion) -> Cost | None:
        work = _work(version.details)
        return _priced(provider, work, printers.of_file(version.details)) if work else None

    return estimate


def _work(details: dict[str, Any] | None) -> Work | None:
    """What a sliced file asks of the printer. None when it does not say it."""
    plates = [
        plate for plate in (details or {}).get("plates", []) if plate["seconds"] or plate["grams"]
    ]
    if not plates:
        return None
    seconds = sum(plate["seconds"] or 0 for plate in plates)
    grams = sum(plate["grams"] or 0 for plate in plates)
    return Work(seconds, [Used(grams)] if grams else [], plates=len(plates))


# What is typed for each printer


@dataclass(frozen=True)
class Prices:
    """What a printer costs, for a form."""

    fields: list[FormField]
    # What it costs while it works. None when nobody can say.
    hour: Cost | None
    # Whether something was typed. If not, it costs what the settings say.
    own: bool


@dataclass(frozen=True)
class Asked:
    """What the integration that knows costs wants to know of each printer."""

    integration: str
    provider: CostProvider
    model: type[BaseModel]

    def prices(self, values: Values) -> Prices:
        """What is known of a printer."""
        typed = _typed(self.provider, values)
        work = replace(_AN_HOUR, printer=typed)
        try:
            hour = integrations.ask((self.integration, self.provider), lambda one: one.cost(work))
        except IntegrationError:
            hour = None
        fields = integration_settings.fields(self.model, values if typed else {})
        return Prices(fields, asdict(hour) if hour else None, own=typed is not None)

    def texts(self) -> dict[str, dict[str, str]]:
        """Those of the fields, by language."""
        return catalogue.texts(self.integration)


def asked(db: Session) -> Asked | None:
    """What to type for each printer. None while nothing works costs out by printer."""
    found = integrations.switched_on(db, CostProvider)
    if found is None or found[1].printer_type is None:
        return None
    return Asked(*found, found[1].printer_type)


def checked(db: Session, old: Values, new: Values) -> Values:
    """The prices of a printer to keep. What is not given stays."""
    if not new:
        return old
    known = asked(db)
    if known is None:
        raise AppError(ErrorCode.WRONG_SETTINGS, "No integration knows what printers cost", 422)
    return integration_settings.accepted(known.model, old, new)


def named(db: Session) -> list[tuple[str, Printer | None, int]]:
    """The printers that sliced files are made for: their name, ours, and how many files."""
    printers = Printers(db)
    names: dict[str, str] = {}
    files: dict[str, set[Any]] = {}
    given = FileVersion.details["printer"].as_string()
    query = select(FileVersion.file_id, FileVersion.details).where(given.is_not(None))
    for file_id, details in db.execute(query.order_by(FileVersion.id)):
        if details is None or _work(details) is None:
            continue
        key = _key(details["printer"])
        names.setdefault(key, details["printer"])
        files.setdefault(key, set()).add(file_id)
    found = [
        (name, printers.of_file({"printer": name}), len(files[key])) for key, name in names.items()
    ]
    return sorted(found, key=lambda one: (-one[2], one[0]))
