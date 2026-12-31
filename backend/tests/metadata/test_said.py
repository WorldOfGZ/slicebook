"""What a file said and does not say any more (metadata/said.py)."""

from typing import Any

import pytest

from slicebook.metadata.details import Details
from slicebook.metadata.said import UNREAD, Lost, Said, about, lost

PLATE = {"number": 1, "seconds": 559, "grams": 1.68, "picture": True, "supports": True}


def _file(slicing: dict[str, Any] | None = None, **changed: Any) -> dict[str, Any]:
    about_it = {"printer": "Snapmaker U1", "plates": [PLATE], "slicing": slicing}
    return Details.model_validate({**about_it, **changed}).model_dump(mode="json")


def _without(*names: str) -> dict[str, Any]:
    return {name: value for name, value in PLATE.items() if name not in names}


@pytest.mark.parametrize(
    ("after", "expected"),
    [
        (_file(), []),
        # More, or something else, is what an update is for.
        (_file({"walls": 3}, plates=[{**PLATE, "seconds": 600, "layers": 40}]), []),
        (_file(plates=[_without("picture")]), [("picture", 1)]),
        (_file(plates=[{**PLATE, "supports": False}]), [("supports", 1)]),
        (_file(printer=None, plates=[_without("grams")]), [("printer", None), ("grams", 1)]),
        (_file(plates=[]), [(name, 1) for name in ("grams", "picture", "seconds", "supports")]),
    ],
)
def test_what_a_file_does_not_say_any_more(after: dict[str, Any], expected: list[Said]) -> None:
    """On which plate, when it is about one."""
    assert lost(_file(), after) == expected


def test_the_settings_are_compared_one_by_one() -> None:
    """What is off or at zero is not missed, and what only says how to read the others neither."""
    by_hand = {
        "painted": [{"kind": "seam", "names": ["Arm"], "mark": "1"}],
        "varied": {"names": ["Arm"], "lowest": 0.1, "highest": 0.3, "mark": "2"},
    }
    said = {"walls": 3, "supports": "tree", "extras": ["ironing"], "by_hand": by_hand}
    vague = {
        "partial": True,
        "infill": 0,
        "scarf": False,
        "changed": ["walls"],
        "others": {"a": "b"},
    }
    before = _file({**said, **vague})
    assert lost(before, _file(said)) == []
    names = [("hand_layers", None), ("hand_seam", None), ("ironing", None)]
    assert lost(before, _file({"supports": "none"})) == [
        *names,
        ("supports", None),
        ("walls", None),
    ]
    assert lost(_file({"supports": "none"}), _file()) == []


def test_a_file_that_is_not_read_any_more_only_says_that() -> None:
    """What it said before is still shown."""
    assert lost(_file(), None) == [UNREAD]
    assert lost(_file(), None, [("picture", 1)]) == [UNREAD, ("picture", 1)]
    assert lost(_file(), _file(), [UNREAD]) == []


def test_what_never_was_is_not_missed() -> None:
    """Nor in the shape that the first versions of Slicebook gave to it."""
    assert lost(None, None) == lost(None, _file()) == lost({}, _file()) == []
    assert lost({"plates": [{"number": 1}], "shape": "round"}, {"plates": None}) == []


def test_what_is_missing_stays_so_until_it_comes_back() -> None:
    """The second update compares with what the first one found, which had lost it already."""
    poorer = _file(plates=[_without("picture")])
    already = lost(_file(), poorer)
    assert lost(poorer, poorer, already) == already
    worse = _file(plates=[_without("picture", "grams")])
    assert lost(poorer, worse, already) == [("grams", 1), ("picture", 1)]
    assert lost(poorer, _file(), already) == []


@pytest.mark.parametrize(
    ("said", "expected"),
    [
        (UNREAD, Lost.READING),
        (("seconds", 2), Lost.TIME),
        (("supports", 2), Lost.SUPPORTS),
        (("supports", None), Lost.SUPPORTS),
        (("support_gap", None), Lost.SUPPORTS),
        (("hand_seam", None), Lost.BY_HAND),
        (("nozzle", None), Lost.PRINTER),
        (("mass", None), Lost.OTHERS),
        (("walls", None), Lost.SETTINGS),
        (("ironing", None), Lost.SETTINGS),
        # Kept by a version that had another word for it.
        (("weight", 1), Lost.OTHERS),
    ],
)
def test_each_thing_has_a_word_for_people(said: Said, expected: Lost) -> None:
    """The settings are told as a whole: the logs have their names."""
    assert about(said) == expected
