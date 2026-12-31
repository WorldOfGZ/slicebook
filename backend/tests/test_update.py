"""The script that updates every published version (scripts/check_update.py): what it notices."""

import re
from typing import Any

import check_update
import pytest


@pytest.mark.parametrize(
    ("before", "after", "said"),
    [
        ({"title": "Lamp"}, {"title": "Lamp", "color": "red"}, []),
        ({"color": None, "tags": []}, {"color": "red", "tags": ["petg"]}, []),
        ({"details": {"a": 1}}, {"details": {"b": 1}}, []),
        ({"title": "Lamp"}, {"title": "Lam"}, ['.title: "Lamp" became "Lam"']),
        ({"title": "Lamp"}, {}, [".title is gone"]),
        ({"tags": ["petg"]}, {"tags": []}, ['.tags: ["petg"] became []']),
        ([{"n": 1}, {"n": 2}], [{"n": 1}, {"n": 3}], ["[1].n: 2 became 3"]),
        ({"note": "Glue it"}, {"note": None}, ['.note: "Glue it" became null']),
    ],
)
def test_what_is_lost_is_named(before: Any, after: Any, said: list[str]) -> None:
    """What is new is not a problem, and what changed is one."""
    assert list(check_update.lost(before, after)) == said


def test_the_margin_left_the_cost_and_no_price_moved() -> None:
    """Prints of 0.1.0 and 0.2.0 counted it in."""
    before = {"cost": {"total": 1.65, "parts": {"filament": 1.1, "margin": 0.55}}}
    after = {"cost": {"total": 1.1, "parts": {"filament": 1.1}, "sale": {"price": 1.65}}}
    assert list(check_update.lost(before, after)) == []
    after["cost"]["sale"] = {"price": 1.6}
    assert list(check_update.lost(before, after)) == [".cost.sale.price: 1.65 became 1.6"]


def _version(*pictures: bool) -> dict[str, Any]:
    read = [
        {"number": number, "seconds": 5400, "grams": None, "picture": picture}
        for number, picture in enumerate(pictures, 1)
    ]
    return {"details": {"plates": read}}


def test_a_plate_that_lost_its_picture_is_named() -> None:
    """The details may change when a file is read again. What people see of a plate may not."""

    def given(_plate: int) -> bytes:
        return b"RIFF...."

    before = check_update.plates(_version(True, True, False), given)
    assert before["1"] == {"seconds": 5400, "picture": True}
    assert before["3"] == {"seconds": 5400}
    after = check_update.plates(_version(True, False, True), given)
    assert list(check_update.lost(before, after, "plates")) == ["plates.2.picture is gone"]
    # The server says that there is one, and gives something else.
    after = check_update.plates(_version(True, True, True), lambda _plate: b"<!doctype html>")
    said = ["plates.1.picture is gone", "plates.2.picture is gone"]
    assert list(check_update.lost(before, after, "plates")) == said
    assert check_update.plates({"details": None}, given) == {}


def test_every_version_is_tried() -> None:
    """From the first one, as the changelog names them."""
    found = check_update.published()
    assert found[:3] == ["0.1.0", "0.2.0", "0.3.0"]
    assert all(re.fullmatch(r"\d+\.\d+\.\d+", one) for one in found)


class _Owner:
    """Someone who asks what the files do not say any more."""

    def get(self, path: str) -> Any:
        assert path == "/library/losses"
        lost = [{"what": "printer", "plate": None}, {"what": "picture", "plate": 2}]
        return {"files": [{"file": "arm.gcode.3mf", "lost": lost}, {"file": "b.3mf", "lost": []}]}


def test_a_file_that_says_less_is_a_problem() -> None:
    """The details are left out of what is compared, and the new version compares them itself."""
    owner: Any = _Owner()
    assert list(check_update.poorer(owner)) == [
        "arm.gcode.3mf does not say any more: printer",
        "arm.gcode.3mf does not say any more: picture of plate 2",
    ]
