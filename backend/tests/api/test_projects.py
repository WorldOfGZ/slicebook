"""Projects, who may do what in them, notes and links."""

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import PASSWORD, Browser
from library import CUBE, add_version, folder, manifest, new_project, picture, reload, upload
from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.models import OldNote, Project, ProjectFile
from slicebook.services import changes, projects, upkeep


def _share(owner: Browser, project: dict[str, Any], username: str, role: str) -> None:
    body = {"username": username, "role": role}
    answer = owner.send("PUT", f"/projects/{project['id']}/members", body)
    assert answer.status_code == 200, answer.text


def test_a_project_has_a_readable_folder(admin: Browser) -> None:
    """Two projects with one title get two folders."""
    lamp = new_project(admin, "Lampe d'établi", description="Avec rotule", status="idea")
    assert (lamp["folder"], lamp["role"]) == ("lampe-d-etabli", "owner")
    assert [member["username"] for member in lamp["members"]] == ["owner"]
    assert manifest(lamp)["title"] == "Lampe d'établi"
    assert new_project(admin, "LAMPE d'etabli")["folder"] == "lampe-d-etabli-2"
    assert new_project(admin, "...")["folder"] == "project"
    # A folder that someone made by hand is left alone.
    (get_settings().library_dir / "vase").mkdir()
    assert new_project(admin, "Vase")["folder"] == "vase-2"


def test_the_list_shows_the_last_changed_first(admin: Browser) -> None:
    """With what a card needs."""
    first, second = new_project(admin, "First"), new_project(admin, "Second", status="done")
    add_version(admin, first)
    add_version(admin, first)
    listed = admin.send("GET", "/projects").json()
    assert [project["title"] for project in listed] == ["First", "Second"]
    # The one that came last is not the one that changed last.
    assert listed[0]["created_at"] < listed[1]["created_at"]
    assert listed[0]["updated_at"] > listed[1]["updated_at"]
    assert (listed[0]["files"], listed[0]["version"], listed[0]["cover"]) == (1, 2, None)
    assert (listed[1]["files"], listed[1]["version"]) == (0, None)
    add_version(admin, first, "arm.stl")
    body = {"upload_id": upload(admin, first, picture())}
    photo = admin.send("POST", f"/projects/{first['id']}/photos", body).json()
    (only,) = admin.send("GET", "/projects?status=active").json()
    assert (only["files"], only["version"], only["cover"]) == (2, None, photo["id"])
    assert admin.send("GET", "/projects?status=done").json()[0]["id"] == second["id"]


def test_the_list_is_read_while_a_project_is_created(
    invite: Callable[..., Browser], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sorting several files at once does it, with the home page open."""
    guest = invite("guest")
    new_project(guest, "First")
    read = projects.pictures

    def meanwhile(*args: Any) -> Any:
        monkeypatch.setattr(projects, "pictures", read)
        new_project(guest, "Second")
        return read(*args)

    monkeypatch.setattr(projects, "pictures", meanwhile)
    answer = guest.send("GET", "/projects")
    assert [one["title"] for one in answer.json()] == ["Second", "First"]


def test_a_new_title_moves_the_folder(admin: Browser) -> None:
    """The files follow, and the old name is free again."""
    project = new_project(admin)
    add_version(admin, project)
    path = f"/projects/{project['id']}"
    changed = admin.send("PATCH", path, {"title": "Reading lamp", "status": "done"}).json()
    assert (changed["folder"], changed["status"]) == ("reading-lamp", "done")
    assert not folder(project).exists()
    assert (folder(changed) / "bracket.stl" / "v001_bracket.stl").read_bytes() == CUBE
    assert manifest(changed)["title"] == "Reading lamp"
    # The folder already says it.
    same = admin.send("PATCH", path, {"title": "READING lamp!"}).json()
    assert (same["title"], same["folder"]) == ("READING lamp!", "reading-lamp")


def test_a_rename_that_fails_changes_nothing(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Neither for a project nor for a file."""
    project = new_project(admin)
    file = add_version(admin, project).json()

    def fail(_self: Path, _target: Path) -> Path:
        raise PermissionError(13, "in use")

    path = f"/projects/{project['id']}"
    with monkeypatch.context() as broken:
        broken.setattr(Path, "rename", fail)
        for target, body in (
            (path, {"title": "Vase"}),
            (f"{path}/files/{file['id']}", {"name": "vase.stl"}),
        ):
            assert admin.send("PATCH", target, body).json()["code"] == "library_unavailable"
    after = reload(admin, project)
    assert (after["title"], after["folder"]) == ("Desk lamp", "desk-lamp")
    assert after["files"][0]["name"] == "bracket.stl"


def test_an_interrupted_rename_is_finished_later(admin: Browser) -> None:
    """The server stopped between writing the new name down and moving the folder."""
    project = new_project(admin)
    add_version(admin, project)
    with open_database() as db:
        stored = db.get_one(Project, uuid.UUID(project["id"]))
        stored.moving_from, stored.folder = stored.folder, "vase"
        (file,) = db.query(ProjectFile)
        file.moving_from, file.name = file.name, "body.stl"
        db.commit()
        root = get_settings().library_dir
        away = root.rename(root.with_name("away"))
        root.mkdir()
        # The share is still away at the next start: nothing is lost.
        upkeep.run(db)
        root.rmdir()
        away.rename(root)
        upkeep.run(db)
    after = reload(admin, project)
    assert (folder(after).name, after["files"][0]["name"]) == ("vase", "body.stl")
    assert (folder(after) / "body.stl" / "v001_bracket.stl").read_bytes() == CUBE
    assert manifest(after)["files"][0]["name"] == "body.stl"


def test_a_project_that_fails_does_not_stop_the_others(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """This runs at each start, and the application would not start any more."""
    first, second = new_project(admin, "Lamp"), new_project(admin, "Vase")
    with open_database() as db:
        for project, name in ((first, "lamp-2"), (second, "vase-2")):
            stored = db.get_one(Project, uuid.UUID(project["id"]))
            stored.moving_from, stored.folder = stored.folder, name
        db.commit()
    real = changes._repair

    def repair(db: Session, project: Project) -> None:
        if project.title == "Lamp":
            raise ValueError("what nobody thought of")
        real(db, project)

    with monkeypatch.context() as broken, open_database() as db:
        broken.setattr(changes, "_repair", repair)
        changes.catch_up(db)
    root = get_settings().library_dir
    assert sorted(path.name for path in root.glob("[lv]*")) == ["lamp", "vase-2"]
    with open_database() as db:
        changes.catch_up(db)
    assert folder(reload(admin, first)).name == "lamp-2"


def test_deleting_a_project_deletes_its_files(admin: Browser) -> None:
    """Only its own."""
    project = new_project(admin)
    path = f"/projects/{project['id']}"
    add_version(admin, project)
    admin.send("POST", f"{path}/notes", {"title": "Assembly", "content": "Glue it"})
    admin.send("POST", f"{path}/photos", {"upload_id": upload(admin, project, picture())})
    assert admin.send("DELETE", path).status_code == 204
    assert not folder(project).exists()
    assert admin.send("GET", path).status_code == 404
    assert admin.send("DELETE", path).status_code == 404

    kept = new_project(admin)
    (folder(kept) / "invoice.pdf").write_bytes(b"%PDF")
    admin.send("DELETE", f"/projects/{kept['id']}")
    assert [file.name for file in folder(kept).iterdir()] == ["invoice.pdf"]


def test_a_project_is_private_until_shared(admin: Browser, invite: Callable[..., Browser]) -> None:
    """A stranger does not even learn that it exists. An administrator sees everything."""
    alice, bob = invite("alice"), invite("bob")
    project = new_project(alice)
    path = f"/projects/{project['id']}"
    assert bob.send("GET", "/projects").json() == []
    assert bob.send("GET", path).status_code == 404
    assert bob.send("PATCH", path, {"title": "Mine"}).status_code == 404
    assert admin.send("GET", path).json()["role"] == "owner"
    assert len(admin.send("GET", "/projects").json()) == 1


def test_what_each_role_can_do(admin: Browser, invite: Callable[..., Browser]) -> None:
    """Viewers look, editors change, owners decide who comes in."""
    alice, bob = invite("alice"), invite("bob")
    project = new_project(alice)
    path = f"/projects/{project['id']}"
    file = add_version(alice, project).json()
    content = f"{path}/files/{file['id']}/versions/1/content"

    _share(alice, project, "bob", "viewer")
    assert bob.send("GET", path).json()["role"] == "viewer"
    assert bob.send_raw(content).content == CUBE
    for method, target, body in (
        ("PATCH", path, {"status": "done"}),
        ("POST", f"{path}/uploads", {"size": 1}),
        ("POST", f"{path}/notes", {"title": "Hello"}),
        ("DELETE", f"{path}/files/{file['id']}", None),
    ):
        assert bob.send(method, target, body).status_code == 403

    _share(alice, project, "bob", "editor")
    assert bob.send("PATCH", path, {"status": "done"}).json()["status"] == "done"
    assert bob.send("DELETE", path).status_code == 403
    member = {"username": "bob", "role": "owner"}
    assert bob.send("PUT", f"{path}/members", member).status_code == 403

    _share(alice, project, "bob", "owner")
    assert bob.send("GET", "/projects").json()[0]["role"] == "owner"
    assert admin.send("GET", path).json()["members"][1]["role"] == "owner"


def test_a_viewer_account_never_changes_anything(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """Whatever a project says."""
    guest = invite("guest", "viewer")
    assert guest.send("POST", "/projects", {"title": "Mine"}).status_code == 403
    project = new_project(admin)
    _share(admin, project, "guest", "editor")
    path = f"/projects/{project['id']}"
    seen = guest.send("GET", path).json()
    assert (seen["role"], seen["members"][1]["role"]) == ("viewer", "viewer")
    assert guest.send("GET", "/projects").json()[0]["role"] == "viewer"
    assert guest.send("PATCH", path, {"title": "Mine"}).status_code == 403


def test_a_project_keeps_an_owner(admin: Browser, invite: Callable[..., Browser]) -> None:
    """People can leave, except the last owner."""
    alice, bob = invite("alice"), invite("bob")
    project = new_project(alice)
    members = f"/projects/{project['id']}/members"
    ids = {user["username"]: user["id"] for user in admin.send("GET", "/users").json()}
    unknown = alice.send("PUT", members, {"username": "nobody", "role": "viewer"})
    assert (unknown.status_code, unknown.json()["code"]) == (404, "unknown_account")
    for answer in (
        alice.send("DELETE", f"{members}/{ids['alice']}"),
        alice.send("PUT", members, {"username": "alice", "role": "editor"}),
    ):
        assert (answer.status_code, answer.json()["code"]) == (409, "last_owner")
    assert alice.send("DELETE", f"{members}/{ids['bob']}").status_code == 404

    _share(alice, project, "bob", "editor")
    assert bob.send("DELETE", f"{members}/{ids['alice']}").status_code == 403
    assert bob.send("DELETE", f"{members}/{ids['bob']}").status_code == 204
    assert bob.send("GET", "/projects").json() == []

    _share(alice, project, "bob", "owner")
    # Giving up one's own rights: the answer is then the one of a stranger.
    assert alice.send("DELETE", f"{members}/{ids['alice']}").status_code == 204
    assert alice.send("GET", f"/projects/{project['id']}").status_code == 404
    log = admin.send("GET", "/activity").json()
    assert (log[0]["action"], log[0]["target"]) == ("access_removed", "alice")
    assert (log[1]["action"], log[1]["detail"]) == ("access_given", "Desk lamp: owner")


def test_a_deleted_account_leaves_its_projects(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """Its name goes away, and an administrator can give the project to someone else."""
    alice = invite("alice")
    project = new_project(alice)
    add_version(alice, project)
    exported = alice.send("GET", "/me/export").json()["projects"]
    assert [(item["title"], item["role"]) for item in exported] == [("Desk lamp", "owner")]
    assert alice.send("POST", "/me/delete", {"password": PASSWORD}).status_code == 204
    after = reload(admin, project)
    assert after["members"] == []
    assert after["files"][0]["versions"][0]["author"] is None
    _share(admin, project, "owner", "owner")


def test_a_token_can_be_limited_to_one_project(
    admin: Browser, browser: Callable[..., Browser]
) -> None:
    """For a script that only has to send new versions."""
    lamp, vase = new_project(admin), new_project(admin, "Vase")
    body = {"name": "export", "scope": "admin", "project_id": lamp["id"]}
    answer = admin.send("POST", "/me/tokens", body).json()
    assert answer["token"]["project_id"] == lamp["id"]
    script = browser(headers={"Authorization": f"Bearer {answer['secret']}"})
    assert add_version(script, lamp).status_code == 201
    for path in (f"/projects/{vase['id']}", "/projects", "/me", "/users", "/projects/x"):
        assert script.send("GET", path).status_code == 403, path
    # Without its project it would reach everything: it goes away too.
    admin.send("DELETE", f"/projects/{lamp['id']}")
    assert script.send("GET", "/me").status_code == 401
    unknown = {**body, "project_id": lamp["id"]}
    assert admin.send("POST", "/me/tokens", unknown).status_code == 404


def test_a_note_is_also_a_markdown_file(admin: Browser) -> None:
    """Readable without the application, like everything else."""
    project = new_project(admin)
    path = f"/projects/{project['id']}/notes"
    body = {"title": "Assembly", "content": "# Steps\n\nGlue the *arm*.\n"}
    note = admin.send("POST", path, body).json()
    assert (note["content"], note["revision"]) == (body["content"], 1)
    stored = folder(project) / "_notes"
    assert (stored / "assembly.md").read_bytes() == body["content"].encode()
    admin.send("POST", path, {"title": "assembly", "content": "Another"})
    assert (stored / "assembly-2.md").read_text(encoding="utf-8") == "Another"

    change = {"title": "Gluing", "content": "Wait an hour", "revision": 1}
    changed = admin.send("PUT", f"{path}/{note['id']}", change).json()
    assert (changed["title"], changed["revision"]) == ("Gluing", 2)
    assert sorted(file.name for file in stored.iterdir()) == ["assembly-2.md", "gluing.md"]
    late = admin.send("PUT", f"{path}/{note['id']}", change)
    assert (late.status_code, late.json()["code"]) == (409, "changed_meanwhile")

    for left in reload(admin, project)["notes"]:
        assert admin.send("DELETE", f"{path}/{left['id']}").status_code == 204
    assert not stored.exists()


def _written(admin: Browser, project: dict[str, Any], *texts: str) -> tuple[str, dict[str, Any]]:
    """A note that said each of these texts, one after the other, and where it is."""
    path = f"/projects/{project['id']}/notes"
    note = admin.send("POST", path, {"title": "Assembly", "content": texts[0]}).json()
    path = f"{path}/{note['id']}"
    for content in texts[1:]:
        body = {"title": note["title"], "content": content, "revision": note["revision"]}
        answer = admin.send("PUT", path, body)
        assert answer.status_code == 200, answer.text
        note = answer.json()
    return path, note


def test_a_note_keeps_what_it_said(admin: Browser) -> None:
    """Until someone says otherwise. Going back loses nothing either."""
    project = new_project(admin)
    path, note = _written(admin, project, "Glue it", "Screw it", "Screw it", "Weld it")
    # Saving twice the same text keeps it once.
    assert (note["revision"], note["older"]) == (3, 2)
    assert reload(admin, project)["notes"] == [note]
    old = admin.send("GET", f"{path}/history").json()
    assert [one["content"] for one in old] == ["Screw it", "Glue it"]
    assert note["updated_at"] > old[0]["written_at"] > old[1]["written_at"]

    back = admin.send("POST", f"{path}/history/{old[1]['id']}/restore").json()
    assert (back["content"], back["revision"], back["older"]) == ("Glue it", 4, 3)
    assert (folder(project) / "_notes" / "assembly.md").read_text(encoding="utf-8") == "Glue it"
    said = [one["content"] for one in admin.send("GET", f"{path}/history").json()]
    assert said == ["Weld it", "Screw it", "Glue it"]
    # The library, and what is exported from it, only have what the note says now.
    assert "Weld it" not in str(manifest(project))

    assert admin.send("DELETE", f"{path}/history").status_code == 204
    assert admin.send("GET", f"{path}/history").json() == []
    assert [one["older"] for one in reload(admin, project)["notes"]] == [0]
    gone = admin.send("POST", f"{path}/history/{old[1]['id']}/restore")
    assert (gone.status_code, gone.json()["code"]) == (404, "not_found")


def test_the_history_of_a_note_goes_and_comes_back_with_it(admin: Browser) -> None:
    """Erased for good with the note, and not before."""
    project = new_project(admin)
    path, _note = _written(admin, project, "Glue it", "Screw it")
    assert admin.send("DELETE", path).status_code == 204
    with open_database() as db:
        assert db.scalars(select(OldNote)).all() == []
    (entry,) = admin.send("GET", "/trash").json()
    admin.send("POST", f"/trash/{entry['id']}/restore")
    assert [one["content"] for one in admin.send("GET", f"{path}/history").json()] == ["Glue it"]


def test_only_editors_know_what_a_note_said(admin: Browser, invite: Callable[..., Browser]) -> None:
    """What was taken out of it may have been for a reason."""
    guest = invite("guest")
    project = new_project(admin)
    path, _note = _written(admin, project, "The code is 1234", "Ask me for the code")
    member = {"username": "guest", "role": "viewer"}
    admin.send("PUT", f"/projects/{project['id']}/members", member)
    assert [one["older"] for one in reload(guest, project)["notes"]] == [0]
    assert guest.send("GET", f"{path}/history").status_code == 403
    admin.send("PUT", f"/projects/{project['id']}/members", {**member, "role": "editor"})
    assert len(guest.send("GET", f"{path}/history").json()) == 1


def test_links_are_kept_and_never_visited(admin: Browser) -> None:
    """Only addresses that a click can open safely."""
    project = new_project(admin)
    path = f"/projects/{project['id']}/links"
    body = {"title": "Original model", "url": "https://example.com/model?id=3"}
    link = admin.send("POST", path, body).json()
    for wrong in ("javascript:alert(1)", "example.com", "https://exa mple.com", "file:///etc"):
        assert admin.send("POST", path, {**body, "url": wrong}).status_code == 422
    changed = admin.send("PUT", f"{path}/{link['id']}", {**body, "title": "Model"}).json()
    assert changed == {"id": link["id"], "title": "Model", "url": body["url"]}
    assert manifest(project)["links"] == [{"title": "Model", "url": body["url"]}]
    assert admin.send("DELETE", f"{path}/{link['id']}").status_code == 204
    assert admin.send("DELETE", f"{path}/{link['id']}").status_code == 404


def test_the_library_names_nobody(admin: Browser) -> None:
    """The folder may be on a share that others can read."""
    project = new_project(admin)
    add_version(admin, project)
    assert "owner" not in (folder(project) / "_slicebook.json").read_text(encoding="utf-8")


def test_a_change_waits_for_the_project_to_be_free(admin: Browser) -> None:
    """Deleted in another window while this one still shows it."""
    project = new_project(admin)
    path = f"/projects/{project['id']}"
    admin.send("DELETE", path)
    assert admin.send("PATCH", path, {"title": "Late"}).json()["code"] == "not_found"
