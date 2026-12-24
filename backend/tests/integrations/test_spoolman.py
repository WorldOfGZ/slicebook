"""Talking to Spoolman, whatever it answers."""

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from integrations.spoolman import ORANGE, FakeSpoolman, fake_spoolman
from pydantic import ValidationError

from slicebook.integrations.contract import IntegrationError, Problem, number_of
from slicebook.integrations.outgoing import Outgoing
from slicebook.integrations.spoolman.integration import Settings, Spoolman


@pytest.fixture
def server() -> Iterator[FakeSpoolman]:
    """A pretend server."""
    with fake_spoolman() as fake:
        yield fake


def _client(fake: FakeSpoolman, **more: str) -> Spoolman:
    return Spoolman(Settings.model_validate({"address": f"{fake.address}/", **more}))


def test_spools_are_described(server: FakeSpoolman) -> None:
    """With the price of a kilogram, whether the spool or its filament has it."""
    client = _client(server)
    client.check()
    orange, galaxy = client.spools()
    assert (orange.id, number_of(orange.id)) == (ORANGE, "1")
    assert (orange.name, orange.material) == ("Prusament Orange", "PETG")
    assert (orange.color, orange.left, orange.price_per_kg) == ("#f0b010", 120, 29.9)
    assert (galaxy.name, galaxy.color, galaxy.left) == ("Galaxy", "#111111", None)
    assert galaxy.price_per_kg == 19
    assert (orange.brand, orange.full, orange.location) == ("Prusament", 1000, "Shelf 1")
    assert orange.used_at == datetime(2026, 12, 20, 9, 30, tzinfo=UTC)
    assert orange.added_at == datetime(2025, 12, 1, 10, tzinfo=UTC)
    assert (galaxy.brand, galaxy.full, galaxy.location, galaxy.used_at) == (None, 500, None, None)


def test_each_price_goes_with_its_own_weight(server: FakeSpoolman) -> None:
    """A spool does not always hold a kilogram, whatever its filament says."""

    def price(kind: dict[str, object], **spool: object) -> tuple[float | None, bool]:
        filament = {"id": 1, "name": "Red", "material": "PLA", **kind}
        server.spools = {1: {"id": 1, "filament": filament, **spool}}
        (found,) = _client(server).spools()
        return found.price_per_kg and round(found.price_per_kg, 2), found.zero_price

    kilogram = {"price": 14.95, "weight": 1000}
    # Half a kilogram that has a price of its own, or not.
    assert price(kilogram, price=14.95, initial_weight=500) == (29.9, False)
    assert price(kilogram, initial_weight=500) == (14.95, False)
    assert price(kilogram, price=7) == (7, False)
    # Nobody gives spools away: the filament says what it is worth, and people are told.
    assert price(kilogram, price=0, initial_weight=1000) == (14.95, True)
    assert price({"weight": 1000}, price=0) == (None, False)
    assert price({"price": 14.95}, price=0) == (None, False)
    assert price({"price": 14.95}, initial_weight=500) == (29.9, False)
    assert price({}) == (None, False)


def test_a_spool_has_a_page(server: FakeSpoolman) -> None:
    """Where the server finds Spoolman, or elsewhere for browsers. Never with the password."""
    orange, _ = _client(server, username="me", password="secret").spools()  # noqa: S106 - a test
    assert orange.page == f"{server.address}/spool/show/1"
    other = _client(server, page_address="https://spools.example.org/base/").spools()[0]
    assert other.page == "https://spools.example.org/base/spool/show/1"


@pytest.mark.parametrize("address", ["javascript:alert(1)", "https://me:secret@nas", "nas:7912"])
def test_the_page_is_on_the_web(server: FakeSpoolman, address: str) -> None:
    """Whoever clicks on it goes there."""
    with pytest.raises(ValidationError):
        _client(server, page_address=address)


def test_it_is_only_read(server: FakeSpoolman) -> None:
    """Two questions, and nothing with them."""
    client = _client(server)
    client.check()
    client.spools()
    assert server.asked == [("GET", "/api/v1/info", None), ("GET", "/api/v1/spool", None)]


def test_no_integration_can_write() -> None:
    """The only way out has no word for it (docs/adr/0028)."""
    known = {name for name in vars(Outgoing) if not name.startswith("_")}
    assert known == {"get", "text", "digest"}


def test_a_proxy_may_want_a_password(server: FakeSpoolman) -> None:
    """Only sent when there is one."""
    _client(server).check()
    _client(server, username="me", password="secret").check()  # noqa: S106 - a test
    assert server.logins == [None, "Basic bWU6c2VjcmV0"]


@pytest.mark.parametrize(
    ("mood", "problem"),
    [
        (401, Problem.REFUSED),
        (404, Problem.UNEXPECTED),
        (500, Problem.UNEXPECTED),
        (503, Problem.NOT_READY),
        ("cut", Problem.UNREACHABLE),
        ("half", Problem.UNREACHABLE),
        ("html", Problem.UNEXPECTED),
        # Not followed: the address is the one that the administrator gave.
        (302, Problem.UNEXPECTED),
    ],
)
def test_failures_say_what_is_known(
    server: FakeSpoolman, mood: int | str, problem: Problem
) -> None:
    """People have something to look at."""
    server.mood = mood
    with pytest.raises(IntegrationError) as failure:
        _client(server).spools()
    assert failure.value.problem == problem


def test_a_proxy_may_compress(server: FakeSpoolman) -> None:
    """What comes out is the same."""
    plain = _client(server).spools()
    server.mood = "gzip"
    assert _client(server).spools() == plain


def test_nobody_answers() -> None:
    """It is asleep, or the address is wrong."""
    with fake_spoolman() as gone:
        client = _client(gone)
    with pytest.raises(IntegrationError) as failure:
        client.spools()
    assert failure.value.problem == Problem.UNREACHABLE


def test_another_server_is_not_spoolman(server: FakeSpoolman) -> None:
    """A list that is not one of spools."""
    server.spools = {1: {"title": "Something else"}}
    with pytest.raises(IntegrationError) as failure:
        _client(server).spools()
    assert failure.value.problem == Problem.UNEXPECTED


@pytest.mark.parametrize("answer", ['{"message": "a page"}', '"' + "x" * (11 * 1024 * 1024) + '"'])
def test_an_answer_of_another_kind(server: FakeSpoolman, answer: str) -> None:
    """Something else than a list, or an answer that would fill the memory."""
    server.mood = "html"
    server.page = answer
    with pytest.raises(IntegrationError) as failure:
        _client(server).spools()
    assert failure.value.problem == Problem.UNEXPECTED
