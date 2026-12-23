"""Adds up what a print costs, then what it would sell for (docs/adr/0025).

Everything is worked out here, nothing is asked elsewhere.
"""

from typing import Annotated, Final

from pydantic import BaseModel, Field, StringConstraints

from slicebook.integrations.contract import Cost, CostProvider, Group, Sale, Suggestion, Work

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


class Costs(CostProvider):
    """Filament, electricity, wear, preparation and failures. Then a margin and a tax, apart."""

    settings_type = Settings

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def cost(self, work: Work) -> Cost | None:
        """The filament at the price of its spool when it is known, or else at the usual one."""
        known = self._settings
        if not work.seconds and not work.filament:
            return None
        hours = (work.seconds or 0) / _HOUR
        grams = sum(used.grams for used in work.filament)
        minutes = known.preparation * work.plates
        parts = {
            "filament": sum(
                used.grams
                / 1000
                * (known.filament_price if used.price_per_kg is None else used.price_per_kg)
                for used in work.filament
            ),
            "electricity": hours * known.power / 1000 * known.electricity_price,
            "machine": hours * known.machine_price,
            "preparation": minutes / 60 * known.hourly_price,
        }
        basis = {
            "seconds": work.seconds or 0,
            "grams": round(grams, 2),
            # Several spools have one price together.
            "filament_price": round(parts["filament"] / grams * 1000, 2) if grams else 0,
            "power": known.power,
            "electricity_price": known.electricity_price,
            "machine_price": known.machine_price,
            "minutes": minutes,
            "hourly_price": known.hourly_price,
            "margin": known.margin,
            "tax": known.tax,
        }
        if not work.printed:
            # When one print in ten fails, the nine others pay for it.
            parts["failures"] = sum(parts.values()) * known.failures / (100 - known.failures)
            basis["failures"] = known.failures
        # Rounded first: the parts that people read must add up to the total they read.
        rounded = {name: round(value, 2) for name, value in parts.items()}
        total = round(sum(rounded.values()), 2)
        return Cost(
            total=total,
            currency=known.currency,
            parts={name: value for name, value in rounded.items() if value},
            basis={name: value for name, value in basis.items() if value},
            sale=self._sale(total),
        )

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
