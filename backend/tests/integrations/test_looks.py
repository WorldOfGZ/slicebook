"""What a filament looks like, from the colours of Spoolman, its catalogue and the names."""

from collections.abc import Iterator
from typing import Any

import pytest
from integrations.spoolman import FakeSpoolman, fake_spoolman

from slicebook.integrations.contract import Finish, Look, Spool
from slicebook.integrations.spoolman import looks
from slicebook.integrations.spoolman.integration import Settings, Spoolman

_CATALOGUE = "/api/v1/external/filament"


@pytest.fixture
def server() -> Iterator[FakeSpoolman]:
    """A pretend server."""
    with fake_spoolman() as fake:
        yield fake


def _spool(server: FakeSpoolman, **filament: Any) -> Spool:
    """The only one that it has."""
    described = {"id": 1, "name": "Red", "material": "PLA", "color_hex": "FF0000", **filament}
    server.spools = {1: {"id": 1, "filament": described}}
    (found,) = Spoolman(Settings.model_validate({"address": server.address})).spools()
    return found


def _finishes(server: FakeSpoolman, **filament: Any) -> tuple[Finish, ...]:
    look = _spool(server, **filament).look
    return look.finishes if look else ()


def test_one_plain_colour_has_nothing_more_to_say(server: FakeSpoolman) -> None:
    """Which is most of them."""
    plain = _spool(server)
    assert (plain.color, plain.look) == ("#ff0000", None)
    # Several colours that are one, or a colour that is not one.
    assert _spool(server, multi_color_hexes="00FF00", color_hex=None).look is None
    unknown = _spool(server, color_hex="red")
    assert (unknown.color, unknown.look) == (None, None)
    nothing = _spool(server, color_hex=None)
    assert (nothing.color, nothing.look) == (None, None)


def test_several_colours_come_in_their_order(server: FakeSpoolman) -> None:
    """One after the other, or side by side."""
    colors = {"color_hex": None, "multi_color_hexes": "FCB8C6, #FCDA94,A5D4CA,FAB293"}
    along = _spool(server, **colors, multi_color_direction="longitudinal")
    assert along.color == "#fcb8c6"
    assert along.look == Look(("#fcb8c6", "#fcda94", "#a5d4ca", "#fab293"), side_by_side=False)
    beside = _spool(server, **colors, multi_color_direction="coaxial").look
    assert beside and beside.side_by_side
    # Not said, or in words that a newer version would have.
    assert _spool(server, **colors).look == along.look
    assert _spool(server, **colors, multi_color_direction="spiral").look == along.look
    many = _spool(server, multi_color_hexes=",".join(["FCB8C6"] * 50)).look
    assert many and len(many.colors) == 20


def test_a_colour_may_let_light_through(server: FakeSpoolman) -> None:
    """Its last two digits say so."""
    assert _spool(server, color_hex="FFFFFF80").color == "#ffffff"
    assert _finishes(server, color_hex="FFFFFF80") == (Finish.TRANSLUCENT,)
    assert _finishes(server, color_hex="FFFFFFFF") == ()
    assert _finishes(server, multi_color_hexes="FF0000FF,00FF0022") == (Finish.TRANSLUCENT,)


@pytest.mark.parametrize(
    ("name", "finishes"),
    [
        ("Silk Rainbow-05", (Finish.SILK,)),
        ("SILK2 gold", (Finish.SILK,)),
        ("Matte White", (Finish.MATTE,)),
        ("Blue matt", (Finish.MATTE,)),
        ("Transparent Blue", (Finish.TRANSLUCENT,)),
        ("Clear", (Finish.TRANSLUCENT,)),
        ("Glow in the Dark Green", (Finish.GLOW,)),
        ("Glitter Silk Gold", (Finish.SILK, Finish.SPARKLE)),
        ("Marble Brick Red", (Finish.MARBLE,)),
        # Words that hold another one, or that mean something else.
        ("Nuclear Red", ()),
        ("Matter Grey", ()),
        ("Luminous Yellow", ()),
        ("Glowing Ember", ()),
    ],
)
def test_the_name_says_the_finish(
    server: FakeSpoolman, name: str, finishes: tuple[Finish, ...]
) -> None:
    """Brands write it on the box, and people type what they read."""
    assert _finishes(server, name=name) == finishes


def test_the_material_says_it_too(server: FakeSpoolman) -> None:
    """Some people write "PLA Silk" there."""
    assert _finishes(server, material="PLA Silk") == (Finish.SILK,)
    assert _finishes(server, name=None, material=None) == ()


def test_the_catalogue_says_the_rest(server: FakeSpoolman) -> None:
    """For the filaments that were added from it."""
    plain = {"finish": None, "pattern": None, "translucent": False, "glow": False}
    said: dict[str, dict[str, Any]] = {
        "plain": plain,
        "matte": {**plain, "finish": "matte", "more": "of a newer version"},
        "glossy": {**plain, "finish": "glossy"},
        "all": {"finish": "matte", "pattern": "sparkle", "translucent": True, "glow": True},
        "marble": {"pattern": "marble"},
        "new": {"finish": "velvet", "pattern": "wood"},
    }
    server.catalogue = [{"id": name, **about} for name, about in said.items()]
    assert _finishes(server, external_id="plain") == ()
    assert _finishes(server, external_id="matte") == (Finish.MATTE,)
    assert _finishes(server, external_id="glossy") == (Finish.GLOSSY,)
    assert _finishes(server, external_id="all") == (
        Finish.MATTE,
        Finish.TRANSLUCENT,
        Finish.SPARKLE,
        Finish.GLOW,
    )
    assert _finishes(server, external_id="marble") == (Finish.MARBLE,)
    assert _finishes(server, external_id="new") == ()
    assert _finishes(server, external_id="gone") == ()
    # It has no word for silk, and calls it glossy: once is enough.
    assert _finishes(server, external_id="glossy", name="Silk Red") == (Finish.SILK,)


def test_the_catalogue_is_only_asked_when_it_can_help(
    server: FakeSpoolman, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It is large: once a day, and never for filaments that people typed."""
    now = 0.0
    monkeypatch.setattr(looks.time, "monotonic", lambda: now)

    def asked() -> int:
        return sum(path == _CATALOGUE for _method, path, _body in server.asked)

    server.catalogue = [{"id": "one", "finish": "matte"}]
    _spool(server)
    assert asked() == 0
    for _time in range(3):
        assert _finishes(server, external_id="one") == (Finish.MATTE,)
    assert asked() == 1
    now += 23 * 3600
    _spool(server, external_id="one")
    assert asked() == 1
    now += 2 * 3600
    server.catalogue = [{"id": "one", "finish": "glossy"}]
    assert _finishes(server, external_id="one") == (Finish.GLOSSY,)
    assert asked() == 2


@pytest.mark.parametrize("answer", [404, 500, {"message": "no"}, [{"name": "without its number"}]])
def test_spools_do_without_the_catalogue(
    server: FakeSpoolman, monkeypatch: pytest.MonkeyPatch, answer: object
) -> None:
    """An older Spoolman has none. What was known before stays."""
    now = 0.0
    monkeypatch.setattr(looks.time, "monotonic", lambda: now)
    server.catalogue = answer
    assert _finishes(server, external_id="one") == ()
    server.catalogue = [{"id": "one", "finish": "matte"}]
    # It is not asked again at each page.
    assert _finishes(server, external_id="one") == ()
    now += 3601
    assert _finishes(server, external_id="one") == (Finish.MATTE,)
    server.catalogue = answer
    now += 24 * 3600
    assert _finishes(server, external_id="one") == (Finish.MATTE,)


def test_an_archived_spool_asks_for_nothing(server: FakeSpoolman) -> None:
    """Only those that are shown count."""
    filament = {"id": 1, "name": "Red", "external_id": "one"}
    server.spools = {1: {"id": 1, "filament": filament, "archived": True}}
    assert Spoolman(Settings.model_validate({"address": server.address})).spools() == []
    assert [path for _method, path, _body in server.asked] == ["/api/v1/spool"]
