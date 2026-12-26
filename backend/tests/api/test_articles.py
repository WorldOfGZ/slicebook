"""What is bought ready made: one list for every project, with one price for each article."""

import json
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from conftest import Browser
from library import folder, manifest, new_project, reload
from sqlalchemy import update

from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.models import ArticleShape, TrashEntry
from slicebook.services import articles
from slicebook.storage import library

SCREW: dict[str, Any] = {
    "name": "M3 x 8 screw",
    "category": "Screws",
    "shape": "screw",
    "reference": "DIN 912",
    "link": "https://shop.example/m3",
    "price": 4.5,
    "pack": 100,
}


def _article(browser: Browser, **fields: object) -> dict[str, Any]:
    answer = browser.send("POST", "/articles", {**SCREW, **fields})
    assert answer.status_code == 201, answer.text
    return answer.json()


def _take(
    browser: Browser, project: dict[str, Any], *wanted: tuple[dict[str, Any], int]
) -> list[dict[str, Any]]:
    body = [{"article_id": article["id"], "quantity": quantity} for article, quantity in wanted]
    answer = browser.send("POST", f"/projects/{project['id']}/articles", body)
    assert answer.status_code == 201, answer.text
    return answer.json()


def _list(browser: Browser) -> dict[str, Any]:
    answer = browser.send("GET", "/articles")
    assert answer.status_code == 200, answer.text
    return answer.json()


def _names(browser: Browser) -> tuple[list[str], list[tuple[str, str]]]:
    found = _list(browser)
    return (
        [one["name"] for one in found["articles"]],
        [(one["name"], one["shape"]) for one in found["categories"]],
    )


def _refused(browser: Browser, method: str, path: str, body: object = None) -> tuple[int, str]:
    answer = browser.send(method, path, body)
    return answer.status_code, answer.json()["code"]


def test_an_article_is_described_once(admin: Browser) -> None:
    """With the price of a pack, which is how it is sold."""
    assert _list(admin) == {"articles": [], "categories": [], "currency": None}
    assert admin.send("GET", "/session").json()["articles"] is False
    screw = _article(admin)
    (category,) = _list(admin)["categories"]
    assert screw == {
        **{name: SCREW[name] for name in ("name", "reference", "link", "price", "pack")},
        "id": screw["id"],
        "category_id": category["id"],
        "each": 0.045,
        "uses": [],
        "elsewhere": 0,
    }
    assert (category["name"], category["shape"]) == ("Screws", "screw")
    assert admin.send("GET", "/session").json()["articles"] is True
    # The same category, written by someone else. What it looks like is known already.
    nut = _article(admin, name="Bearing 608", category=" screws ", shape="nut", price=None)
    assert (nut["category_id"], nut["each"]) == (category["id"], None)
    assert _names(admin) == (["Bearing 608", "M3 x 8 screw"], [("Screws", "screw")])
    body = {"enabled": True, "settings": {"currency": "CHF"}}
    assert admin.send("PUT", "/integrations/cost", body).status_code == 200
    assert _list(admin)["currency"] == "CHF"


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("M3 screw", "m3  SCREW"),
        ("Écrou M4", "ecrou m4"),
        ("M4 \N{MULTIPLICATION SIGN} 8", "M4x8"),
        ("Vis (M3)", "vis(M3)"),
    ],
)
def test_two_names_of_the_same_thing(admin: Browser, one: str, other: str) -> None:
    """A name is on the list once, whoever types it."""
    article = _article(admin, name=one)
    assert _refused(admin, "POST", "/articles", {"name": other}) == (409, "article_exists")
    # It may be written better.
    changed = admin.send("PUT", f"/articles/{article['id']}", {"name": other})
    assert (changed.status_code, changed.json()["name"]) == (200, other)
    another = _article(admin, name="Magnet")
    path = f"/articles/{another['id']}"
    assert _refused(admin, "PUT", path, {"name": one}) == (409, "article_exists")
    assert articles.key("M3 x 8") != articles.key("M3 x 80")


@pytest.mark.parametrize(
    "wrong",
    [
        {"name": " "},
        {"price": -1},
        {"pack": 0},
        {"link": "javascript:alert(1)"},
        {"shape": "castle"},
        {"category": "a" * 61},
        {"reference": "a" * 81},
    ],
)
def test_an_article_makes_sense(admin: Browser, wrong: dict[str, object]) -> None:
    """Nothing that a click could run, and no pack of nothing."""
    assert admin.send("POST", "/articles", {**SCREW, **wrong}).status_code == 422
    assert admin.send("PUT", f"/articles/{uuid.uuid7()}", SCREW).status_code == 404
    assert admin.send("DELETE", f"/articles/{uuid.uuid7()}").status_code == 404


def test_a_project_takes_articles(admin: Browser) -> None:
    """Several at once. What it has already adds up."""
    project = new_project(admin)
    screw, magnet = _article(admin), _article(admin, name="Magnet", category="", price=None)
    lines = _take(admin, project, (screw, 4), (magnet, 2))
    assert lines[0] == {
        "id": lines[0]["id"],
        "article_id": screw["id"],
        "name": "M3 x 8 screw",
        "quantity": 4,
        "price": 0.045,
        "reference": "DIN 912",
        "link": "https://shop.example/m3",
    }
    again = _take(admin, project, (screw, 6), (screw, 2))
    assert [(one["id"], one["quantity"]) for one in again] == [(lines[0]["id"], 12)] * 2
    assert reload(admin, project)["hardware"] == [again[0], lines[1]]
    assert reload(admin, project)["complete"]["hardware"] == 0.54
    assert _take(admin, project, (screw, 9999))[0]["quantity"] == 9999
    # By its name too, for who does not know the list.
    path = f"/projects/{project['id']}/hardware"
    named = admin.send("POST", path, {"name": "MAGNET", "quantity": 3}).json()
    assert (named["id"], named["quantity"], named["name"]) == (lines[1]["id"], 5, "Magnet")
    counted = admin.send("PATCH", f"{path}/{named['id']}", {"quantity": 1})
    assert (counted.status_code, counted.json()) == (200, {**named, "quantity": 1})
    # The manifest says what another instance has to know.
    assert manifest(project)["format"] == 3
    assert manifest(project)["hardware"] == [
        {**SCREW, "quantity": 9999},
        {
            **{"name": "Magnet", "quantity": 1, "price": None, "pack": 100, "category": ""},
            **{"reference": "DIN 912", "link": SCREW["link"], "shape": None},
        },
    ]


def test_nothing_unknown_is_taken(admin: Browser) -> None:
    """All of them, or none."""
    project, screw = new_project(admin), _article(admin)
    path = f"/projects/{project['id']}/articles"
    known = {"article_id": screw["id"], "quantity": 1}
    body = [known, {"article_id": str(uuid.uuid7()), "quantity": 1}]
    assert _refused(admin, "POST", path, body) == (404, "not_found")
    for wrong in ([], [{**known, "quantity": 0}], [{**known, "quantity": 10_000}]):
        assert admin.send("POST", path, wrong).status_code == 422
    assert reload(admin, project)["hardware"] == []


def test_a_line_takes_another_article(admin: Browser) -> None:
    """The one before stays on the list. An object does not have the same one on two lines."""
    project = new_project(admin)
    screw, magnet = _article(admin), _article(admin, name="Magnet")
    line, other = _take(admin, project, (screw, 4), (magnet, 2))
    path = f"/projects/{project['id']}/hardware/{line['id']}"
    body = {"name": "magnet", "quantity": 1, "price": 9}
    assert _refused(admin, "PUT", path, body) == (409, "article_exists")
    # Refused as a whole.
    assert reload(admin, project)["hardware"] == [line, other]
    changed = admin.send("PUT", path, {"name": "Spring", "quantity": 1}).json()
    assert (changed["id"], changed["name"]) == (line["id"], "Spring")
    assert _names(admin)[0] == ["M3 x 8 screw", "Magnet", "Spring"]


def test_a_price_is_the_one_of_every_project(admin: Browser) -> None:
    """Corrected in one place. The projects say it in the library, and keep their date."""
    lamp, hook, other = (new_project(admin, name) for name in ("Lamp", "Hook", "Other"))
    screw, magnet = _article(admin), _article(admin, name="Magnet")
    _take(admin, lamp, (screw, 10))
    (line,) = _take(admin, hook, (screw, 20))
    _take(admin, other, (magnet, 1))
    before = [reload(admin, one)["updated_at"] for one in (lamp, hook)]
    changed = admin.send("PUT", f"/articles/{screw['id']}", {**SCREW, "price": 9}).json()
    assert (changed["each"], len(changed["uses"])) == (0.09, 2)
    for project, spent in ((lamp, 0.9), (hook, 1.8)):
        assert reload(admin, project)["complete"]["hardware"] == spent
        assert manifest(project)["hardware"][0]["price"] == 9
    assert [reload(admin, one)["updated_at"] for one in (lamp, hook)] == before
    assert manifest(other)["hardware"][0]["price"] == 4.5
    # A price that someone types in a project is the one of the article as well.
    path = f"/projects/{hook['id']}/hardware/{line['id']}"
    same = {"name": SCREW["name"], "quantity": 20}
    assert admin.send("PUT", path, {**same, "price": 0.09}).json()["price"] == 0.09
    assert _list(admin)["articles"][0]["pack"] == 100
    assert admin.send("PUT", path, {**same, "price": 0.5}).json()["price"] == 0.5
    assert (manifest(lamp)["hardware"][0]["price"], manifest(lamp)["hardware"][0]["pack"]) == (
        0.5,
        1,
    )
    # Nobody forgets a price by saying nothing.
    assert admin.send("PUT", path, same).json()["price"] == 0.5


def test_a_library_that_is_away_is_told_later(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The price is saved all the same."""
    project, screw = new_project(admin), _article(admin)
    _take(admin, project, (screw, 1))
    path = folder(project) / "_slicebook.json"
    path.unlink()
    with monkeypatch.context() as patched:
        patched.setattr(library, "write", _away)
        admin.send("PUT", f"/articles/{screw['id']}", {**SCREW, "price": 9})
        assert not path.exists()
    # The next change of any price catches up.
    category = _list(admin)["categories"][0]
    renamed = {"name": "Bolts", "shape": "rod"}
    admin.send("PUT", f"/articles/categories/{category['id']}", renamed)
    (line,) = manifest(project)["hardware"]
    assert (line["price"], line["category"], line["shape"]) == (9, "Bolts", "rod")


def _away(*_args: object) -> None:
    raise articles.AppError(articles.ErrorCode.LIBRARY_UNAVAILABLE, "away", 503)


def test_nobody_learns_of_a_project_that_is_not_theirs(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """The list is common, and says how many other projects need an article. Not which ones."""
    alice, bob = invite("alice"), invite("bob")
    secret, shared = new_project(alice, "Secret plans"), new_project(alice, "Lamp")
    screw = _article(alice)
    _take(alice, secret, (screw, 1))
    _take(alice, shared, (screw, 2))
    member = {"username": "bob", "role": "viewer"}
    alice.send("PUT", f"/projects/{shared['id']}/members", member)
    (seen,) = _list(bob)["articles"]
    assert seen["uses"] == [{"project_id": shared["id"], "project": "Lamp", "quantity": 2}]
    assert seen["elsewhere"] == 1
    assert "Secret plans" not in bob.send("GET", "/articles").text
    changed = bob.send("PUT", f"/articles/{screw['id']}", {**SCREW, "price": 5})
    assert (changed.status_code, changed.json()["elsewhere"]) == (200, 1)
    # An administrator sees every project.
    (seen,) = _list(admin)["articles"]
    assert ([use["project"] for use in seen["uses"]], seen["elsewhere"]) == (
        ["Lamp", "Secret plans"],
        0,
    )


def test_who_can_only_view_changes_nothing(admin: Browser, invite: Callable[..., Browser]) -> None:
    """They see the list, like everyone."""
    screw = _article(admin)
    guest = invite("guest", role="viewer")
    assert _names(guest) == ([SCREW["name"]], [("Screws", "screw")])
    category = f"/articles/categories/{screw['category_id']}"
    for method, path, body in (
        ("POST", "/articles", {"name": "Magnet"}),
        ("PUT", f"/articles/{screw['id']}", SCREW),
        ("DELETE", f"/articles/{screw['id']}", None),
        ("PUT", category, {"name": "Bolts", "shape": "rod"}),
        ("DELETE", category, None),
    ):
        assert _refused(guest, method, path, body) == (403, "forbidden")


def test_an_article_that_nobody_needs_can_go(admin: Browser) -> None:
    """For good, and its category with it when it was the last one."""
    project, screw = new_project(admin), _article(admin)
    (line,) = _take(admin, project, (screw, 1))
    assert _refused(admin, "DELETE", f"/articles/{screw['id']}") == (409, "article_used")
    admin.send("DELETE", f"/projects/{project['id']}/hardware/{line['id']}")
    assert admin.send("DELETE", f"/articles/{screw['id']}").status_code == 204
    assert _names(admin) == ([], [])


def test_what_comes_back_from_the_trash_finds_its_article(admin: Browser) -> None:
    """The same, even renamed. Made again when it had gone."""
    project, screw = new_project(admin), _article(admin)
    path = f"/projects/{project['id']}/hardware"

    def there_and_back(meanwhile: Callable[[], object]) -> dict[str, Any]:
        (line,) = reload(admin, project)["hardware"]
        assert admin.send("DELETE", f"{path}/{line['id']}").status_code == 204
        meanwhile()
        (entry,) = admin.send("GET", "/trash").json()
        assert admin.send("POST", f"/trash/{entry['id']}/restore").status_code == 200
        (after,) = reload(admin, project)["hardware"]
        return after

    (line,) = _take(admin, project, (screw, 3))
    renamed = {**SCREW, "name": "Bolt"}
    after = there_and_back(lambda: admin.send("PUT", f"/articles/{screw['id']}", renamed))
    assert after == {**line, "name": "Bolt"}
    after = there_and_back(lambda: admin.send("DELETE", f"/articles/{screw['id']}"))
    assert after == {**line, "name": "Bolt", "article_id": after["article_id"]}
    assert after["article_id"] != screw["id"]
    assert _names(admin) == (["Bolt"], [("Screws", "screw")])
    assert manifest(project)["hardware"] == [{**renamed, "quantity": 3}]
    # Taken again meanwhile: both are needed.
    after = there_and_back(lambda: _take(admin, project, ({"id": after["article_id"]}, 4)))
    assert after["quantity"] == 7


def test_what_was_deleted_before_there_was_a_list(admin: Browser) -> None:
    """A line had its own name and its own price then."""
    project = new_project(admin)
    path = f"/projects/{project['id']}/hardware"
    lamp = new_project(admin, "Lamp")
    known = _article(admin, name="Magnet", price=None)
    _take(admin, lamp, (known, 1))
    for name in ("Magnet", "Spring"):
        line = admin.send("POST", path, {"name": name, "quantity": 2}).json()
        admin.send("DELETE", f"{path}/{line['id']}")
    with open_database() as db:
        for entry in db.query(TrashEntry):
            (row,) = entry.content["hardware"]
            old = {k: v for k, v in row.items() if k not in {"article", "article_id"}}
            content = {**entry.content, "hardware": [{**old, "price": 0.25}]}
            db.execute(update(TrashEntry).where(TrashEntry.id == entry.id).values(content=content))
        db.commit()
    for entry in admin.send("GET", "/trash").json():
        assert admin.send("POST", f"/trash/{entry['id']}/restore").status_code == 200
    lines = reload(admin, project)["hardware"]
    assert sorted((one["name"], one["price"]) for one in lines) == [
        ("Magnet", 0.25),
        ("Spring", 0.25),
    ]
    # Nobody had given the price of the magnet: now every project has it.
    assert manifest(lamp)["hardware"][0]["price"] == 0.25


def test_categories_belong_to_people(admin: Browser) -> None:
    """Renamed, drawn otherwise, or forgotten without losing an article."""
    project = new_project(admin)
    screw, magnet = _article(admin), _article(admin, name="Magnet", category="Magnets")
    _take(admin, project, (screw, 1))
    path = f"/articles/categories/{screw['category_id']}"
    assert _refused(admin, "PUT", path, {"name": "magnets", "shape": "disc"}) == (
        409,
        "category_exists",
    )
    answer = admin.send("PUT", path, {"name": "SCREWS", "shape": "rod"})
    assert answer.json() == {"id": screw["category_id"], "name": "SCREWS", "shape": "rod"}
    assert manifest(project)["hardware"][0]["category"] == "SCREWS"
    assert admin.send("DELETE", path).status_code == 204
    assert _names(admin) == (["M3 x 8 screw", "Magnet"], [("Magnets", "screw")])
    assert manifest(project)["hardware"][0]["category"] == ""
    assert _list(admin)["articles"][0]["category_id"] is None
    # The last article of a category takes it away when it leaves.
    changed = {**SCREW, "name": "Magnet", "category": "Discs", "shape": "disc"}
    admin.send("PUT", f"/articles/{magnet['id']}", changed)
    assert _names(admin)[1] == [("Discs", "disc")]
    for method, body in (("PUT", {"name": "a", "shape": "box"}), ("DELETE", None)):
        assert _refused(admin, method, path, body) == (404, "not_found")
    assert admin.send("PUT", path, {"name": " ", "shape": "box"}).status_code == 422


def test_an_import_finds_the_articles_that_are_there(admin: Browser) -> None:
    """What is known here wins, except for a price that nobody gave."""
    project = new_project(admin)
    magnet = _article(admin, name="Magnet", price=None, reference="N52")
    _article(admin, name="Nut", price=2)
    _take(admin, project, (magnet, 1))
    about = {"title": "Copy", "format": 3}
    said = {"quantity": 2, "price": 3, "pack": 10, "reference": "other"}
    hardware = [
        {"name": "MAGNET", **said},
        {"name": "Nut", **said},
        {"name": "Spring", **said, "category": "Springs", "shape": "spring"},
        {"name": "spring", "quantity": 5},
    ]
    # Written by v0.4, which knew nothing else.
    hardware.append({"name": "Washer", "quantity": 1, "price": 0.01})
    waiting = get_settings().library_dir / "_import" / "copy"
    waiting.mkdir(parents=True)
    described = json.dumps({**about, "hardware": hardware})
    (waiting / "_slicebook.json").write_text(described, encoding="utf-8")
    copy = _imported(admin, "copy")
    assert [(one["name"], one["quantity"], one["price"]) for one in copy["hardware"]] == [
        ("Magnet", 2, 0.3),
        ("Nut", 2, 0.02),
        ("Spring", 7, 0.3),
        ("Washer", 1, 0.01),
    ]
    assert [one["reference"] for one in copy["hardware"]] == ["N52", "DIN 912", "other", ""]
    assert _names(admin)[1] == [("Screws", "screw"), ("Springs", "spring")]
    assert manifest(project)["hardware"][0]["price"] == 3


def _imported(admin: Browser, name: str) -> dict[str, Any]:
    assert admin.send("POST", "/imports", {"name": name, "title": "Copy"}).status_code == 202
    for _ in range(400):
        job = admin.send("GET", "/imports").json()[0]["job"]
        if job["state"] == "done":
            return reload(admin, {"id": job["project_id"]})
        time.sleep(0.05)
    raise AssertionError("never imported")


def test_the_same_article_from_everywhere_at_once(admin: Browser) -> None:
    """Made once, and nobody waits for a lock that never opens."""
    projects = [new_project(admin, f"Project {number}") for number in range(6)]

    def add(project: dict[str, Any]) -> int:
        body = {"name": "Magnet", "quantity": 1, "price": 0.1}
        return admin.send("POST", f"/projects/{project['id']}/hardware", body).status_code

    with ThreadPoolExecutor(6) as pool:
        assert set(pool.map(add, projects * 3)) == {201}
    ((magnet,), categories) = _list(admin)["articles"], _list(admin)["categories"]
    assert ([use["quantity"] for use in magnet["uses"]], categories) == ([3] * 6, [])


def test_a_search_finds_a_reference(admin: Browser) -> None:
    """Written on the bag, when the name is not."""
    project = new_project(admin, "Wall hook")
    _take(admin, project, (_article(admin), 1))
    (hit,) = admin.send("GET", "/search?q=din 912").json()
    assert (hit["project"], hit["excerpt"]) == ("Wall hook", "M3 x 8 screw, DIN 912")


def test_every_shape_has_a_name() -> None:
    """The interface draws each one: frontend/src/articles.ts."""
    assert len(ArticleShape) == 12
