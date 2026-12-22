"""Adds up what a print costs. Everything is worked out here, nothing is asked elsewhere."""

from collections.abc import Sequence
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from slicebook.integrations.contract import Cost, CostProvider, Used

_HOUR = 3600


class Settings(BaseModel):
    """The prices of the owner. What stays at zero does not count."""

    currency: Annotated[
        str, StringConstraints(strip_whitespace=True, to_upper=True, pattern="^[A-Za-z]{3}$")
    ] = "EUR"
    filament_price: float = Field(default=20, ge=0, le=10_000)
    power: float = Field(default=0, ge=0, le=20_000)
    electricity_price: float = Field(default=0, ge=0, le=1_000)
    machine_price: float = Field(default=0, ge=0, le=1_000)
    margin: float = Field(default=0, ge=0, le=1_000)


class Costs(CostProvider):
    """Filament, electricity, wear of the printer, and a margin on all of it."""

    settings_type = Settings

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def cost(self, seconds: int | None, filament: Sequence[Used]) -> Cost | None:
        """The filament at the price of its spool when it is known, or else at the usual one."""
        known = self._settings
        if not seconds and not filament:
            return None
        hours = (seconds or 0) / _HOUR
        parts = {
            "filament": sum(
                used.grams
                / 1000
                * (known.filament_price if used.price_per_kg is None else used.price_per_kg)
                for used in filament
            ),
            "electricity": hours * known.power / 1000 * known.electricity_price,
            "machine": hours * known.machine_price,
        }
        parts["margin"] = sum(parts.values()) * known.margin / 100
        # Rounded first: the parts that people read must add up to the total they read.
        rounded = {name: round(value, 2) for name, value in parts.items()}
        return Cost(
            total=round(sum(rounded.values()), 2),
            currency=known.currency,
            parts={name: value for name, value in rounded.items() if value},
        )


INTEGRATION = Costs
