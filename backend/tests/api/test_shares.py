"""Public links: what they show, what they never show, and when they stop."""

import io
import json
import os
import zipfile
from collections.abc import Callable
from datetime import timedelta
from threading import BoundedSemaphore
from typing import Any

import httpx2
import pytest
from conftest import PASSWORD, Browser
from fastapi.responses import FileResponse
from fastapi.testclient import TestClient
from library import (
    CUBE,
    TALLER,
    add_version,
    allow_sharing,
    folder,
    light,
    new_project,
    picture,
    reload,
    upload,
)
from metadata.test_clean import personal_photo, personal_project
from metadata.test_readers import FIXTURES
from sqlalchemy import select

from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.models import FileVersion, Share
from slicebook.models.base import utc_now
from slicebook.services import isolated, shares, upkeep
from slicebook.storage import pictures


def _share(browser: Browser, project: dict[str, Any], **fields: object) -> str:
    """Create a link and return its path, where an administrator allowed them."""
    allow_sharing()
    answer = browser.send("POST", f"/projects/{project['id']}/shares", fields)
    assert answer.status_code == 201, answer.text
    return answer.json()["path"]


@pytest.fixture
def visitor(client: TestClient) -> TestClient:
    """Someone without an account, nor any cookie."""
    return TestClient(client.app, raise_server_exceptions=False)


def _data(visitor: TestClient, path: str, key: str | None = None) -> httpx2.Response:
    return visitor.get(f"{path}/data", headers={"X-Share-Key": key} if key else {})


def _full(admin: Browser) -> dict[str, Any]:
    project = new_project(admin, description="On the desk")
    path = f"/projects/{project['id']}"
    add_version(admin, project, comment="Private words")
    add_version(admin, project, content=TALLER)
    add_version(admin, project, "plate.gcode.3mf", personal_project())
    admin.send("POST", f"{path}/notes", {"title": "Assembly", "content": "Glue it"})
    admin.send("POST", f"{path}/links", {"title": "Model", "url": "https://example.com"})
    body = {"upload_id": upload(admin, project, picture()), "caption": "Front"}
    admin.send("POST", f"{path}/photos", body)
    written = admin.send("POST", f"{path}/prints", {"result": "failed", "printer": "U1"}).json()
    body = {"upload_id": upload(admin, project, picture()), "print_id": written["id"]}
    admin.send("POST", f"{path}/photos", body)
    return reload(admin, project)


def test_a_link_shows_a_project_and_nothing_about_people(
    admin: Browser, visitor: TestClient
) -> None:
    """No account, no date, no print, no printer, no comment, no old version."""
    project = _full(admin)
    path = _share(admin, project, name="For Paul")
    answer = _data(visitor, path)
    assert answer.status_code == 200
    shown = answer.json()
    assert (shown["title"], shown["description"]) == ("Desk lamp", "On the desk")
    assert [file["name"] for file in shown["files"]] == ["bracket.stl", "plate.gcode.3mf"]
    assert shown["notes"] == [{"title": "Assembly", "content": "Glue it"}]
    assert [(photo["caption"], photo["framing"]) for photo in shown["photos"]] == [("Front", 50)]
    for secret in ("owner", "Private words", "Paul", "2026-", "U1", "failed", project["id"]):
        assert secret not in answer.text, secret
    for file in project["files"]:
        assert file["id"] not in answer.text
    assert "set-cookie" not in answer.headers
    assert answer.headers["Cache-Control"] == "no-store"
    assert answer.headers["Referrer-Policy"] == "no-referrer"


def test_nobody_shares_before_an_administrator_allows_it(
    admin: Browser, invite: Callable[..., Browser], visitor: TestClient
) -> None:
    """Whoever runs the instance answers for what it publishes. An update breaks no link."""
    alice = invite("alice")
    project = new_project(alice)
    path = f"/projects/{project['id']}/shares"
    for who in (alice, admin):
        refused = who.send("POST", path, {})
        assert (refused.status_code, refused.json()["code"]) == (409, "sharing_off")
        assert who.send("GET", "/session").json()["sharing"] == "unset"
    # A link of before that.
    link = _share(alice, project)
    allow_sharing(None)
    assert _data(visitor, link).status_code == 200
    settings = admin.send("GET", "/settings").json()["settings"]
    assert settings["public_sharing"] is None

    for allowed, status, state in ((False, 404, "off"), (True, 200, "on")):
        body = {**settings, "public_sharing": allowed}
        assert admin.send("PUT", "/settings", body).status_code == 200
        assert _data(visitor, link).status_code == status
        assert alice.send("GET", "/session").json()["sharing"] == state
        (told,) = alice.send("GET", path).json()
        assert told["works"] is allowed
        assert alice.send("POST", path, {}).status_code == (201 if allowed else 409)
    refused = alice.send("PUT", "/settings", {**settings, "public_sharing": True})
    assert refused.status_code == 403
    assert admin.send("GET", "/activity").json()[0]["action"] == "share_created"


def test_a_public_page_says_who_answers_for_it(admin: Browser, visitor: TestClient) -> None:
    """When an administrator gave it, and never before the password of the link."""
    project = new_project(admin)
    path, locked = _share(admin, project), _share(admin, project, password=PASSWORD)
    assert _data(visitor, path).json()["contact"] == ""
    settings = admin.send("GET", "/settings").json()["settings"]
    contact = "The workshop, workshop@example.com"
    assert admin.send("PUT", "/settings", {**settings, "contact": f" {contact} "}).is_success
    assert _data(visitor, path).json()["contact"] == contact
    for other in (locked, "/s/unknown"):
        assert contact not in _data(visitor, other).text


def test_a_photo_sent_as_a_file_does_not_say_where_it_was_taken(
    admin: Browser, visitor: TestClient
) -> None:
    """People drop them with the other files, and not only among the photos."""
    project = new_project(admin)
    for name, kind in (("desk.JPG", "JPEG"), ("desk.png", "PNG"), ("desk.webp", "WEBP")):
        assert add_version(admin, project, name, personal_photo(kind)).json()["cleaned"] is True
    add_version(admin, project, "odd.jpg", b"Somebody was here")
    path = _share(admin, project)
    for file in _data(visitor, path).json()["files"]:
        answer = visitor.get(f"{path}/files/{file['id']}")
        assert b"Somebody" not in answer.content, file["name"]
        assert answer.status_code == (404 if file["name"] == "odd.jpg" else 200), file["name"]


def test_a_link_opens_on_what_was_chosen(admin: Browser, visitor: TestClient) -> None:
    """The file that stands for the project comes first. A photo changes nothing."""
    project = _full(admin)
    path = _share(admin, project)
    for item, first in ((None, None), (project["files"][1], 1), (project["photos"][0], None)):
        body = {"item_id": item and item["id"]}
        assert admin.send("PUT", f"/projects/{project['id']}/cover", body).status_code == 200
        shown = _data(visitor, path).json()
        assert shown["first"] == (None if first is None else shown["files"][first]["id"])


def test_a_link_gives_the_good_version(admin: Browser, visitor: TestClient) -> None:
    """Not a trial that came after it."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    add_version(admin, project, content=TALLER)
    path = _share(admin, project)
    good = f"/projects/{project['id']}/files/{file['id']}/good"
    for number, size in ((None, len(TALLER)), (1, len(CUBE)), (None, len(TALLER))):
        assert admin.send("PUT", good, {"number": number}).status_code == 200
        (shown,) = _data(visitor, path).json()["files"]
        assert shown["size"] == size


def test_files_are_given_without_what_they_say_about_people(
    admin: Browser, visitor: TestClient
) -> None:
    """The library keeps the original."""
    project = _full(admin)
    path = _share(admin, project)
    mesh, plate = _data(visitor, path).json()["files"]
    answer = visitor.get(f"{path}/files/{plate['id']}")
    assert answer.status_code == 200, answer.text
    with zipfile.ZipFile(io.BytesIO(answer.content)) as cleaned:
        everything = b"".join(cleaned.read(name) for name in cleaned.namelist())
    assert b"1234567890" not in everything
    assert "plate.gcode.3mf" in answer.headers["Content-Disposition"]
    assert visitor.get(f"{path}/files/{mesh['id']}").content == TALLER.replace(b" taller", b"")
    photo = _data(visitor, path).json()["photos"][0]["id"]
    for query in ("", "?small=1"):
        assert visitor.get(f"{path}/photo/{photo}{query}").content[:2] == b"\xff\xd8"
    with zipfile.ZipFile(io.BytesIO(visitor.get(f"{path}/all").content)) as whole:
        assert whole.namelist() == ["bracket.stl", "plate.gcode.3mf"]
        assert whole.testzip() is None


def test_the_name_of_a_profile_stays_at_home(admin: Browser, visitor: TestClient) -> None:
    """It often holds a first name. The page does not show it, and the file no longer says it."""
    project = new_project(admin)
    content = (FIXTURES / "orcaslicer-2.5.4-changed.gcode.3mf").read_bytes()
    add_version(admin, project, "plate.gcode.3mf", content)
    path = _share(admin, project)
    page = _data(visitor, path)
    assert "Jane" not in page.text
    assert "slicing" not in page.text
    file = page.json()["files"][0]
    answer = visitor.get(f"{path}/files/{file['id']}")
    with zipfile.ZipFile(io.BytesIO(answer.content)) as cleaned:
        everything = b"".join(cleaned.read(name) for name in cleaned.namelist())
    assert b"Jane" not in everything
    assert b"0.20mm Standard @BBL A1M" in everything


def test_every_link_that_does_not_work_gives_the_same_answer(
    admin: Browser, visitor: TestClient
) -> None:
    """Unknown, revoked, expired, used up, or gone with its project."""
    project = _full(admin)
    paths = {
        name: _share(admin, project, name=name, max_downloads=1)
        for name in ("revoked", "expired", "used")
    }
    listed = admin.send("GET", f"/projects/{project['id']}/shares").json()
    ids = {share["name"]: share["id"] for share in listed}
    file = _data(visitor, paths["used"]).json()["files"][0]["id"]
    assert visitor.get(f"{paths['used']}/files/{file}").status_code == 200
    admin.send("DELETE", f"/projects/{project['id']}/shares/{ids['revoked']}")
    with open_database() as db:
        expired = db.query(Share).filter(Share.name == "expired").one()
        expired.expires_at = utc_now() - timedelta(seconds=1)
        db.commit()
    answers = [
        (answer.status_code, answer.json())
        for path in (*paths.values(), "/s/unknown")
        for answer in (
            _data(visitor, path),
            visitor.get(f"{path}/files/{file}"),
            visitor.get(f"{path}/all"),
            visitor.post(f"{path}/unlock", json={"password": "x"}),
        )
    ]
    assert len({json.dumps(answer) for answer in answers}) == 1, answers
    assert answers[0][0] == 404
    works = [share["works"] for share in admin.send("GET", "/shares").json()]
    assert works == [False, False]

    path = _share(admin, project)
    admin.send("DELETE", f"/projects/{project['id']}")
    assert _data(visitor, path).status_code == 404


def test_the_page_answers_like_the_link(web_client: TestClient) -> None:
    """200 for a link that works, 404 for the others, and always the same page."""
    owner = Browser(web_client.app)
    code = get_settings().setup_code_path.read_text(encoding="ascii")
    owner.send("POST", "/setup", {"code": code, "username": "owner", "password": PASSWORD})
    project = new_project(owner)
    add_version(owner, project)
    path = _share(owner, project)
    stranger = TestClient(web_client.app)
    works, unknown = stranger.get(path), stranger.get("/s/unknown")
    assert (works.status_code, unknown.status_code) == (200, 404)
    assert works.text == unknown.text


def test_a_password_protects_a_link(admin: Browser, visitor: TestClient) -> None:
    """Everything of it, and guesses are limited."""
    project = _full(admin)
    path = _share(admin, project, password=PASSWORD)
    refused = _data(visitor, path)
    assert (refused.status_code, refused.json()["code"]) == (401, "password_required")
    assert "Desk lamp" not in refused.text
    wrong = visitor.post(f"{path}/unlock", json={"password": "nope"})
    assert (wrong.status_code, wrong.json()["code"]) == (403, "wrong_password")
    key = visitor.post(f"{path}/unlock", json={"password": PASSWORD}).json()["key"]
    file, own = (_data(visitor, path, key=key).json()["files"][0][one] for one in ("id", "key"))
    assert visitor.get(f"{path}/files/{file}").status_code == 401
    assert visitor.get(f"{path}/files/{file}", params={"key": own}).status_code == 200
    # A key of another link, a later date, or nonsense.
    until, _, proof = key.partition(".")
    other = _share(admin, project, password=PASSWORD)
    for bad in (f"{int(until) + 1}.{proof}", f"1.{proof}", "x", "."):
        assert _data(visitor, path, key=bad).status_code == 401
    assert _data(visitor, other, key=key).status_code == 401
    codes = [
        visitor.post(f"{path}/unlock", json={"password": "nope"}).status_code for _ in range(6)
    ]
    assert codes[-1] == 429


def test_the_history_of_a_browser_does_not_open_a_link(admin: Browser, visitor: TestClient) -> None:
    """The address of a photo stays there. It gives this photo for a while, and nothing else."""
    path = _share(admin, _full(admin), password=PASSWORD)
    key = visitor.post(f"{path}/unlock", json={"password": PASSWORD}).json()["key"]
    # The one that opens everything is in no address, and is refused there.
    assert visitor.get(f"{path}/data", params={"key": key}).status_code == 401
    view = _data(visitor, path, key=key).json()
    items = {
        f"files/{view['files'][0]['id']}": view["files"][0]["key"],
        f"files/{view['files'][1]['id']}": view["files"][1]["key"],
        f"photo/{view['photos'][0]['id']}": view["photos"][0]["key"],
        "all": view["key"],
    }
    for asked, only in items.items():
        for item, own in items.items():
            answer = visitor.get(f"{path}/{asked}", params={"key": own})
            assert answer.status_code == (200 if asked == item else 401)
        assert visitor.get(f"{path}/{asked}", params={"key": key}).status_code == 401
        assert _data(visitor, path, key=only).status_code == 401
    # Without a password, nothing asks for a key.
    open_to_all = _data(visitor, _share(admin, _full(admin))).json()
    assert {one["key"] for one in (open_to_all, *open_to_all["files"])} == {None}


def test_a_link_to_one_version_shows_nothing_else(admin: Browser, visitor: TestClient) -> None:
    """Not even the name of the project."""
    project = _full(admin)
    file = project["files"][0]
    version = {"file_id": file["id"], "number": 1}
    path = _share(admin, project, version=version)
    shown = _data(visitor, path)
    assert "Desk lamp" not in shown.text
    assert shown.json()["title"] == "bracket.stl"
    assert [shown.json()[kind] for kind in ("notes", "photos", "links")] == [[], [], []]
    given = visitor.get(f"{path}/files/{shown.json()['files'][0]['id']}")
    assert given.content == CUBE.replace(b" cube", b"")
    assert "desk-lamp" not in visitor.get(f"{path}/all").headers["Content-Disposition"]
    # In the trash, it is not public any more. Out of it, the link works again.
    admin.send("DELETE", f"/projects/{project['id']}/files/{file['id']}/versions/1")
    assert _data(visitor, path).status_code == 404
    entry = admin.send("GET", "/trash").json()[0]
    admin.send("POST", f"/trash/{entry['id']}/restore")
    assert _data(visitor, path).status_code == 200
    unknown = {"version": {"file_id": file["id"], "number": 9}}
    answer = admin.send("POST", f"/projects/{project['id']}/shares", unknown)
    assert answer.status_code == 404


def test_notes_and_photos_can_stay_private(admin: Browser, visitor: TestClient) -> None:
    """Only the files are then shown."""
    path = _share(admin, _full(admin), extras=False)
    shown = _data(visitor, path).json()
    assert [shown[kind] for kind in ("notes", "photos", "links")] == [[], [], []]
    assert len(shown["files"]) == 2


def test_no_answer_tells_when_a_file_was_added(admin: Browser, visitor: TestClient) -> None:
    """The dates of files say when someone is at home. A download still goes on where it stopped."""
    path = _share(admin, _full(admin))
    view = _data(visitor, path).json()
    file, photo = view["files"][0]["id"], view["photos"][0]["id"]
    asked = (f"files/{file}", f"photo/{photo}", f"photo/{photo}?small=true")
    answers = [visitor.get(f"{path}/{one}") for one in asked]
    dates = {answer.headers["last-modified"] for answer in answers}
    assert dates == {"Tue, 01 Jan 1980 00:00:00 GMT"}
    first = answers[0]
    known = {"Range": "bytes=5-", "If-Range": first.headers["etag"]}
    rest = visitor.get(f"{path}/files/{file}", headers=known)
    assert (rest.status_code, rest.content) == (206, first.content[5:])
    # The tag that Starlette makes is one that anyone can make again, for each second of a year.
    for one in get_settings().pictures_dir.rglob("public-*"):
        usual = FileResponse(one, stat_result=one.stat()).headers["etag"]
        assert usual not in {answer.headers["etag"] for answer in answers}


def test_visitors_get_the_light_copy_of_a_large_object(admin: Browser, visitor: TestClient) -> None:
    """A phone on a mobile network has no use for 50 MB. It is not a download."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    admin.http.put(
        f"/api/v1/projects/{project['id']}/files/{file['id']}/versions/1/light",
        content=light(),
        headers={"Content-Type": "application/octet-stream"},
    )
    path = _share(admin, project, password=PASSWORD, max_downloads=1)
    key = visitor.post(f"{path}/unlock", json={"password": PASSWORD}).json()["key"]
    (shown,) = _data(visitor, path, key=key).json()["files"]
    assert shown["light"] == [0]
    copy = f"{path}/light/{shown['id']}"
    assert visitor.get(copy).status_code == 401
    for _ in range(2):
        given = visitor.get(copy, params={"key": shown["key"]})
        assert (given.status_code, given.headers["cache-control"]) == (200, "no-store")
    assert visitor.get(copy, params={"key": shown["key"], "plate": 3}).status_code == 404
    assert _data(visitor, path, key=key).status_code == 200


def test_downloads_are_counted_once(admin: Browser, visitor: TestClient) -> None:
    """Looking at an object is not a download, nor is the rest of one that was cut."""
    project = _full(admin)
    path = _share(admin, project)
    file = f"{path}/files/{_data(visitor, path).json()['files'][0]['id']}"
    visitor.get(f"{file}?view=1")
    asked = visitor.get(f"{path}/all?view=1")
    assert (asked.status_code, asked.content) == (204, b"")
    visitor.get(file, headers={"Range": "bytes=0-"})
    visitor.get(file, headers={"Range": "bytes=10-"})
    visitor.get(f"{path}/all")
    (share,) = admin.send("GET", f"/projects/{project['id']}/shares").json()
    assert share["downloads"] == 2


def test_an_archive_is_whole_or_is_not(admin: Browser, visitor: TestClient) -> None:
    """The page asks first: a phone would keep the error as if it were the archive."""
    project = _full(admin)
    path = _share(admin, project)
    next(folder(project).rglob("v002_bracket.stl")).unlink()
    for query in ("?view=1", ""):
        answer = visitor.get(f"{path}/all{query}")
        assert (answer.status_code, answer.json()["code"]) == (404, "file_missing")
    (share,) = admin.send("GET", f"/projects/{project['id']}/shares").json()
    assert share["downloads"] == 0


def test_only_owners_share(admin: Browser, invite: Callable[..., Browser]) -> None:
    """An editor works on the project, but does not decide who sees it."""
    alice, bob = invite("alice"), invite("bob")
    project = new_project(alice)
    member = {"username": "bob", "role": "editor"}
    alice.send("PUT", f"/projects/{project['id']}/members", member)
    path = f"/projects/{project['id']}/shares"
    assert bob.send("POST", path, {}).status_code == 403
    assert bob.send("GET", path).status_code == 403
    _share(alice, project)
    assert [len(who.send("GET", "/shares").json()) for who in (admin, alice, bob)] == [1, 1, 0]
    share = alice.send("GET", "/shares").json()[0]
    other = new_project(alice, "Vase")
    wrong = f"/projects/{other['id']}/shares/{share['id']}"
    assert alice.send("DELETE", wrong).status_code == 404
    # What someone shared ends with their account.
    alice.send("POST", "/me/delete", {"password": PASSWORD})
    assert admin.send("GET", "/shares").json() == []


def test_an_account_can_read_which_links_it_created(admin: Browser) -> None:
    """What the instance knows about someone is theirs to read, but no address comes back."""
    path = _share(admin, new_project(admin), name="For Paul")
    export = admin.send("GET", "/me/export")
    assert [(one["project"], one["name"]) for one in export.json()["shares"]] == [
        ("Desk lamp", "For Paul")
    ]
    assert path.removeprefix("/s/") not in export.text


def test_a_file_that_cannot_be_cleaned_is_not_given(admin: Browser, visitor: TestClient) -> None:
    """Rather nothing than the original."""
    project = new_project(admin)
    broken = personal_project().replace(b"PK\x03\x04", b"PK\x03\x05", 1)
    add_version(admin, project, "broken.3mf", broken)
    path = _share(admin, project)
    file = _data(visitor, path).json()["files"][0]["id"]
    for rest in (f"files/{file}", "all", f"picture/{file}", f"photo/{file}"):
        assert visitor.get(f"{path}/{rest}").status_code == 404, rest


def test_visitors_cannot_take_every_place_of_the_server(
    admin: Browser, visitor: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A copy can take minutes. Others are told to come back, and what is ready is still given."""
    project = new_project(admin)
    add_version(admin, project, "ready.stl")
    add_version(admin, project, "later.stl", TALLER)
    path = _share(admin, project)
    ids = {one["name"]: one["id"] for one in _data(visitor, path).json()["files"]}
    ready, later = ids["ready.stl"], ids["later.stl"]
    assert visitor.get(f"{path}/files/{ready}").status_code == 200
    places = BoundedSemaphore(1)
    monkeypatch.setattr(shares, "_places", places)
    with places:
        refused = visitor.get(f"{path}/files/{later}")
        assert (refused.status_code, refused.headers["Retry-After"]) == (429, "30")
        assert visitor.get(f"{path}/files/{ready}").status_code == 200
    assert visitor.get(f"{path}/files/{later}").status_code == 200
    # A failure gives its place back too.
    monkeypatch.setattr(shares.isolated, "run", lambda *_a, **_k: 1 / 0)
    add_version(admin, project, "later.stl")
    for _ in range(2):
        assert visitor.get(f"{path}/files/{later}").status_code == 500


def test_a_file_that_cannot_be_cleaned_does_not_keep_the_others_waiting(
    admin: Browser, visitor: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It takes as long to fail again: once is enough, for an hour."""
    project = new_project(admin)
    add_version(admin, project, "trap.stl")
    add_version(admin, project, "good.stl", TALLER)
    path = _share(admin, project)
    ids = {one["name"]: one["id"] for one in _data(visitor, path).json()["files"]}
    tries = 0

    def fail(*_all: object, **_named: object) -> bytes:
        nonlocal tries
        tries += 1
        raise isolated.Failed

    with monkeypatch.context() as patched:
        patched.setattr(shares.isolated, "run", fail)
        for _ in range(3):
            answer = visitor.get(f"{path}/files/{ids['trap.stl']}")
            assert (answer.status_code, answer.json()["code"]) == (404, "file_missing")
        assert tries == 1
        patched.setattr(shares, "_NOT_AGAIN", 0)
        assert visitor.get(f"{path}/files/{ids['trap.stl']}").status_code == 404
        assert tries == 2
        # Only so many are remembered.
        patched.setattr(shares, "_MOST_FAILURES", 1)
        assert visitor.get(f"{path}/files/{ids['good.stl']}").status_code == 404
        assert len(shares._failures) == 1
    shares._failures.clear()
    # Those who wait for one file leave some places to the others.
    with open_database() as db:
        trap = db.scalars(select(FileVersion.id).order_by(FileVersion.id)).first()
    assert trap
    monkeypatch.setitem(shares._waiting, trap, 3)
    assert visitor.get(f"{path}/files/{ids['trap.stl']}").status_code == 429
    assert visitor.get(f"{path}/files/{ids['good.stl']}").status_code == 200


def test_a_disk_that_fails_says_nothing_of_a_file(
    admin: Browser, visitor: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It can be given once the disk is back."""
    project = new_project(admin)
    add_version(admin, project)
    path = _share(admin, project)
    file = _data(visitor, path).json()["files"][0]["id"]
    place = folder(project) / "bracket.stl"

    def fail(*_all: object, **_named: object) -> bytes:
        place.rename(place.with_name("away"))
        raise isolated.Failed

    with monkeypatch.context() as patched:
        patched.setattr(shares.isolated, "run", fail)
        assert visitor.get(f"{path}/files/{file}").status_code == 503
    place.with_name("away").rename(place)
    assert visitor.get(f"{path}/files/{file}").status_code == 200


def test_copies_do_not_stay_forever(admin: Browser, visitor: TestClient) -> None:
    """They are made again when they are needed."""
    project = new_project(admin)
    add_version(admin, project)
    path = _share(admin, project)
    file = _data(visitor, path).json()["files"][0]["id"]
    visitor.get(f"{path}/files/{file}")
    (copy,) = pictures.all_public()
    os.utime(copy, (0, 0))
    with open_database() as db:
        upkeep.run(db)
    assert pictures.all_public() == []
    assert visitor.get(f"{path}/files/{file}").status_code == 200


def test_a_file_that_a_link_does_not_show(admin: Browser, visitor: TestClient) -> None:
    """The name of another file, or of none, gives the same answer as a link that is over."""
    path = _share(admin, _full(admin))
    assert visitor.get(f"{path}/files/nothing").status_code == 404
