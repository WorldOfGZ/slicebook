"""Reads the spools of a Spoolman server. It never writes there (docs/adr/0028).

Checked against the REST API of Spoolman 0.27.
"""

from datetime import UTC, datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints, ValidationError

from slicebook.integrations.bounds import Amount, Count, Line, Word
from slicebook.integrations.contract import FilamentSource, IntegrationError, Problem, Spool
from slicebook.integrations.outgoing import Address, Outgoing
from slicebook.integrations.spoolman import looks

# Far more than anyone has at hand: every page that shows a price goes through all of them.
_MOST = 5000
# For a kilogram, in any currency.
_DEAREST = 1e9
# Where a browser finds it, when it is not where the server does. Not an ``Address``: nothing is
# sent there, so changing it does not make the password to be typed again.
_PageAddress = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, max_length=300, pattern=r"^(https?://[^\s/?#@]+(/[^\s?#]*)?)?$"
    ),
]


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
    name: Word


class _Filament(_Known):
    name: Word | None = None
    vendor: _Vendor | None = None
    material: Word | None = None
    price: Amount | None = None
    weight: Amount | None = None
    color_hex: Word | None = None
    multi_color_hexes: Line | None = None
    multi_color_direction: Word | None = None
    # Its number in the catalogue, when it was added from there.
    external_id: Word | None = None


class _Spool(_Known):
    id: Count
    filament: _Filament
    price: Amount | None = None
    initial_weight: Amount | None = None
    remaining_weight: Amount | None = None
    location: Word | None = None
    # In UTC, and sent without saying so.
    last_used: datetime | None = None
    registered: datetime | None = None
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
        self._address = settings.address.rstrip("/")
        self._server = Outgoing(f"{self._address}/api/v1", login)
        self._pages = (settings.page_address or settings.address).rstrip("/")

    def check(self) -> None:
        """Make sure that it is Spoolman that answers."""
        self._read(_Info, self._server.get("/info"))

    def spools(self) -> list[Spool]:
        """Those that are not archived, the last used first."""
        answer = self._server.get("/spool", {"allow_archived": "false", "sort": "last_used:desc"})
        if not isinstance(answer, list) or len(answer) > _MOST:
            raise IntegrationError(Problem.UNEXPECTED)
        found = [self._read(_Spool, one) for one in answer]
        there = [one for one in found if not one.archived]
        finishes = self._finishes() if any(one.filament.external_id for one in there) else {}
        return [_describe(one, self._pages, finishes) for one in there]

    def _finishes(self) -> looks.Finishes:
        """From the catalogue that Spoolman keeps: nobody else is asked."""
        return looks.catalogued(self._address, lambda: self._server.get("/external/filament"))

    @staticmethod
    def _read[T: BaseModel](kind: type[T], data: Any) -> T:
        try:
            return kind.model_validate(data)
        except ValidationError as exc:
            raise IntegrationError(Problem.UNEXPECTED) from exc


def _describe(spool: _Spool, pages: str, finishes: looks.Finishes) -> Spool:
    filament = spool.filament
    vendor = filament.vendor.name if filament.vendor else None
    words = [word for word in (vendor, filament.name) if word]
    color, look = looks.look(
        # People write the finish in one or the other.
        f"{filament.name or ''} {filament.material or ''}",
        filament.multi_color_hexes or filament.color_hex or "",
        side_by_side=filament.multi_color_direction == "coaxial",
        finishes=finishes.get(filament.external_id or "", frozenset()),
    )
    added = _utc(spool.registered)
    return Spool(
        # When the last spool is deleted, the next one gets its number.
        id=f"{spool.id}-{int(added.timestamp())}" if added else str(spool.id),
        name=" ".join(words) or filament.material or f"#{spool.id}",
        material=filament.material,
        color=color,
        left=spool.remaining_weight,
        price_per_kg=_price(spool),
        location=spool.location or None,
        brand=vendor,
        # The filament first: a spool may be added when it is already half empty.
        full=filament.weight or spool.initial_weight,
        used_at=_utc(spool.last_used),
        added_at=added,
        page=f"{pages}/spool/show/{spool.id}",
        zero_price=spool.price == 0 and _price(spool) is not None,
        look=look,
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
        if price and weight and 0 < (found := price / weight * 1000) <= _DEAREST:
            return found
    return None


def _utc(moment: datetime | None) -> datetime | None:
    return moment.replace(tzinfo=UTC) if moment and moment.tzinfo is None else moment


INTEGRATION = Spoolman
