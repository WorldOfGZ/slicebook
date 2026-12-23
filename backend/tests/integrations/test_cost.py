"""What a print costs, and what it would sell for."""

import pytest
from pydantic import ValidationError

from slicebook.integrations.contract import Sale, Used, Work
from slicebook.integrations.cost.integration import Costs, Settings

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
    ):
        with pytest.raises(ValidationError):
            Settings.model_validate(wrong)
