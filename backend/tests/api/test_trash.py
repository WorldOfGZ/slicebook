"""What was deleted can come back, for a while."""

import uuid
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from conftest import PASSWORD, Browser
from library import (
    CUBE,
    TALLER,
    add_version,
    denied,
    folder,
    manifest,
    new_project,
    picture,
    refused,
    reload,
    sha256,
    upload,
)
from sqlalchemy import select

from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.core.errors import AppError
from slicebook.models import Project, TrashEntry, User
from slicebook.models.base import utc_now
from slicebook.services import changes, trash, upkeep
from slicebook.storage import library


def _trash(browser: Browser) -> list[dict[str, Any]]:
    return browser.send("GET", "/trash").json()


def _restore(browser: Browser, position: int = 0) -> None:
    entry = _trash(browser)[position]
    answer = browser.send("POST", f"/trash/{entry['id']}/restore")
    assert answer.status_code == 200, answer.text


def _kept() -> list[str]:
    """The files that wait in the trash."""
    root = get_settings().library_dir / ".trash"
    return sorted(path.name for path in root.rglob("*") if path.is_file())


def _full(browser: Browser) -> dict[str, Any]:
    """A project with something of each kind."""
    project = new_project(browser, description="On the desk")
    path = f"/projects/{project['id']}"
    add_version(browser, project, comment="First")
    add_version(browser, project, content=TALLER)
    note = browser.send("POST", f"{path}/notes", {"title": "Assembly", "content": "Tape it"}).json()
    fixed = {"title": "Assembly", "content": "Glue it", "revision": 1}
    browser.send("PUT", f"{path}/notes/{note['id']}", fixed)
    browser.send("POST", f"{path}/hardware", {"name": "M3 screw", "quantity": 8, "price": 0.05})
    body = {"upload_id": upload(browser, project, picture()), "caption": "Front"}
    browser.send("POST", f"{path}/photos", body)
    browser.send("POST", f"{path}/links", {"title": "Model", "url": "https://example.com"})
    return reload(browser, project)


def _same(before: dict[str, Any], after: dict[str, Any]) -> None:
    ignored = {"updated_at"}
    assert {k: v for k, v in after.items() if k not in ignored} == {
        k: v for k, v in before.items() if k not in ignored
    }


def test_a_project_comes_back_as_it_was(admin: Browser) -> None:
    """With its files, its history and its people."""
    before = _full(admin)
    photo = (folder(before) / "_attachments" / "photo.jpg").stat().st_size
    admin.send("DELETE", f"/projects/{before['id']}")
    assert not folder(before).exists()
    (entry,) = _trash(admin)
    assert (entry["kind"], entry["title"], entry["project"]) == ("project", "Desk lamp", None)
    assert (entry["size"], entry["deleted_by"]) == (len(CUBE) + len(TALLER) + photo, "owner")
    assert _kept() == ["photo.jpg", "v001_bracket.stl", "v002_bracket.stl"]

    _restore(admin)
    _same(before, reload(admin, before))
    stored = folder(before) / "bracket.stl" / "v001_bracket.stl"
    assert sha256(stored.read_bytes()) == before["files"][0]["versions"][0]["sha256"]
    assert (folder(before) / "_notes" / "assembly.md").read_text(encoding="utf-8") == "Glue it"
    assert manifest(before)["links"][0]["title"] == "Model"
    assert (_trash(admin), _kept()) == ([], [])


def test_each_item_comes_back(admin: Browser) -> None:
    """In the order it had."""
    before = _full(admin)
    path = f"/projects/{before['id']}"
    for item in (
        f"files/{before['files'][0]['id']}/versions/1",
        f"files/{before['files'][0]['id']}",
        f"notes/{before['notes'][0]['id']}",
        f"photos/{before['photos'][0]['id']}",
        f"links/{before['links'][0]['id']}",
    ):
        assert admin.send("DELETE", f"{path}/{item}").status_code == 204
    empty = reload(admin, before)
    assert [empty[kind] for kind in ("files", "notes", "photos", "links")] == [[], [], [], []]
    assert [path.name for path in folder(before).iterdir()] == ["_slicebook.json"]
    kinds = [(entry["kind"], entry["title"], entry["project"]) for entry in _trash(admin)]
    assert kinds == [
        ("link", "Model", "Desk lamp"),
        ("photo", "Front", "Desk lamp"),
        ("note", "Assembly", "Desk lamp"),
        ("file", "bracket.stl", "Desk lamp"),
        ("version", "bracket.stl, v1", "Desk lamp"),
    ]
    # The version first: its file is made again, and gets the rest afterwards.
    for position in (4, 3, 2, 1, 0):
        _restore(admin, position)
    _same(before, reload(admin, before))
    assert manifest(before)["files"][0]["versions"][0]["number"] == 1
    assert (folder(before) / "_attachments" / "photo.jpg").exists()
    log = admin.send("GET", "/activity").json()
    assert (log[0]["action"], log[0]["detail"]) == ("item_restored", "Desk lamp: Model")


def test_what_took_the_name_keeps_it(admin: Browser) -> None:
    """The one that comes back gets a number."""
    project = _full(admin)
    path = f"/projects/{project['id']}"
    admin.send("DELETE", f"{path}/files/{project['files'][0]['id']}")
    admin.send("DELETE", f"{path}/photos/{project['photos'][0]['id']}")
    admin.send("DELETE", f"{path}/notes/{project['notes'][0]['id']}")
    add_version(admin, project, content=TALLER)
    admin.send("POST", f"{path}/photos", {"upload_id": upload(admin, project, picture())})
    admin.send("POST", f"{path}/notes", {"title": "Assembly", "content": "Screw it"})
    for _ in range(3):
        _restore(admin)
    after = reload(admin, project)
    assert sorted(file["name"] for file in after["files"]) == ["bracket-2.stl", "bracket.stl"]
    back = next(file for file in after["files"] if file["name"] == "bracket-2.stl")
    content = f"{path}/files/{back['id']}/versions/1/content"
    assert admin.send_raw(content).content == CUBE
    assert len(list((folder(project) / "_attachments").iterdir())) == 2
    notes = {file.name for file in (folder(project) / "_notes").iterdir()}
    assert notes == {"assembly.md", "assembly-2.md"}

    admin.send("DELETE", path)
    new_project(admin)
    _restore(admin)
    assert reload(admin, project)["folder"] == "desk-lamp-2"


def test_erasing_is_for_good(admin: Browser) -> None:
    """One thing, or everything. What was deleted before its project goes with it."""
    project = _full(admin)
    path = f"/projects/{project['id']}"
    admin.send("DELETE", f"{path}/files/{project['files'][0]['id']}")
    entry = _trash(admin)[0]
    assert admin.send("DELETE", f"/trash/{entry['id']}").status_code == 204
    assert admin.send("DELETE", f"/trash/{entry['id']}").status_code == 404
    assert admin.send("POST", f"/trash/{entry['id']}/restore").status_code == 404
    assert _kept() == []

    admin.send("DELETE", f"{path}/photos/{project['photos'][0]['id']}")
    admin.send("DELETE", path)
    assert [entry["kind"] for entry in _trash(admin)] == ["project"]
    assert admin.send("DELETE", "/trash").status_code == 204
    assert (_trash(admin), _kept()) == ([], [])
    with open_database() as db:
        assert db.query(TrashEntry).count() == 0
    assert list((get_settings().library_dir / ".trash").iterdir()) == []


def test_the_trash_empties_itself(admin: Browser) -> None:
    """After the time chosen in the settings."""
    project = _full(admin)
    admin.send("DELETE", f"/projects/{project['id']}/files/{project['files'][0]['id']}")
    settings = admin.send("GET", "/settings").json()["settings"]
    admin.send("PUT", "/settings", {**settings, "trash_days": 7})
    with open_database() as db:
        (entry,) = db.query(TrashEntry)
        entry.created_at = utc_now() - timedelta(days=6)
        db.commit()
        upkeep.run(db)
        assert len(_kept()) == 2
        entry.created_at = utc_now() - timedelta(days=8)
        db.commit()
        upkeep.run(db)
    assert (_trash(admin), _kept()) == ([], [])


def test_people_only_see_what_they_could_delete(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """Editors bring items back, owners the project itself."""
    alice, bob, eve = invite("alice"), invite("bob"), invite("eve")
    project = _full(alice)
    path = f"/projects/{project['id']}"
    alice.send("PUT", f"{path}/members", {"username": "bob", "role": "editor"})
    alice.send("PUT", f"{path}/members", {"username": "eve", "role": "viewer"})
    alice.send("DELETE", f"{path}/notes/{project['notes'][0]['id']}")
    assert [len(_trash(who)) for who in (admin, alice, bob, eve)] == [1, 1, 1, 0]
    entry = _trash(alice)[0]["id"]
    assert eve.send("POST", f"/trash/{entry}/restore").status_code == 404
    assert eve.send("DELETE", f"/trash/{entry}").status_code == 404
    assert bob.send("POST", f"/trash/{entry}/restore").json() == {"project_id": project["id"]}

    alice.send("DELETE", path)
    assert [len(_trash(who)) for who in (admin, alice, bob, eve)] == [1, 1, 0, 0]
    # Whoever left in the meantime does not come back with the project.
    bob.send("POST", "/me/delete", {"password": PASSWORD})
    _restore(alice)
    members = [member["username"] for member in reload(alice, project)["members"]]
    assert members == ["alice", "eve"]


def test_a_failing_disk_deletes_nothing(admin: Browser, monkeypatch: pytest.MonkeyPatch) -> None:
    """Half of the files had already moved: they go back."""
    before = _full(admin)
    path = f"/projects/{before['id']}"
    rename, moved = Path.rename, 0

    def fail_second(self: Path, target: Path) -> Path:
        nonlocal moved
        moved += 1
        if moved == 2:
            raise PermissionError(13, "in use")
        return rename(self, target)

    monkeypatch.setattr(Path, "rename", fail_second)
    for target in (path, f"{path}/files/{before['files'][0]['id']}"):
        moved = 0
        assert admin.send("DELETE", target).json()["code"] == "library_unavailable"
        _same(before, reload(admin, before))
        assert (_trash(admin), _kept()) == ([], [])
    moved = 2
    admin.send("DELETE", path)
    moved = 0
    entry = _trash(admin)[0]["id"]
    answer = admin.send("POST", f"/trash/{entry}/restore")
    assert answer.json()["code"] == "library_unavailable"
    assert len(_kept()) == 3
    assert admin.send("POST", f"/trash/{entry}/restore").status_code == 200
    _same(before, reload(admin, before))


def test_a_file_that_is_refused_is_not_one_that_is_gone(admin: Browser) -> None:
    """It would stay in the project, while the trash says that it has it."""
    before = _full(admin)
    file = before["files"][0]
    with refused("v002_bracket.stl"):
        answer = admin.send("DELETE", f"/projects/{before['id']}/files/{file['id']}")
    assert answer.json()["code"] == "library_unavailable"
    _same(before, reload(admin, before))
    assert _trash(admin) == []


def test_a_file_that_is_denied_follows_the_others(admin: Browser) -> None:
    """It would stay in the project once deleted, and on the disk once erased."""
    before = _full(admin)
    file = before["files"][0]
    with denied("v002_bracket.stl"):
        admin.send("DELETE", f"/projects/{before['id']}/files/{file['id']}")
    assert not (folder(before) / "bracket.stl").exists()
    assert _kept() == ["v001_bracket.stl", "v002_bracket.stl"]
    with denied("v002_bracket.stl"):
        assert admin.send("DELETE", "/trash").status_code == 204
    assert _kept() == []


def test_a_sudden_stop_is_repaired(admin: Browser, monkeypatch: pytest.MonkeyPatch) -> None:
    """The entry was written, and the files had not moved."""
    before = _full(admin)
    project_id = uuid.UUID(before["id"])

    def stop(*_parts: object) -> None:
        raise KeyboardInterrupt

    with open_database() as db:
        owner = db.get_one(Project, project_id).members[0].user
        with monkeypatch.context() as broken:
            broken.setattr(library, "move_file", stop)
            with pytest.raises(KeyboardInterrupt), changes.alone(db, project_id) as project:
                trash.put_project(db, project, owner)
        db.rollback()
        assert _trash(admin) == [], "not offered before its files are there"

        def away(*_parts: object) -> None:
            raise AppError(library.ErrorCode.LIBRARY_UNAVAILABLE, "away", 503)

        with monkeypatch.context() as broken:
            broken.setattr(library, "move_file", away)
            upkeep.run(db)
        assert reload(admin, before)["title"] == "Desk lamp"
        upkeep.run(db)
    assert admin.send("GET", f"/projects/{before['id']}").status_code == 404
    _restore(admin)
    _same(before, reload(admin, before))


def test_two_people_act_on_the_same_thing(admin: Browser) -> None:
    """The second one is told that it is gone, and nothing breaks."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    admin.send("DELETE", f"/projects/{project['id']}/files/{file['id']}")
    with open_database() as db:
        user = db.scalars(select(User)).one()
        entry = db.scalars(select(TrashEntry)).one()
        entry_id, project_id = entry.id, entry.project_id
        db.rollback()
        assert admin.send("DELETE", f"/trash/{entry_id}").status_code == 204
        trash._erase(db, entry_id, project_id)
        with pytest.raises(AppError):
            trash._still_there(db, entry_id)
        trash.empty(db, user)
    assert admin.send("GET", "/trash").json() == []
