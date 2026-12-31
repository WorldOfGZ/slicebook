"""An older copy of the database is put back, while the library went on."""

import tarfile
import uuid
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from conftest import Browser
from fastapi.testclient import TestClient
from library import (
    CUBE,
    TALLER,
    add_version,
    folder,
    new_project,
    picture,
    reload,
    send_piece,
    upload,
)
from sqlalchemy import select

from slicebook.core.config import get_settings
from slicebook.core.database import open_database, upgrade_database
from slicebook.models import Project, Setting
from slicebook.services import backups, realign, upkeep


@pytest.fixture
def go_back(client: TestClient, admin: Browser) -> Callable[[], None]:
    """Called once there is a copy, it stops, puts it back as docs/backup.md says, and starts."""
    copy = backups.folder()

    def put_back() -> None:
        (name,) = [one.name for one in backups.known()]
        # What reads files in the background would keep the database that goes away open. The end of
        # the test stops it again, which does nothing.
        client.__exit__(None, None, None)
        settings = get_settings()
        for left in settings.data_dir.glob("slicebook.db-*"):
            left.unlink()
        with tarfile.open(copy / name) as archive:
            archive.extractall(settings.data_dir, filter="data")
        start()
        # Nobody comes back with the key of that day.
        assert admin.send("GET", "/me").status_code == 401
        admin.http.cookies.clear()
        assert admin.sign_in("owner").status_code == 200

    return put_back


def start() -> None:
    """What the application does when it starts."""
    upgrade_database()
    with open_database() as db:
        upkeep.run(db)


def _copy(admin: Browser) -> None:
    assert admin.send("POST", "/backups").status_code == 201


def _photo(admin: Browser, project: dict[str, Any], size: tuple[int, int] = (64, 48)) -> str:
    body = {"upload_id": upload(admin, project, picture(size))}
    answer = admin.send("POST", f"/projects/{project['id']}/photos", body)
    assert answer.status_code == 201, answer.text
    return answer.json()["id"]


def _content(admin: Browser, project: dict[str, Any], rank: int = 0, number: int = 1) -> bytes:
    file = reload(admin, project)["files"][rank]
    path = f"/projects/{project['id']}/files/{file['id']}/versions/{number}/content"
    answer = admin.send_raw(path)
    assert answer.status_code == 200, answer.text
    return answer.content


def _sees(admin: Browser, project: dict[str, Any], photo: str) -> int:
    return admin.send_raw(f"/projects/{project['id']}/photos/{photo}/content").status_code


def _marked() -> bool:
    with open_database() as db:
        return db.scalar(select(Setting).where(Setting.key == backups.PUT_BACK)) is not None


def _trash() -> list[Path]:
    return [path for path in (get_settings().library_dir / ".trash").rglob("*") if path.is_file()]


def test_a_project_deleted_since_comes_back_whole(
    admin: Browser, go_back: Callable[[], None]
) -> None:
    """With its files, its photos and its notes, although all of it was in the trash."""
    project = new_project(admin)
    add_version(admin, project)
    add_version(admin, project, content=TALLER)
    photo = _photo(admin, project)
    admin.send("POST", f"/projects/{project['id']}/notes", {"title": "Glue", "content": "Epoxy"})
    _copy(admin)
    assert not _marked()
    # Another photo like it, of someone else: only the one that was with the files is taken.
    other = new_project(admin, "Vase")
    _photo(admin, other)
    admin.send("DELETE", f"/projects/{project['id']}")
    admin.send("DELETE", f"/projects/{other['id']}")
    go_back()
    assert (_content(admin, project), _content(admin, project, number=2)) == (CUBE, TALLER)
    assert _sees(admin, project, photo) == 200
    assert (folder(project) / "_notes" / "glue.md").read_text() == "Epoxy"
    assert (folder(project) / "_slicebook.json").is_file()
    # What was made since stays where it is, and the mark is gone.
    assert len(_trash()) == 1
    assert not _marked()


def test_a_project_renamed_since_has_its_folder_back(
    admin: Browser, go_back: Callable[[], None]
) -> None:
    """What was added to it since stays next to the rest, and blocks nothing."""
    project, empty = new_project(admin), new_project(admin, "Idea")
    add_version(admin, project)
    # This one keeps its title, and its folder.
    add_version(admin, new_project(admin, "Arm"))
    photo = _photo(admin, project)
    _copy(admin)
    for one, title in ((project, "Reading lamp"), (empty, "Better idea")):
        assert admin.send("PATCH", f"/projects/{one['id']}", {"title": title}).status_code == 200
    add_version(admin, project, content=TALLER)
    go_back()
    assert reload(admin, project)["title"] == "Desk lamp"
    assert _content(admin, project) == CUBE
    assert _sees(admin, project, photo) == 200
    library = get_settings().library_dir
    assert not (library / "reading-lamp").exists()
    assert (folder(project) / "bracket.stl" / "v002_bracket.stl").read_bytes() == TALLER
    # A new version does not take the number of the one that nobody knows any more.
    assert add_version(admin, project, content=CUBE + b"\n").status_code == 201
    assert [one["number"] for one in reload(admin, project)["files"][0]["versions"]] == [1, 3]
    # A project without files has nothing to recognise it by: it only needs a folder.
    assert add_version(admin, empty).status_code == 201


def test_files_renamed_deleted_or_restored_since(
    admin: Browser, go_back: Callable[[], None]
) -> None:
    """Each one goes where the database looks for it, its own trash included."""
    project = new_project(admin)
    renamed = add_version(admin, project, "arm.stl").json()["id"]
    deleted = add_version(admin, project, "base.stl", TALLER).json()["id"]
    third = CUBE.replace(b"cube", b"other")
    restored = add_version(admin, project, "lid.stl", third).json()["id"]
    path = f"/projects/{project['id']}/files"
    photo = _photo(admin, project, (60, 40))
    admin.send("DELETE", f"/projects/{project['id']}/photos/{photo}")
    admin.send("DELETE", f"{path}/{restored}")
    _copy(admin)
    for entry in admin.send("GET", "/trash").json():
        assert admin.send("POST", f"/trash/{entry['id']}/restore").status_code == 200
    admin.send("PATCH", f"{path}/{renamed}", {"name": "elbow.stl"})
    admin.send("DELETE", f"{path}/{deleted}")
    go_back()
    files = [file["name"] for file in reload(admin, project)["files"]]
    assert files == ["arm.stl", "base.stl"]
    assert [_content(admin, project, rank) for rank in (0, 1)] == [CUBE, TALLER]
    assert not (folder(project) / "elbow.stl").exists()
    assert sorted(path.name for path in _trash()) == ["photo.jpg", "v001_lid.stl"]
    for entry in admin.send("GET", "/trash").json():
        assert admin.send("POST", f"/trash/{entry['id']}/restore").status_code == 200
    assert _content(admin, project, 2) == third
    assert _sees(admin, project, photo) == 200


def test_a_file_sorted_since_waits_again(admin: Browser, go_back: Callable[[], None]) -> None:
    """The project that it started is not known any more."""
    upload_id = admin.send("POST", "/waiting/uploads", {"size": len(CUBE)}).json()["id"]
    assert send_piece(admin, f"/waiting/uploads/{upload_id}", 0, CUBE).status_code == 200
    body = {"upload_id": upload_id, "name": "hook.stl"}
    file = admin.send("POST", "/waiting", body).json()
    _copy(admin)
    sorted_ = admin.send("POST", f"/waiting/{file['id']}/sort", {"title": "Hook"})
    assert sorted_.status_code in {200, 201}, sorted_.text
    go_back()
    assert admin.send("GET", "/projects").json() == []
    assert [one["name"] for one in admin.send("GET", "/waiting").json()] == ["hook.stl"]
    assert (get_settings().library_dir / "_waiting" / "hook.stl").read_bytes() == CUBE


def test_what_is_nowhere_is_left_to_the_check(admin: Browser, go_back: Callable[[], None]) -> None:
    """And a photo that could be the one of someone else is not taken."""
    project = new_project(admin)
    add_version(admin, project)
    photo = _photo(admin, project)
    _copy(admin)
    # The same size as the file that is gone, but not the same content.
    others = [new_project(admin, title) for title in ("Vase", "Hook")]
    add_version(admin, others[0], content=CUBE.replace(b"cube", b"tube"))
    for other in others:
        _photo(admin, other)
    strange = folder(others[1]).with_name("odd") / "_attachments"
    strange.mkdir(parents=True)
    (strange / "photo.jpg").write_text("not a picture")
    admin.send("DELETE", f"/projects/{project['id']}")
    admin.send("DELETE", "/trash")
    go_back()
    file = reload(admin, project)["files"][0]
    path = f"/projects/{project['id']}/files/{file['id']}/versions/1/content"
    assert admin.send("GET", path).json()["code"] == "file_missing"
    assert _sees(admin, project, photo) == 404
    assert not _marked()


def test_nothing_moves_while_the_library_is_away(
    admin: Browser, go_back: Callable[[], None]
) -> None:
    """It is done once the share is back."""
    project = new_project(admin)
    add_version(admin, project)
    _copy(admin)
    admin.send("PATCH", f"/projects/{project['id']}", {"title": "Reading lamp"})
    library = get_settings().library_dir
    away = library.with_name(f"away-{uuid.uuid4().hex}")
    library.rename(away)
    library.mkdir()
    go_back()
    assert _marked()
    library.rmdir()
    away.rename(library)
    # A copy made in the meantime has the mark as well, once.
    _copy(admin)
    start()
    assert _content(admin, project) == CUBE
    assert not _marked()


def test_a_library_that_did_not_move_is_left_alone(
    admin: Browser, go_back: Callable[[], None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing is searched, and what is not from Slicebook does not matter."""
    project = new_project(admin)
    add_version(admin, project)
    _copy(admin)
    monkeypatch.setattr(realign.library, "walk", lambda: pytest.fail("searched"))
    go_back()
    assert _content(admin, project) == CUBE


def test_strange_folders_are_ignored(admin: Browser, go_back: Callable[[], None]) -> None:
    """A folder without a history, or with one that nobody can read, is not a project."""
    project = new_project(admin)
    add_version(admin, project)
    _copy(admin)
    library = get_settings().library_dir
    for name, told in (("@tools", None), ("broken", "{"), ("odd", "[]"), ("other", '{"files": 3}')):
        (library / name).mkdir()
        if told:
            (library / name / "_slicebook.json").write_text(told)
    admin.send("PATCH", f"/projects/{project['id']}", {"title": "Reading lamp"})
    go_back()
    assert _content(admin, project) == CUBE
    assert sorted(path.name for path in library.iterdir() if path.name[0] not in "._") == [
        "@tools",
        "broken",
        "desk-lamp",
        "odd",
        "other",
    ]


# A name that someone else got since


def _shown(browser: Browser, project: dict[str, Any], photo: str) -> bytes:
    answer = browser.send_raw(f"/projects/{project['id']}/photos/{photo}/content")
    return answer.content if answer.status_code == 200 else b""


def _created_before(project: dict[str, Any]) -> None:
    """Two tests in the same second, and two projects have the same date in their history."""
    with open_database() as db:
        one = db.get_one(Project, uuid.UUID(project["id"]))
        one.created_at -= timedelta(days=1)
        db.commit()


def _erase(browser: Browser, project: dict[str, Any]) -> None:
    browser.send("DELETE", f"/projects/{project['id']}")
    browser.send("DELETE", "/trash")


def test_the_folder_of_someone_else_is_not_taken_for_the_old_one(
    admin: Browser, go_back: Callable[[], None]
) -> None:
    """The title was free again, and another project has the same names inside."""
    project = new_project(admin, "Vase")
    _created_before(project)
    add_version(admin, project)
    photo = _photo(admin, project)
    _copy(admin)
    _erase(admin, project)
    other = new_project(admin, "Vase")
    assert other["folder"] == project["folder"]
    add_version(admin, other, content=TALLER)
    _photo(admin, other)
    told = (folder(other) / "_slicebook.json").read_bytes()
    go_back()
    file = reload(admin, project)["files"][0]
    path = f"/projects/{project['id']}/files/{file['id']}/versions/1/content"
    assert admin.send("GET", path).json()["code"] == "file_missing"
    assert _shown(admin, project, photo) == b""
    # Whole, with its history, under a name of its own.
    aside = folder(other).with_name("vase-2")
    assert (aside / "bracket.stl" / "v001_bracket.stl").read_bytes() == TALLER
    assert (aside / "_attachments" / "photo.jpg").is_file()
    assert (aside / "_slicebook.json").read_bytes() == told


def test_two_projects_that_exchanged_their_names(
    admin: Browser, go_back: Callable[[], None]
) -> None:
    """Each one finds its own files, although both folders are there."""
    first, second = new_project(admin, "Arm"), new_project(admin, "Base")
    _created_before(first)
    add_version(admin, first, "part.stl")
    add_version(admin, second, "part.stl", TALLER)
    _copy(admin)
    for one, title in ((first, "Other"), (second, "Arm"), (first, "Base")):
        assert admin.send("PATCH", f"/projects/{one['id']}", {"title": title}).status_code == 200
    go_back()
    assert (_content(admin, first), _content(admin, second)) == (CUBE, TALLER)


def test_a_file_that_took_the_place_of_another_one_makes_room(
    admin: Browser, go_back: Callable[[], None]
) -> None:
    """In the same project: what the database does not know keeps its content, not its name."""
    project = new_project(admin)
    file = add_version(admin, project).json()["id"]
    photo = _photo(admin, project)
    _copy(admin)
    admin.send("DELETE", f"/projects/{project['id']}/files/{file}")
    admin.send("DELETE", f"/projects/{project['id']}/photos/{photo}")
    add_version(admin, project, content=TALLER)
    _photo(admin, project, (50, 50))
    go_back()
    assert _content(admin, project) == CUBE
    assert _shown(admin, project, photo).startswith(b"\xff\xd8")
    inside = folder(project)
    assert (inside / "bracket.stl" / "v001_bracket-2.stl").read_bytes() == TALLER
    assert (inside / "_attachments" / "photo-2.jpg").is_file()


def test_a_photo_erased_since_is_not_replaced(admin: Browser, go_back: Callable[[], None]) -> None:
    """The only other photo with that name and those dimensions is in another project."""
    project = new_project(admin)
    add_version(admin, project)
    photo = _photo(admin, project)
    _copy(admin)
    admin.send("DELETE", f"/projects/{project['id']}/photos/{photo}")
    admin.send("DELETE", "/trash")
    other = new_project(admin, "Vase")
    _photo(admin, other)
    go_back()
    assert _shown(admin, project, photo) == b""
    assert (folder(other) / "_attachments" / "photo.jpg").is_file()


def test_a_damaged_file_stays_in_its_place(admin: Browser, go_back: Callable[[], None]) -> None:
    """The check of the library says what happened to it."""
    project = new_project(admin)
    add_version(admin, project)
    _copy(admin)
    path = folder(project) / "bracket.stl" / "v001_bracket.stl"
    path.write_bytes(b"cut")
    go_back()
    assert path.read_bytes() == b"cut"
