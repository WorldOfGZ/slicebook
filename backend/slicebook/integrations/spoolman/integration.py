"""Reads the spools of a Spoolman server, and tells it what was used.

Checked against the REST API of Spoolman 0.27.
"""

import re
from datetime import UTC, datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints, ValidationError

from slicebook.integrations.contract import FilamentSource, IntegrationError, Problem, Spool
from slicebook.integrations.outgoing import Address, Outgoing

# Where a browser finds it, when it is not where the server does. Not an ``Address``: nothing is
# sent there, so changing it does not make the password to be typed again.
_PageAddress = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, max_length=300, pattern=r"^(https?://[^\s/?#@]+(/[^\s?#]*)?)?$"
    ),
]
_COLOR = re.compile(r"^#?([0-9a-fA-F]{6})")


class Settings(BaseModel):
    """Where Spoolman is. It has no accounts: a password is for the proxy that may guard it."""

    address: Address
    username: Annotated[str, StringConstraints(max_length=100)] = ""
    password: SecretStr | None = None
    page_address: _PageAddress = ""


class _Known(BaseModel):
    # Newer versions say more.
    model_config = ConfigDict(extra="ignore")


class _Vendor(_Known):
    name: str


class _Filament(_Known):
    name: str | None = None
    vendor: _Vendor | None = None
    material: str | None = None
    price: float | None = None
    weight: float | None = None
    color_hex: str | None = None
    multi_color_hexes: str | None = None


class _Spool(_Known):
    id: int
    filament: _Filament
    price: float | None = None
    initial_weight: float | None = None
    remaining_weight: float | None = None
    location: str | None = None
    # In UTC, and sent without saying so.
    last_used: datetime | None = None
    archived: bool = False


class _Info(_Known):
    version: str
    db_type: str = Field(description="Tells it from anything else that has a version")


class Spoolman(FilamentSource):
    """A Spoolman server."""

    settings_type = Settings

    def __init__(self, settings: Settings) -> None:
        password = settings.password.get_secret_value() if settings.password else ""
        login = (settings.username, password) if settings.username or password else None
        self._server = Outgoing(f"{settings.address.rstrip('/')}/api/v1", login)
        self._pages = (settings.page_address or settings.address).rstrip("/")

    def check(self) -> None:
        """Make sure that it is Spoolman that answers."""
        self._read(_Info, self._server.get("/info"))

    def spools(self) -> list[Spool]:
        """Those that are not archived, the last used first."""
        answer = self._server.get("/spool", {"allow_archived": "false", "sort": "last_used:desc"})
        if not isinstance(answer, list):
            raise IntegrationError(Problem.UNEXPECTED)
        found = [self._read(_Spool, one) for one in answer]
        return [_describe(one, self._pages) for one in found if not one.archived]

    def use(self, spool_id: str, grams: float) -> None:
        """Spoolman stops at zero by itself."""
        if not spool_id.isdigit():
            raise IntegrationError(Problem.UNEXPECTED)
        self._server.put(f"/spool/{spool_id}/use", {"use_weight": round(grams, 2)})

    @staticmethod
    def _read[T: BaseModel](kind: type[T], data: Any) -> T:
        try:
            return kind.model_validate(data)
        except ValidationError as exc:
            raise IntegrationError(Problem.UNEXPECTED) from exc


def _describe(spool: _Spool, pages: str) -> Spool:
    filament = spool.filament
    vendor = filament.vendor.name if filament.vendor else None
    words = [word for word in (vendor, filament.name) if word]
    # Several colours on one spool: the first one.
    color = _COLOR.match(filament.color_hex or filament.multi_color_hexes or "")
    return Spool(
        id=str(spool.id),
        name=" ".join(words) or filament.material or f"#{spool.id}",
        material=filament.material,
        color=f"#{color[1].lower()}" if color else None,
        left=spool.remaining_weight,
        price_per_kg=_price(spool),
        location=spool.location or None,
        brand=vendor,
        # The filament first: a spool may be added when it is already half empty.
        full=filament.weight or spool.initial_weight,
        used_at=_utc(spool.last_used),
        page=f"{pages}/spool/show/{spool.id}",
        zero_price=spool.price == 0 and _price(spool) is not None,
    )


def _price(spool: _Spool) -> float | None:
    """The price of a kilogram. Zero is not one: Spoolman says it of what nobody typed as well.

    Each price goes with its own weight. A spool of 500 g may be of a filament that is described by
    the kilogram, and has the price of 500 g if it has one.
    """
    filament = spool.filament
    for price, weight in (
        (spool.price, spool.initial_weight or filament.weight),
        (filament.price, filament.weight or spool.initial_weight),
    ):
        if price and weight:
            return price / weight * 1000
    return None


def _utc(moment: datetime | None) -> datetime | None:
    return moment.replace(tzinfo=UTC) if moment and moment.tzinfo is None else moment


INTEGRATION = Spoolman
