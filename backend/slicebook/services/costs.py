"""What prints cost: the questions to the integration that knows it (docs/adr/0025).

A printer may have its own prices (docs/adr/0026). They are kept with it, as that integration reads
them. A sliced file names its printer in the words of the slicer, and a print in those of people:
a printer answers to both names.

Each filament has its own price (docs/adr/0027). The spools come first, whatever is typed.

A complete object is several prints, and what is bought for it (docs/adr/0035): what its parts cost
is added up here, each one at the price of its own printer.
"""

from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from functools import cache
from typing import Any, Final, NamedTuple

from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.integrations import catalogue
from slicebook.integrations.contract import (
    Capability,
    CostProvider,
    IntegrationError,
    PriceOf,
    Used,
    Work,
    material_name,
)
from slicebook.models import FileVersion, Print, Printer, Project, ProjectFile
from slicebook.services import integration_settings, integrations, materials
from slicebook.services.integration_settings import FormField, Values
from slicebook.services.materials import Filament, Shelf

type Cost = dict[str, Any]
type Estimate = Callable[[FileVersion], Cost | None]

# Neither filament nor preparation: only what the printer costs while it works.
_AN_HOUR: Final = Work(3600, [], plates=0, printed=True)
_NOTHING: Final = Work(None, [], plates=0, printed=True)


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


class _Known(NamedTuple):
    """A filament to price: what the integration is asked, then what people read."""

    used: Used
    # Of its spool.
    name: str | None
    material: str | None
    color: str | None
    # Of whom the price is, when the spools gave it.
    price_of: str = ""
    zero_price: bool = False
    # Of its spool, as it is kept.
    look: dict[str, Any] | None = None


def _look(spools: Shelf, one: Filament) -> _Known:
    """A filament that nobody chose a spool for."""
    price, material = spools.price(one), material_name(one.material or "")
    if price is None:
        return _Known(Used(one.grams, None, material), None, one.material, one.color)
    used, spool = Used(one.grams, price.per_kg, material), price.spool
    if spool is None:
        return _Known(used, None, one.material, one.color, "spools")
    look = asdict(spool.look) if spool.look else None
    return _Known(used, spool.name, one.material, one.color, "spool", spool.zero_price, look)


def _chosen(spools: Shelf, spool: dict[str, Any]) -> _Known:
    """A filament of a spool that someone chose, with the price that it had."""
    grams, material = spool["grams"], spool["material"]
    if spool["price_per_kg"] is None:
        # Without its colour: another spool would pass for this one.
        found = _look(spools, Filament(grams, material))
        return found._replace(name=spool["name"], color=spool["color"], look=spool.get("look"))
    used = Used(grams, spool["price_per_kg"], material_name(material or ""))
    return _Known(used, spool["name"], material, spool["color"], "spool", look=spool.get("look"))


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


def _priced(
    provider: CostProvider, work: Work, filaments: Sequence[_Known], printer: Printer | None
) -> Cost | None:
    typed = _typed(provider, printer.costs) if printer else None
    found = provider.cost(replace(work, filament=[one.used for one in filaments], printer=typed))
    if found is None:
        return None
    # An integration may work the filament out as a whole.
    each = found.filaments if len(found.filaments) == len(filaments) else ()
    return {
        **asdict(found),
        "filaments": [
            {
                "name": known.name,
                "material": known.material,
                "color": known.color,
                "look": known.look,
                "grams": round(known.used.grams, 2),
                "price_per_kg": round(cost.price_per_kg, 2),
                "price": cost.price,
                "price_of": known.price_of if cost.price_of == PriceOf.GIVEN else cost.price_of,
                "zero_price": known.zero_price,
            }
            for known, cost in zip(filaments, each, strict=False)
        ],
        "printer": printer.name if printer and typed else None,
    }


# Prints and files


def shelf(db: Session) -> Shelf:
    """The spools, when costs need their prices. To be asked before a project is being changed."""
    return materials.shelf(db) if shown(db) else Shelf()


def of_print(
    db: Session, entry: Print, details: dict[str, Any] | None, spools: Shelf
) -> Cost | None:
    """What a print costs with the prices of today, kept with it: prices change, not the past.

    What no spool gave is priced like in the file that was printed, whose ``details`` these are.
    """
    provider = integrations.switched_on(db, CostProvider)
    if provider is None:
        return entry.cost
    filaments = [_chosen(spools, used) for used in entry.spools]
    rest = round((entry.grams or 0) - sum(used["grams"] for used in entry.spools), 2)
    if rest > 0:
        filaments += [_look(spools, one) for one in materials.not_given(entry, rest, details)]
    work = Work(entry.seconds, [], printed=True)
    printer = Printers(db).of_print(entry.printer)
    try:
        return integrations.ask(provider, lambda one: _priced(one, work, filaments, printer))
    except IntegrationError:
        return entry.cost


def estimator(db: Session) -> Estimate:
    """What a sliced file would cost to print, all its plates together."""
    provider = integrations.switched_on(db, CostProvider)
    if provider is None:
        return lambda _version: None

    def price(work: Work, filaments: Sequence[_Known], printer: Printer | None) -> Cost | None:
        try:
            return integrations.ask(provider, lambda one: _priced(one, work, filaments, printer))
        except IntegrationError:
            return None

    return _of_files(db, price)


def trial(db: Session, name: str, values: Values) -> Estimate:
    """The same, with settings that someone is typing."""
    provider = integrations.tried(db, name, CostProvider, values)
    return _of_files(db, lambda *asked: _priced(provider, *asked))


def _of_files(
    db: Session, price: Callable[[Work, Sequence[_Known], Printer | None], Cost | None]
) -> Estimate:
    printers = Printers(db)
    # Not asked before a file needs it: most projects have nothing sliced.
    spools = cache(lambda: materials.shelf(db))

    # Once each: the same version counts alone, then in the complete object.
    @cache
    def estimate(version: FileVersion) -> Cost | None:
        plates = materials.sliced(version.details)
        if not plates:
            return None
        filaments = [_look(spools(), one) for one in materials.of_plates(plates)]
        seconds = sum(plate["seconds"] or 0 for plate in plates)
        work = Work(seconds, [], plates=len(plates))
        return price(work, filaments, printers.of_file(version.details))

    return estimate


# A complete object


@dataclass(frozen=True)
class Counted:
    """A sliced file, as many times as an object takes it, or its part of a print."""

    file: ProjectFile
    version: FileVersion
    seconds: int
    grams: float
    # None when nobody can say.
    total: float | None


@dataclass(frozen=True)
class Complete:
    """What it takes to make an object with all its parts."""

    files: list[Counted]
    # What is bought ready made. None when nothing has a price.
    hardware: float | None
    # The rest is None while no integration works costs out.
    total: float | None
    # What it would sell for, tax included. None as well when nothing is set for it.
    price: float | None
    currency: str | None


def complete(db: Session, project: Project, estimate: Estimate) -> Complete:
    """All the sliced files that an object is made of, each with its good version, and the rest."""
    files: list[Counted] = []
    costs: list[tuple[Cost, float]] = []
    for file in project.files:
        plates = materials.sliced(file.shown.details)
        if not plates or not file.quantity:
            continue
        times = file.quantity / file.yields
        cost = estimate(file.shown)
        if cost:
            costs.append((cost, times))
        files.append(
            Counted(
                file,
                file.shown,
                seconds=round(times * sum(plate["seconds"] or 0 for plate in plates)),
                grams=round(times * sum(map(materials.weight, plates)), 2),
                total=round(cost["total"] * times, 2) if cost else None,
            )
        )
    prices = [one.price * one.quantity for one in project.hardware if one.price is not None]
    bought = round(sum(prices), 2) if prices else None
    extra = _bought(db, bought or 0)
    if extra is None:
        return Complete(files, bought, None, None, None)
    if bought:
        costs.append((extra, 1))
    sales = [(cost["sale"]["price"], times) for cost, times in costs if cost["sale"]]
    return Complete(
        files,
        bought,
        total=round(sum(cost["total"] * times for cost, times in costs), 2) if costs else None,
        price=round(sum(price * times for price, times in sales), 2) if sales else None,
        currency=extra["currency"],
    )


def currency(db: Session) -> str | None:
    """The one of the prices. None while no integration works costs out."""
    found = _bought(db, 0)
    return found["currency"] if found else None


def _bought(db: Session, price: float) -> Cost | None:
    """What the integration makes of the hardware, or None while there is none."""
    provider = integrations.switched_on(db, CostProvider)
    if provider is None:
        return None
    # Asked even for nothing: it knows the currency.
    work = replace(_NOTHING, hardware=price or 1)
    try:
        return integrations.ask(provider, lambda one: _priced(one, work, [], None))
    except IntegrationError:
        return None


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
        if details is None or not materials.sliced(details):
            continue
        key = _key(details["printer"])
        names.setdefault(key, details["printer"])
        files.setdefault(key, set()).add(file_id)
    found = [
        (name, printers.of_file({"printer": name}), len(files[key])) for key, name in names.items()
    ]
    return sorted(found, key=lambda one: (-one[2], one[0]))
