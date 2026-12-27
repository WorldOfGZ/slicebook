"""What an account may ask for: everything the instance knows about it (docs/PRIVACY.md)."""

from collections.abc import Callable
from typing import Any

from conftest import Browser
from library import CUBE, TALLER, add_version, new_project, picture, reload, upload

from slicebook.models import Base
from slicebook.services.contributions import Kind

# Where the export tells what each table knows about someone. A new table makes the test below fail
# until someone thinks of it.
_TOLD: dict[str, str] = {
    "users": "account",
    "sessions": "sessions",
    "api_tokens": "tokens",
    "project_members": "projects",
    "shares": "shares",
    "waiting_files": "waiting",
    "audit_log": "activity",
    **{
        name: "contributions"
        for name in (
            "account_links",
            "article_categories",
            "articles",
            "file_versions",
            "files",
            "hardware",
            "notes",
            "photos",
            "planned_prints",
            "printers",
            "prints",
            "project_links",
            "projects",
            "settings",
            "trash",
            "uploads",
        )
    },
}
# Nobody is written in them: what a printer says it printed, the settings of an integration, the
# text that a note had before, and what is ticked on the sheet of a project.
_ABOUT_NOBODY = {"integrations", "offers", "old_notes", "sheets"}


def _export(browser: Browser) -> dict[str, Any]:
    answer = browser.send("GET", "/me/export")
    assert answer.status_code == 200, answer.text
    return answer.json()


def _made(export: dict[str, Any]) -> list[tuple[str, str | None, str, str, bool]]:
    return [
        (one["kind"], one["project"], one["name"], one["text"], one["in_trash"])
        for one in export["contributions"]
    ]


def _id(admin: Browser, username: str) -> str:
    (found,) = [one for one in admin.send("GET", "/users").json() if one["username"] == username]
    return found["id"]


def test_the_export_knows_every_table(admin: Browser) -> None:
    """Whoever adds one says where the export tells it, or that it is about nobody."""
    assert Base.metadata.tables.keys() == _TOLD.keys() | _ABOUT_NOBODY
    assert set(_TOLD.values()) <= _export(admin).keys()


def _work(person: Browser, project: dict[str, Any]) -> None:
    """Everything that someone can add to a project."""
    path = f"/projects/{project['id']}"
    file = add_version(person, project, comment="A first try").json()
    add_version(person, project, content=TALLER, comment="Taller")
    person.send("POST", f"{path}/notes", {"title": "Assembly", "content": "Glue it"})
    body = {"upload_id": upload(person, project, picture()), "caption": "Front"}
    person.send("POST", f"{path}/photos", body)
    person.send("POST", f"{path}/links", {"title": "Model", "url": "https://example.com"})
    version = {"file_id": file["id"], "number": 1}
    body = {"result": "success", "version": version, "notes": "Hot"}
    assert person.send("POST", f"{path}/prints", body).status_code == 201
    person.send("POST", f"{path}/hardware", {"name": "Screw", "quantity": 4})
    body = {"version": version, "copies": 1}
    assert person.send("POST", f"{path}/planned", body).status_code == 201
    person.send("POST", f"{path}/uploads", {"size": 10})


def test_the_export_tells_everything_that_someone_made(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """With what they wrote, whether it is in a project or in the trash."""
    alice = invite("alice")
    invite("bob")
    # Every account sees them, whatever becomes of the projects.
    bearing = {"name": "Bearing 608", "category": "Bearings", "shape": "bearing"}
    assert alice.send("POST", "/articles", bearing).status_code == 201
    project = new_project(alice, description="On the desk")
    path = f"/projects/{project['id']}"
    _work(alice, project)
    alice.send("PUT", f"{path}/members", {"username": "bob", "role": "viewer"})
    kept = [
        ("project", "Desk lamp", "Desk lamp", "On the desk", False),
        ("access", "Desk lamp", "", "", False),
        ("file", "Desk lamp", "bracket.stl", "", False),
        ("version", "Desk lamp", "bracket.stl, v1", "A first try", False),
        ("version", "Desk lamp", "bracket.stl, v2", "Taller", False),
        ("note", "Desk lamp", "Assembly", "Glue it", False),
        ("photo", "Desk lamp", "", "Front", False),
        ("link", "Desk lamp", "Model", "https://example.com", False),
        ("print", "Desk lamp", "bracket.stl", "Hot", False),
        ("hardware", "Desk lamp", "Screw", "", False),
        ("planned", "Desk lamp", "bracket.stl, v1", "", False),
        ("upload", None, "", "", False),
        ("access", "Desk lamp", "", "", False),
        ("article", None, "Screw", "", False),
        ("article", None, "Bearing 608", "", False),
        ("category", None, "Bearings", "", False),
    ]
    export = _export(alice)
    assert sorted(_made(export), key=str) == sorted(kept, key=str)
    dates = [one["created_at"] for one in export["contributions"]]
    assert dates == sorted(dates)

    # A version, then its file, then the whole project.
    file = reload(alice, project)["files"][0]
    alice.send("DELETE", f"{path}/files/{file['id']}/versions/2")
    made = _made(_export(alice))
    assert ("version", "Desk lamp", "bracket.stl, v2", "Taller", True) in made
    assert ("deletion", "Desk lamp", "bracket.stl, v2", "", True) in made
    assert ("file", "Desk lamp", "bracket.stl", "", False) in made
    alice.send("DELETE", f"{path}/files/{file['id']}")
    assert ("file", "Desk lamp", "bracket.stl", "", True) in _made(_export(alice))
    alice.send("DELETE", path)
    deleted = _made(_export(alice))
    for kind, *words, _in_trash in kept:
        # What waits to be printed, and an upload that is not complete, go with their file.
        if kind in {"article", "category"}:
            assert (kind, *words, False) in deleted
        elif kind not in {"planned", "upload", "file", "version"}:
            assert (kind, *words, True) in deleted, kind


def test_what_is_told_of_the_instance_is_only_when(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """An invitation or a printer says nothing about who added it, but for its date."""
    invite("alice")
    admin.send("POST", "/links", {"role": "member"})
    settings = admin.send("GET", "/settings").json()["settings"]
    admin.send("PUT", "/settings", {**settings, "trash_days": 12})
    admin.send("POST", "/printers", {"name": "Voron", "integration": None})
    export = _export(admin)
    assert sorted(_made(export)) == [
        (kind, None, "", "", False) for kind in ("account", "invitation", "printer", "setting")
    ]


def test_every_kind_is_tested() -> None:
    """The three tests above go through all of them."""
    assert {kind.value for kind in Kind} == {
        *("project", "access", "file", "version", "note", "photo", "link", "print", "hardware"),
        *("planned", "upload", "deletion", "account", "invitation", "printer", "setting"),
        *("article", "category"),
    }


def test_a_project_that_someone_left_keeps_its_words(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """Others may have changed them since. What was done, and when, is still told."""
    alice = invite("alice")
    project = new_project(admin, "Private plans")
    path = f"/projects/{project['id']}"
    admin.send("PUT", f"{path}/members", {"username": "alice", "role": "editor"})
    _work(alice, project)
    file = reload(alice, project)["files"][0]
    alice.send("DELETE", f"{path}/files/{file['id']}")
    assert "Private plans" in str(_export(alice))
    admin.send("DELETE", f"{path}/members/{_id(admin, 'alice')}")
    export = _export(alice)
    assert export["contributions"]
    # Every account sees the articles.
    assert {(one["project"], one["name"], one["text"]) for one in export["contributions"]} == {
        (None, "", ""),
        (None, "Screw", ""),
    }
    assert "Private plans" not in str(export["contributions"])


def test_the_export_names_nobody_else(
    admin: Browser, invite: Callable[..., Browser], browser: Callable[..., Browser]
) -> None:
    """What was done to an account is about it. Who did it, and from where, is about them."""
    alice = invite("alice")
    chief = browser(client=("203.0.113.77", 1234))
    chief.sign_in("owner")
    chief.send("POST", "/me/confirm", {"password": "correct horse battery"})
    changed = chief.send("PATCH", f"/users/{_id(admin, 'alice')}", {"role": "viewer"})
    assert changed.status_code == 200, changed.text
    alice.send("POST", "/me/tokens", {"name": "script"})
    export = _export(alice)
    told = {one["action"]: one for one in export["activity"]}
    changed = told["role_changed"]
    assert (changed["actor"], changed["address"]) == (None, None)
    assert (changed["target"], changed["detail"]) == ("alice", "viewer")
    assert told["token_created"]["actor"] == "alice"
    assert "owner" not in str(export["activity"])
    assert "203.0.113.77" not in str(export)
    # And the other way round: who did it is not told to whom.
    mine = [one for one in _export(chief)["activity"] if one["action"] == "role_changed"]
    assert [(one["actor"], one["target"], one["address"]) for one in mine] == [
        ("owner", None, "203.0.113.77")
    ]


def test_an_administrator_answers_for_who_cannot_get_in(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """A disabled account has rights too. The others do it themselves, and nobody does it unseen."""
    alice = invite("alice")
    project = new_project(alice)
    add_version(alice, project, comment="A first try")
    sent = alice.send("POST", "/waiting/uploads", {"size": len(CUBE)}).json()["id"]
    alice.http.put(
        f"/api/v1/waiting/uploads/{sent}",
        params={"offset": 0},
        content=CUBE,
        headers={"Content-Type": "application/octet-stream"},
    )
    body = {"upload_id": sent, "name": "Private name.stl"}
    assert alice.send("POST", "/waiting", body).status_code == 201
    assert [one["name"] for one in _export(alice)["waiting"]] == ["Private name.stl"]

    path = f"/users/{_id(admin, 'alice')}"
    refused = admin.send("POST", f"{path}/export")
    assert (refused.status_code, refused.json()["code"]) == (403, "forbidden")
    admin.send("PATCH", path, {"active": False})
    answer = admin.send("POST", f"{path}/export")
    assert answer.status_code == 200, answer.text
    export = answer.json()
    assert export["account"]["username"] == "alice"
    assert ("version", "Desk lamp", "bracket.stl, v1", "A first try", False) in _made(export)
    assert [(one["name"], one["size"]) for one in export["waiting"]] == [("", len(CUBE))]
    assert export["activity"][-1]["action"] == "account_exported"
    last = admin.send("GET", "/activity").json()[0]
    assert (last["action"], last["actor"], last["target"]) == ("account_exported", "owner", "alice")
    assert alice.send("POST", f"{path}/export").status_code == 401
    assert invite("bob").send("POST", f"{path}/export").status_code == 403
