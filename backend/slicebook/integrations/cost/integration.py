"""Adds up what a print costs, then what it would sell for (docs/adr/0025).

Everything is worked out here, nothing is asked elsewhere.
"""

from typing import Annotated, Final

from pydantic import BaseModel, Field, StringConstraints

from slicebook.integrations.contract import (
    Cost,
    CostProvider,
    FilamentCost,
    Group,
    MaterialPrices,
    PriceOf,
    Sale,
    Suggestion,
    Used,
    Work,
)

_HOUR = 3600
_COSTS: Final = Group("costs")
_SALE: Final = Group("sale")


class Settings(BaseModel):
    """The prices of the owner. What stays at zero does not count."""

    currency: Annotated[
        str,
        _COSTS,
        StringConstraints(strip_whitespace=True, to_upper=True, pattern="^[A-Za-z]{3}$"),
    ] = "EUR"
    filament_price: Annotated[float, _COSTS] = Field(default=20, ge=0, le=10_000)
    power: Annotated[float, _COSTS] = Field(default=0, ge=0, le=20_000)
    electricity_price: Annotated[float, _COSTS] = Field(default=0, ge=0, le=1_000)
    # In minutes, for each plate.
    preparation: Annotated[float, _COSTS] = Field(default=0, ge=0, le=1_440)
    hourly_price: Annotated[float, _COSTS] = Field(default=0, ge=0, le=100_000)
    machine_price: Annotated[float, _COSTS] = Field(default=0, ge=0, le=1_000)
    # In percent of the prints.
    failures: Annotated[float, _COSTS, Suggestion.FAILED_PRINTS] = Field(default=0, ge=0, le=90)
    # In percent of the price before tax, and not of the cost.
    margin: Annotated[float, _SALE] = Field(default=0, ge=0, le=99)
    tax: Annotated[float, _SALE] = Field(default=0, ge=0, le=100)
    # For those that no spool has a price for (docs/adr/0027).
    materials: MaterialPrices = Field(default={}, max_length=200)


class PrinterPrices(BaseModel):
    """What one printer costs. What is left empty is as in the settings (docs/adr/0026)."""

    price: float | None = Field(default=None, ge=0, le=1_000_000)
    # For its whole life, like the price.
    upkeep: float | None = Field(default=None, ge=0, le=1_000_000)
    hours: float | None = Field(default=None, ge=0, le=1_000_000)
    power: float | None = Field(default=None, ge=0, le=20_000)

    @property
    def spent(self) -> float | None:
        """What its hours have to pay for, when enough is known to share it out."""
        if not self.hours or (self.price is None and self.upkeep is None):
            return None
        return (self.price or 0) + (self.upkeep or 0)


class Costs(CostProvider):
    """Filament, electricity, wear, preparation and failures. Then a margin and a tax, apart."""

    settings_type = Settings
    printer_type = PrinterPrices

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def cost(self, work: Work) -> Cost | None:
        """What is known of the printer and of each filament counts before what is usual."""
        known = self._settings
        if not work.seconds and not work.filament and not work.hardware:
            return None
        hours = (work.seconds or 0) / _HOUR
        grams = sum(used.grams for used in work.filament)
        minutes = known.preparation * work.plates
        its = work.printer if isinstance(work.printer, PrinterPrices) else PrinterPrices()
        power = known.power if its.power is None else its.power
        wear, spent = known.machine_price, its.spent
        if spent is not None and its.hours:
            wear = spent / its.hours
        filaments = [self._filament(used) for used in work.filament]
        spent_on = sum(
            used.grams * one.price_per_kg / 1000
            for used, one in zip(work.filament, filaments, strict=True)
        )
        parts = {
            "filament": spent_on,
            "electricity": hours * power / 1000 * known.electricity_price,
            "machine": hours * wear,
            "preparation": minutes / 60 * known.hourly_price,
        }
        basis = {
            "seconds": work.seconds or 0,
            "grams": round(grams, 2),
            # Several filaments have one price together.
            "filament_price": round(spent_on / grams * 1000, 2) if grams else 0,
            "power": power,
            "electricity_price": known.electricity_price,
            "machine_price": round(wear, 4),
            # Only when the printer has its own.
            "machine_cost": spent or 0,
            "machine_hours": (its.hours or 0) if spent else 0,
            "minutes": minutes,
            "hourly_price": known.hourly_price,
            "margin": known.margin,
            "tax": known.tax,
        }
        if not work.printed:
            # When one print in ten fails, the nine others pay for it.
            parts["failures"] = sum(parts.values()) * known.failures / (100 - known.failures)
            basis["failures"] = known.failures
        # Bought once, whatever happens to the prints.
        parts["hardware"] = work.hardware
        # Rounded first: the parts that people read must add up to the total they read.
        rounded = {name: round(value, 2) for name, value in parts.items()}
        rounded["filament"] = round(sum(one.price for one in filaments), 2)
        total = round(sum(rounded.values()), 2)
        return Cost(
            total=total,
            currency=known.currency,
            parts={name: value for name, value in rounded.items() if value},
            basis={name: value for name, value in basis.items() if value},
            sale=self._sale(total),
            filaments=filaments,
        )

    def _filament(self, used: Used) -> FilamentCost:
        """At the price of its spool when it is known, then of its material, then the usual one."""
        known = self._settings
        own = known.materials.get(used.material or "")
        price, price_of = known.filament_price, PriceOf.USUAL
        if used.price_per_kg is not None:
            price, price_of = used.price_per_kg, PriceOf.GIVEN
        elif own is not None:
            price, price_of = own, PriceOf.MATERIAL
        return FilamentCost(round(used.grams * price / 1000, 2), price, price_of)

    def _sale(self, cost: float) -> Sale | None:
        """The margin is a part of the price: at 50 %, what costs 10 sells for 20."""
        known = self._settings
        if not known.margin and not known.tax:
            return None
        before_tax = round(cost / (1 - known.margin / 100), 2)
        tax = round(before_tax * known.tax / 100, 2)
        return Sale(
            price=round(before_tax + tax, 2),
            before_tax=before_tax,
            margin=round(before_tax - cost, 2),
            tax=tax,
        )


INTEGRATION = Costs
