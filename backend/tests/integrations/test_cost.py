"""What a print costs."""

import pytest
from pydantic import ValidationError

from slicebook.integrations.contract import Used
from slicebook.integrations.cost.integration import Costs, Settings


def test_everything_adds_up() -> None:
    """Filament, electricity, wear, then the margin on all of it."""
    costs = Costs(
        Settings(
            currency="chf",
            filament_price=20,
            power=120,
            electricity_price=0.25,
            machine_price=0.1,
            margin=50,
        )
    )
    # Two hours, 100 g at 30 per kg from a known spool, and 50 g at the usual price.
    cost = costs.cost(7200, [Used(100, 30), Used(50)])
    assert cost is not None
    assert cost.parts == {"filament": 4.0, "electricity": 0.06, "machine": 0.2, "margin": 2.13}
    assert (cost.total, cost.currency) == (6.39, "CHF")
    assert cost.total == pytest.approx(sum(cost.parts.values()))


def test_what_is_not_known_does_not_count() -> None:
    """A free spool is free, which is not the same as an unknown price."""
    costs = Costs(Settings())
    assert costs.cost(None, []) is None
    assert costs.cost(3600, []) == costs.cost(1, [])
    free = costs.cost(None, [Used(100, 0)])
    assert free is not None
    assert (free.total, free.parts) == (0, {})


def test_prices_make_sense() -> None:
    """The form says it too."""
    for wrong in ({"currency": "euros"}, {"power": -1}, {"margin": "a lot"}):
        with pytest.raises(ValidationError):
            Settings.model_validate(wrong)
