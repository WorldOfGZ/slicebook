"""What a print costs, and what it would sell for."""

import pytest
from pydantic import ValidationError

from slicebook.integrations.contract import FilamentCost, PriceOf, Sale, Used, Work
from slicebook.integrations.cost.integration import Costs, PrinterPrices, Settings

WORKSHOP = Settings(
    currency="chf",
    filament_price=20,
    power=120,
    electricity_price=0.25,
    machine_price=0.1,
    preparation=5,
    hourly_price=12,
    failures=10,
    margin=40,
    tax=20,
)


def test_everything_adds_up() -> None:
    """Filament, electricity, wear and preparation, then what the failed ones cost."""
    # Two hours on two plates, 100 g at 30 per kg from a known spool, and 50 g at the usual price.
    work = Work(7200, [Used(100, 30), Used(50)], plates=2)
    cost = Costs(WORKSHOP).cost(work)
    assert cost is not None
    assert cost.parts == {
        "filament": 4.0,
        "electricity": 0.06,
        "machine": 0.2,
        "preparation": 2.0,
        # One in ten fails: the nine others pay for it. A ninth of 6.26.
        "failures": 0.7,
    }
    assert (cost.total, cost.currency) == (6.96, "CHF")
    assert cost.total == pytest.approx(sum(cost.parts.values()))
    # The numbers that people need to do it again by themselves.
    assert cost.basis == {
        "seconds": 7200,
        "grams": 150,
        "filament_price": 26.67,
        "power": 120,
        "electricity_price": 0.25,
        "machine_price": 0.1,
        "minutes": 10,
        "hourly_price": 12,
        "failures": 10,
        "margin": 40,
        "tax": 20,
    }


def test_each_filament_has_its_own_price() -> None:
    """The one that came with it, then the one of its material, then the usual one."""
    settings = Settings.model_validate(
        {"filament_price": 15, "materials": {" petg ": 22, "TPU": 0}}
    )
    filament = [
        Used(45.4, 14.95, "PLA"),
        Used(8.8, None, "PETG"),
        Used(10, None, "TPU"),
        Used(10, None, "ASA"),
        Used(10),
        # A price that came with it counts, whatever was typed.
        Used(10, 30, "PETG"),
    ]
    cost = Costs(settings).cost(Work(None, filament))
    assert cost is not None
    assert cost.filaments == [
        FilamentCost(0.68, 14.95, PriceOf.GIVEN),
        FilamentCost(0.19, 22, PriceOf.MATERIAL),
        # Zero was typed, and is a price.
        FilamentCost(0, 0, PriceOf.MATERIAL),
        FilamentCost(0.15, 15, PriceOf.USUAL),
        FilamentCost(0.15, 15, PriceOf.USUAL),
        FilamentCost(0.3, 30, PriceOf.GIVEN),
    ]
    # What people read adds up.
    assert cost.parts == {"filament": 1.47}
    assert cost.basis == {"grams": 94.2, "filament_price": 15.63}


def test_a_printer_may_have_its_own_prices() -> None:
    """What was typed for it replaces the usual price, and nothing else moves."""

    def hour(**prices: float) -> tuple[float, float, dict[str, float]]:
        work = Work(36_000, [Used(100)], printed=True, printer=PrinterPrices.model_validate(prices))
        cost = Costs(WORKSHOP).cost(work)
        assert cost is not None
        assert (cost.parts["filament"], cost.parts["preparation"]) == (2, 1)
        own = {name: cost.basis.get(name, 0) for name in ("machine_cost", "machine_hours")}
        return cost.parts.get("machine", 0), cost.parts.get("electricity", 0), own

    usual = {"machine_cost": 0, "machine_hours": 0}
    assert hour() == (1, 0.3, usual)
    assert hour(price=900, upkeep=100, hours=5000, power=300) == (
        2,
        0.75,
        {"machine_cost": 1000, "machine_hours": 5000},
    )
    # One of the two is enough. Both say nothing without the hours.
    assert hour(price=900, hours=5000)[0] == 1.8
    assert hour(upkeep=100, hours=5000)[0] == 0.2
    assert hour(price=900, upkeep=100) == (1, 0.3, usual)
    assert hour(price=900, hours=0) == (1, 0.3, usual)
    assert hour(hours=5000) == (1, 0.3, usual)
    # Zero was typed, and is a price: a printer that was given wears out for nothing.
    assert hour(price=0, hours=5000, power=0) == (0, 0, usual)


def test_the_sale_is_apart_from_the_cost() -> None:
    """The margin is a part of the price before tax, and the cost never holds it."""
    work = Work(None, [Used(1000)])

    def sale(**prices: float) -> tuple[float, Sale | None]:
        cost = Costs(Settings.model_validate({"filament_price": 10, **prices})).cost(work)
        assert cost is not None
        assert cost.parts == {"filament": 10}
        return cost.total, cost.sale

    assert sale() == (10, None)
    assert sale(margin=50) == (10, Sale(price=20, before_tax=20, margin=10, tax=0))
    assert sale(tax=20) == (10, Sale(price=12, before_tax=10, margin=0, tax=2))
    assert sale(margin=50, tax=20) == (10, Sale(price=24, before_tax=20, margin=10, tax=4))
    # What the margin of 50 % of v0.2, added to the cost, becomes: the same price.
    assert sale(margin=33.3333) == (10, Sale(price=15, before_tax=15, margin=5, tax=0))


def test_a_print_does_not_pay_for_the_ones_that_failed() -> None:
    """They were written down with their own cost, and would count twice in a project."""
    cost = Costs(WORKSHOP).cost(Work(7200, [Used(50)], printed=True))
    assert cost is not None
    assert "failures" not in cost.parts
    assert "failures" not in cost.basis
    assert cost.parts["preparation"] == 1


def test_what_is_not_known_does_not_count() -> None:
    """A free spool is free, which is not the same as an unknown price."""
    costs = Costs(Settings())
    assert costs.cost(Work(None, [])) is None
    for seconds in (1, 3600):
        nothing = costs.cost(Work(seconds, []))
        assert nothing is not None
        assert (nothing.total, nothing.parts, nothing.basis) == (0, {}, {"seconds": seconds})
    free = costs.cost(Work(None, [Used(100, 0)]))
    assert free is not None
    assert (free.total, free.parts) == (0, {})


def test_prices_make_sense() -> None:
    """The form says it too. A margin cannot be the whole price, or it would have no end."""
    for wrong in (
        {"currency": "euros"},
        {"power": -1},
        {"margin": "a lot"},
        {"margin": 100},
        {"failures": 100},
        {"materials": {"PLA": -1}},
        {"materials": {"": 20}},
        {"materials": {f"PLA {number}": 1 for number in range(201)}},
    ):
        with pytest.raises(ValidationError):
            Settings.model_validate(wrong)
