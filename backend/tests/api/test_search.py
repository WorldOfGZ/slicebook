"""Search, tags, export and import."""

import io
import json
import time
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import Browser
from integrations.spoolman import fake_spoolman
from library import (
    CUBE,
    TALLER,
    add_version,
    folder,
    manifest,
    new_project,
    picture,
    reload,
    upload,
)

from slicebook.core.config import get_settings
from slicebook.services import changes, imports, search


def _find(browser: Browser, words: str) -> list[tuple[str, str]]:
    found = browser.http.get("/api/v1/search", params={"q": words}).json()
    return [(hit["kind"], hit["title"]) for hit in found]


def test_search_finds_every_text(admin: Browser, invite: Callable[..., Browser]) -> None:
    """Whatever the case and the accents, in what the account can see."""
    project = new_project(admin, "Étagère d'angle", description="Pour la cuisine", tags=["PETG"])
    path = f"/projects/{project['id']}"
    file = add_version(admin, project, "support.stl", comment="Plus épais").json()
    admin.send("POST", f"{path}/notes", {"title": "Colle", "content": "x " * 200 + "Néoprène."})
    admin.send("POST", f"{path}/links", {"title": "Vis", "url": "https://example.com/inox"})
    new_project(admin, "Vase")
    assert _find(admin, "etagere")[0] == ("project", "Étagère d'angle")
    assert _find(admin, "CUISINE petg") == [("project", "Étagère d'angle")]
    assert _find(admin, "epais") == [("file", "support.stl")]
    assert _find(admin, "angle support") == [("file", "support.stl")]
    assert _find(admin, "neoprene") == [("note", "Colle")]
    assert _find(admin, "inox") == [("link", "Vis")]
    assert _find(admin, "nothing") == []
    assert _find(admin, " ") == []
    hits = admin.http.get("/api/v1/search", params={"q": "neoprene"}).json()
    assert hits[0]["excerpt"].startswith("...")
    assert hits[0]["excerpt"].endswith("Néoprène.")
    named = admin.http.get("/api/v1/search", params={"q": "support"}).json()
    assert named[0]["file_id"] == file["id"]
    assert _find(invite("bob"), "etagere") == []


def test_results_have_a_picture(admin: Browser) -> None:
    """The one of the file, and for the rest what stands for the project."""
    project = new_project(admin, "Lamp")
    path = f"/projects/{project['id']}"
    arm = add_version(admin, project, "arm.stl").json()
    foot = add_version(admin, project, "foot.stl").json()
    admin.send("POST", f"{path}/notes", {"title": "Glue", "content": ""})
    admin.http.put(
        f"/api/v1{path}/files/{arm['id']}/versions/1/picture",
        params={"x": 1, "y": 1, "z": 1, "volume": 1, "scale": 1, "color": "#f0b010"},
        content=picture((640, 480), "PNG"),
        headers={"Content-Type": "application/octet-stream"},
    )
    photo = {"upload_id": upload(admin, project, picture())}
    cover = admin.send("POST", f"{path}/photos", photo).json()["id"]

    def drawn(words: str) -> list[tuple[str, str | None, str | None]]:
        hits = admin.http.get("/api/v1/search", params={"q": words}).json()
        return [
            (hit["title"], hit["object"] and hit["object"]["file_id"], hit["cover"]) for hit in hits
        ]

    assert drawn("lamp") == [("Lamp", arm["id"], cover)]
    assert drawn("glue") == [("Glue", arm["id"], cover)]
    assert drawn("arm") == [("arm.stl", arm["id"], None)]
    assert drawn("foot") == [("foot.stl", None, None)]
    assert foot["versions"][0]["picture"] is None


def test_a_word_is_found_however_it_was_typed() -> None:
    """Some systems write an accent apart from its letter."""
    for text in ("\u00c9TAG\u00c8RE", "E\u0301tage\u0300re", "etagere"):
        assert search.plain(text) == "etagere"


def test_letters_keep_their_place() -> None:
    """Excerpts are cut from the original with the places found in the simple text."""
    for text in ("Étagère", "\ufb01n", "\u1e9e", "\u0130stanbul", "\u6a21\u578b", "a\u0301"):
        assert len(search._aligned(text)) == len(text)


def test_tags(admin: Browser) -> None:
    """In lower case, once each."""
    project = new_project(admin, tags=["PETG", " Cuisine ", "petg", ""])
    assert project["tags"] == ["petg", "cuisine"]
    path = f"/projects/{project['id']}"
    changed = admin.send("PATCH", path, {"tags": ["maison"]}).json()
    assert changed["tags"] == ["maison"]
    assert admin.send("PATCH", path, {"title": "Lamp"}).json()["tags"] == ["maison"]
    assert admin.send("GET", "/projects").json()[0]["tags"] == ["maison"]
    assert admin.send("PATCH", path, {"tags": ["x"] * 21}).status_code == 422


def _waiting() -> Path:
    path = get_settings().library_dir / "_import"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _import(admin: Browser, name: str, title: str, **fields: object) -> dict[str, Any]:
    """Import a folder and wait for the end."""
    answer = admin.send("POST", "/imports", {"name": name, "title": title, **fields})
    assert answer.status_code == 202, answer.text
    for _ in range(300):
        folders = {one["name"]: one for one in admin.send("GET", "/imports").json()}
        job = folders.get(name, {}).get("job")
        if job is None or job["state"] in {"done", "failed"}:
            return job or {}
        time.sleep(0.02)
    raise AssertionError("never finished")


def _project_named(admin: Browser, title: str) -> dict[str, Any]:
    found = next(one for one in admin.send("GET", "/projects").json() if one["title"] == title)
    return reload(admin, found)


def _rich(admin: Browser) -> dict[str, Any]:
    """A project with something of everything, and a hole in its versions."""
    project = new_project(
        admin,
        description="On the desk",
        status="done",
        tags=["petg"],
        designer="Marie",
        license="CC BY 4.0",
        origin="https://example.com/12",
    )
    path = f"/projects/{project['id']}"
    arm = add_version(admin, project, "arm.stl", comment="First").json()
    add_version(admin, project, "arm.stl", TALLER)
    add_version(admin, project, "arm.stl", CUBE + b" ")
    admin.send("DELETE", f"{path}/files/{arm['id']}/versions/2")
    admin.send("PUT", f"{path}/files/{arm['id']}/color", {"color": "#2f6f8f"})
    admin.send("PUT", f"{path}/files/{arm['id']}/versions/1/side", {"side": 1})
    plate = add_version(admin, project, "plate.gcode", b"G28\n").json()
    sources = {"sources": [{"file_id": arm["id"], "number": 1}]}
    admin.send("PUT", f"{path}/files/{plate['id']}/versions/1/sources", sources)
    admin.send("POST", f"{path}/notes", {"title": "Assembly", "content": "Glue it"})
    admin.send("POST", f"{path}/links", {"title": "Model", "url": "https://example.com"})
    printed = {"file_id": plate["id"], "number": 1}
    body = {"result": "partial", "cause": "clog", "version": printed, "seconds": 60, "notes": "Hm"}
    written = admin.send("POST", f"{path}/prints", body).json()
    photo = {"upload_id": upload(admin, project, picture()), "print_id": written["id"]}
    sent = admin.send("POST", f"{path}/photos", photo).json()
    admin.send("PATCH", f"{path}/photos/{sent['id']}", {"framing": 12})
    return reload(admin, project)


def test_an_export_comes_back_whole(admin: Browser) -> None:
    """Files, history, notes, photos, prints, colours, origins and tags."""
    before = _rich(admin)
    answer = admin.send_raw(f"/projects/{before['id']}/export")
    assert answer.headers["Content-Disposition"] == (
        "attachment; filename=\"desk-lamp.zip\"; filename*=utf-8''desk-lamp.zip"
    )
    with zipfile.ZipFile(io.BytesIO(answer.content)) as archive:
        assert archive.testzip() is None
        archive.extractall(_waiting())
    (found,) = admin.send("GET", "/imports").json()
    assert (found["name"], found["title"], found["exported"]) == ("desk-lamp", "Desk lamp", True)
    assert found["files"] == [
        {"name": "arm.stl", "versions": 2},
        {"name": "plate.gcode", "versions": 1},
    ]
    assert found["missing"] == []
    assert _import(admin, "desk-lamp", "Copy", remove=True) == {}, "the folder is gone"
    after = _project_named(admin, "Copy")
    for same in ("description", "status", "tags", "designer", "license", "origin"):
        assert after[same] == before[same]
    for old, new in zip(before["files"], after["files"], strict=True):
        for same in ("name", "role", "color"):
            assert old[same] == new[same]
        for a, b in zip(old["versions"], new["versions"], strict=True):
            for same in ("number", "sha256", "comment", "side"):
                assert a[same] == b[same]
            assert a["created_at"][:19] == b["created_at"][:19]
    copied = {file["name"]: file["id"] for file in after["files"]}
    origin = after["files"][1]["versions"][0]["sources"]
    assert origin == [{"file_id": copied["arm.stl"], "number": 1}]
    (entry,) = after["prints"]
    assert (entry["result"], entry["cause"], entry["notes"]) == ("partial", "clog", "Hm")
    assert entry["version"] == {"file_id": copied["plate.gcode"], "number": 1}
    assert entry["photos"] == [after["photos"][0]["id"]]
    assert after["photos"][0]["framing"] == 12
    assert [note["title"] for note in after["notes"]] == ["Assembly"]


def test_a_damaged_export_says_so(admin: Browser) -> None:
    """What came is checked against what was sent. Nothing doubtful is erased."""
    before = _rich(admin)
    answer = admin.send_raw(f"/projects/{before['id']}/export")
    with zipfile.ZipFile(io.BytesIO(answer.content)) as archive:
        archive.extractall(_waiting())
    root = _waiting() / "desk-lamp"
    (root / "arm.stl" / "v001_arm.stl").write_bytes(TALLER)
    (root / "plate.gcode" / "v001_plate.gcode").unlink()
    (root / "_notes" / "assembly.md").unlink()
    (found,) = admin.send("GET", "/imports").json()
    assert found["missing"] == ["plate.gcode/v001_plate.gcode", "_notes/assembly.md"]
    job = _import(admin, "desk-lamp", "Copy", remove=True)
    assert (job["state"], job["left"]) == ("done", [])
    assert job["changed"] == ["arm.stl/v001_arm.stl"]
    kept = [path.name for path in root.rglob("*") if path.is_file()]
    assert kept == ["v001_arm.stl"], "the only original that is left"
    (arm,) = _project_named(admin, "Copy")["files"]
    assert [version["number"] for version in arm["versions"]] == [1, 3]


@pytest.mark.parametrize("lost", ["arm.stl/v001_arm.stl", "_attachments/*"])
def test_an_export_is_whole_or_is_not(admin: Browser, lost: str) -> None:
    """Some browsers keep an archive that stops in the middle, and nobody sees that it is cut."""
    project = _rich(admin)
    next(folder(project).glob(lost)).unlink()
    answer = admin.send_raw(f"/projects/{project['id']}/export")
    assert (answer.status_code, answer.json()["code"]) == (404, "file_missing")


@pytest.mark.parametrize("kind", ["files", "photos"])
def test_an_export_keeps_what_stands_for_it(admin: Browser, kind: str) -> None:
    """A file or a photo, which get another identifier."""
    before = _rich(admin)
    chosen = before[kind][-1]
    admin.send("PUT", f"/projects/{before['id']}/cover", {"item_id": chosen["id"]})
    answer = admin.send_raw(f"/projects/{before['id']}/export")
    with zipfile.ZipFile(io.BytesIO(answer.content)) as archive:
        archive.extractall(_waiting())
    _import(admin, "desk-lamp", "Copy")
    after = _project_named(admin, "Copy")
    assert after["cover"] == after[kind][-1]["id"] != chosen["id"]


def test_an_export_keeps_the_good_version(admin: Browser) -> None:
    """Without it, a trial would take its place."""
    project = new_project(admin, "Desk lamp")
    file = add_version(admin, project).json()
    add_version(admin, project)
    path = f"/projects/{project['id']}"
    admin.send("PUT", f"{path}/files/{file['id']}/good", {"number": 1})
    with zipfile.ZipFile(io.BytesIO(admin.send_raw(f"{path}/export").content)) as archive:
        archive.extractall(_waiting())
    _import(admin, "desk-lamp", "Copy")
    assert _project_named(admin, "Copy")["files"][0]["good"] == 1


def test_an_old_file_that_is_imported_is_not_the_last_one(admin: Browser) -> None:
    """Files are listed in the order of the dates that they show."""
    add_version(admin, new_project(admin, "New"), "new.stl")
    for name, year in (("older", 2024), ("old", 2025)):
        folder = _waiting() / name / f"{name}.stl"
        folder.mkdir(parents=True)
        (folder / f"v001_{name}.stl").write_bytes(CUBE)
        version = {"number": 1, "file": f"v001_{name}.stl", "created_at": f"{year}-05-01T10:00:00Z"}
        about = {
            "format": 1,
            "title": name,
            "files": [{"name": f"{name}.stl", "versions": [version]}],
        }
        (folder.parent / "_slicebook.json").write_text(json.dumps(about), encoding="utf-8")
    for name in ("old", "older"):
        _import(admin, name, name)
    recent = admin.send("GET", "/recent-files").json()
    assert [one["name"] for one in recent] == ["new.stl", "old.stl", "older.stl"]


def test_imported_prints_keep_their_spools(admin: Browser) -> None:
    """Without their number, which may be another spool here."""
    with fake_spoolman() as spoolman:
        for name, settings in (("spoolman", {"address": spoolman.address}), ("cost", {})):
            admin.send("PUT", f"/integrations/{name}", {"enabled": True, "settings": settings})
        project = new_project(admin, "Vase")
        body = {"result": "success", "spools": [{"id": "1", "grams": 12}]}
        admin.send("POST", f"/projects/{project['id']}/prints", body)
        archive = admin.send_raw(f"/projects/{project['id']}/export")
        with zipfile.ZipFile(io.BytesIO(archive.content)) as opened:
            opened.extractall(_waiting())
        _import(admin, "vase", "Vase again")
        (entry,) = _project_named(admin, "Vase again")["prints"]
        assert entry["spools"] == [
            {
                "id": "",
                "source": None,
                "name": "Prusament Orange",
                "material": "PETG",
                "color": "#f0b010",
                "look": None,
                "grams": 12,
            }
        ]
        assert entry["cost"]["total"] == 0.36
        assert entry["cost"]["basis"] == {"grams": 12, "filament_price": 29.9}
        assert [one["name"] for one in entry["cost"]["filaments"]] == ["Prusament Orange"]
        again = _project_named(admin, "Vase again")
        path = f"/projects/{again['id']}/prints/{entry['id']}"
        body = {"result": "partial", "spools": [{"id": "2", "grams": 3}]}
        changed = admin.send("PUT", path, body).json()
        assert [spool["name"] for spool in changed["spools"]] == ["Prusament Orange", "Galaxy"]
        assert spoolman.written == []


def test_the_margin_of_an_old_export_is_not_a_cost(admin: Browser) -> None:
    """Until v0.2, it was one of its parts."""
    old = {"total": 18, "currency": "EUR", "parts": {"filament": 12, "margin": 6}}
    print_ = {"printed_at": "2026-12-01T10:00:00Z", "result": "success", "cost": old}
    newer = {**print_, "cost": {"total": 1, "currency": "EUR", "parts": {}, "printer": "U1"}}
    folder = _waiting() / "sold"
    folder.mkdir(parents=True)
    about = {"format": 1, "title": "Sold", "prints": [print_, newer]}
    (folder / "_slicebook.json").write_text(json.dumps(about), encoding="utf-8")
    admin.send("PUT", "/integrations/cost", {"enabled": True, "settings": {}})
    _import(admin, "sold", "Sold")
    costs = {one["cost"]["printer"]: one["cost"] for one in _project_named(admin, "Sold")["prints"]}
    assert set(costs) == {None, "U1"}
    assert costs[None] == {
        "total": 12,
        "currency": "EUR",
        "parts": {"filament": 12},
        "basis": {},
        "sale": {"price": 18, "before_tax": 18, "margin": 6, "tax": 0},
        "filaments": [],
        "printer": None,
    }


def test_an_old_folder_becomes_a_project(admin: Browser) -> None:
    """Numbered names become versions. The originals stay unless one asks otherwise."""
    root = _waiting() / "camera_mount"
    (root / "old" / ".git").mkdir(parents=True)
    (root / "arm_v1.stl").write_bytes(CUBE)
    (root / "arm v10.stl").write_bytes(CUBE + b"  ")
    (root / "arm_v2.stl").write_bytes(TALLER)
    (root / "foot.stl").write_bytes(CUBE)
    (root / "old" / "foot.stl").write_bytes(TALLER)
    (root / "old" / "broken.3mf").write_bytes(b"not an archive")
    (root / "old" / ".git" / "config").write_bytes(b"x")
    (root / "Thumbs.db").write_bytes(b"x")
    (root / "readme.txt").write_text("Print it flat", encoding="utf-8")
    (root / "photo.jpg").write_bytes(picture())
    (found,) = admin.send("GET", "/imports").json()
    assert (found["title"], found["exported"]) == ("camera mount", False)
    assert (found["notes"], found["photos"], found["job"]) == (1, 1, None)
    assert {file["name"]: file["versions"] for file in found["files"]} == {
        "arm.stl": 3,
        "foot.stl": 1,
        "old-foot.stl": 1,
        "broken.3mf": 1,
    }
    job = _import(admin, "camera_mount", "Camera mount")
    assert (job["state"], job["done"], job["total"]) == ("done", 8, 8)
    assert job["left"] == ["old/broken.3mf"]
    project = _project_named(admin, "Camera mount")
    assert project["id"] == job["project_id"]
    arm = next(file for file in project["files"] if file["name"] == "arm.stl")
    sizes = [version["size"] for version in arm["versions"]]
    assert sizes == [len(CUBE), len(TALLER), len(CUBE) + 2]
    assert [version["sent_as"] for version in arm["versions"]] == [
        "arm_v1.stl",
        "arm_v2.stl",
        "arm v10.stl",
    ]
    assert project["notes"][0]["content"] == "Print it flat"
    assert (root / "arm_v1.stl").exists()
    assert (folder(project) / "arm.stl" / "v001_arm.stl").read_bytes() == CUBE


def test_files_past_the_most_are_counted_and_stay(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Before and after. What stays can then be imported too."""
    monkeypatch.setattr(imports, "_MOST", 3)
    root = _waiting() / "big"
    (root / "parts").mkdir(parents=True)
    # Neither counted nor taken.
    (root / ".hidden.stl").write_bytes(CUBE)
    for name in ("a.stl", "b.stl", "note.txt", "parts/c.stl", "parts/d.stl"):
        (root / name).write_bytes(CUBE)
    (found,) = admin.send("GET", "/imports").json()
    assert ([file["name"] for file in found["files"]], found["notes"]) == (["a.stl", "b.stl"], 1)
    assert found["beyond"] == 2
    job = _import(admin, "big", "Big", remove=True)
    assert (job["state"], job["done"], job["total"], job["beyond"]) == ("done", 3, 3, 2)
    assert job["left"] == []
    assert sorted(path.name for path in root.rglob("*.*")) == [".hidden.stl", "c.stl", "d.stl"]
    (found,) = admin.send("GET", "/imports").json()
    assert (len(found["files"]), found["beyond"], found["job"]["beyond"]) == (2, 0, 2)
    job = _import(admin, "big", "The rest", remove=True)
    assert (job["total"], job["beyond"]) == (2, 0)
    assert sorted(file["name"] for file in _project_named(admin, "The rest")["files"]) == [
        "c.stl",
        "d.stl",
    ]


def test_only_what_waits_can_be_imported(
    admin: Browser, invite: Callable[..., Browser], tmp_path: Path
) -> None:
    """Never another folder of the server, and only by an administrator."""
    assert admin.send("GET", "/imports").json() == []
    (tmp_path / "elsewhere").mkdir()
    _waiting()
    for name in ("../data", "..", ".", "nowhere", str(tmp_path / "elsewhere"), "a/b"):
        answer = admin.send("POST", "/imports", {"name": name, "title": "X"})
        assert answer.status_code == 404, name
    bob = invite("bob")
    assert bob.send("GET", "/imports").status_code == 403
    assert bob.send("POST", "/imports", {"name": "x", "title": "X"}).status_code == 403


def test_a_manifest_cannot_reach_other_files(admin: Browser) -> None:
    """It comes from anywhere, like the rest of the folder."""
    root = _waiting() / "trap"
    root.mkdir()
    (get_settings().data_dir / "stolen.txt").write_bytes(b"secret")
    manifest = """{"format": 1, "title": "Trap", "files": [{"name": "../../../data",
        "versions": [{"number": 1, "file": "stolen.txt"}]}],
        "links": [], "notes": [{"title": "x", "file": "../../../data/secret.key"}]}"""
    (root / "_slicebook.json").write_text(manifest, encoding="utf-8")
    (found,) = admin.send("GET", "/imports").json()
    assert (found["exported"], found["files"], found["notes"]) == (True, [], 0)
    (root / "_slicebook.json").write_text("{", encoding="utf-8")
    assert admin.send("GET", "/imports").json()[0]["exported"] is False


def _names(value: Any, path: str = "") -> set[str]:
    """Where each thing is written, whatever it says."""
    if isinstance(value, list) and value:
        return set().union(*(_names(one, f"{path}[]") for one in value))
    # What a file says and what a print cost have readers of their own.
    if not isinstance(value, dict) or path.endswith((".details", ".cost", ".cover")):
        return {path}
    return set().union(*(_names(one, f"{path}.{name}") for name, one in value.items()))


def test_what_is_added_to_an_export_changes_its_number(admin: Browser) -> None:
    """An older Slicebook reads the number, and nothing else tells it that something is new.

    When this fails because something was added: give changes.FORMAT the next number, then write
    here what is there now.
    """
    project = _rich(admin)
    path = f"/projects/{project['id']}"
    admin.send("POST", f"{path}/hardware", {"name": "M3 screw", "quantity": 8, "price": 0.05})
    known = {
        "": "format title description status tags[] designer license origin cover created_at",
        "files[].": "name role color good quantity yields",
        "files[].versions[].": "number file sent_as side size sha256 comment details created_at "
        "sources",
        "files[].versions[].sources[].": "name number",
        "notes[].": "title file created_at",
        "photos[].": "caption file framing",
        "prints[].": "printed_at result cause file number plate printer seconds grams lost cost "
        "notes failed_pieces spools photos[]",
        "links[].": "title url",
        "hardware[].": "name quantity price pack reference link category shape",
    }
    expected = {f".{start}{name}" for start, names in known.items() for name in names.split()}
    assert (changes.FORMAT, _names(manifest(project))) == (3, expected)


@pytest.mark.parametrize("damaged", [False, True])
def test_a_newer_export_waits_for_the_update(admin: Browser, *, damaged: bool) -> None:
    """What it added would be lost without a word, and its originals maybe erased."""
    root = _waiting() / "desk-lamp"
    root.mkdir()
    (root / "arm.stl").write_bytes(CUBE)
    # Its other fields may not even look like ours.
    about = {"format": changes.FORMAT + 1, "title": ["Desk lamp"] if damaged else "Desk lamp"}
    (root / "_slicebook.json").write_text(json.dumps(about), encoding="utf-8")
    (found,) = admin.send("GET", "/imports").json()
    assert (found["newer"], found["exported"], found["files"]) == (True, True, [])
    job = _import(admin, "desk-lamp", "Desk lamp", remove=True)
    assert (job["state"], job["error"]) == ("failed", "export_too_new")
    assert admin.send("GET", "/projects").json() == []
    assert (root / "arm.stl").exists(), "nothing was touched"


def test_a_failure_is_told(admin: Browser, monkeypatch: pytest.MonkeyPatch) -> None:
    """The folder is still there to try again."""
    root = _waiting() / "lamp"
    root.mkdir()
    (root / "arm.stl").write_bytes(CUBE)

    def fail(*_parts: object) -> None:
        raise OSError(28, "full")

    with monkeypatch.context() as broken:
        broken.setattr(Path, "rename", fail)
        job = _import(admin, "lamp", "Lamp")
    assert (job["state"], job["error"]) == ("failed", "disk_full")
    assert _import(admin, "lamp", "Lamp again")["state"] == "done"


# Folders that someone else made


def _history(name: str, **told: object) -> Path:
    """A folder with what it says of itself."""
    place = _waiting() / name
    place.mkdir()
    about = {"format": changes.FORMAT, "title": name, **told}
    (place / "_slicebook.json").write_text(json.dumps(about), encoding="utf-8")
    return place


def _candidates(browser: Browser) -> dict[str, dict[str, Any]]:
    answer = browser.send("GET", "/imports")
    assert answer.status_code == 200, answer.text
    return {one["name"]: one for one in answer.json()}


def test_a_history_that_cannot_be_read_hides_no_other_folder(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Too deep, too long, or not even a text: the folder is then an ordinary one."""
    monkeypatch.setattr(imports, "_LONGEST_HISTORY", 200_000)
    for name, told in (
        ("deep", b"[" * 100_000 + b"]" * 100_000),
        ("long", b'{"format": 3, "title": "Long", "x": [' + b"[]," * 100_000 + b"[]]}"),
        ("half", b'{"format": 3, "title": "\\ud83d"}'),
        ("bytes", b"\xff\x00\xff"),
    ):
        place = _waiting() / name
        place.mkdir()
        (place / "_slicebook.json").write_bytes(told)
        (place / "arm.stl").write_bytes(CUBE)
    _history("good")
    found = _candidates(admin)
    assert {name: one["exported"] for name, one in found.items()} == {
        "bytes": False,
        "deep": False,
        "good": True,
        "half": False,
        "long": False,
    }
    assert {"name": "arm.stl", "versions": 1} in found["deep"]["files"]


def test_a_date_that_is_not_one_hides_no_folder(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An archive can say anything of the files that it holds."""
    place = _waiting() / "odd"
    place.mkdir()
    (place / "arm.stl").write_bytes(CUBE)

    class Never(imports.datetime):
        @classmethod
        def fromtimestamp(cls, *_all: object, **_named: object) -> Any:
            raise OverflowError("year is out of range")

    monkeypatch.setattr(imports, "datetime", Never)
    assert _candidates(admin)["odd"]["files"] == [{"name": "arm.stl", "versions": 1}]
    assert _import(admin, "odd", "Odd")["state"] == "done"


def test_a_history_does_not_multiply_its_files(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One file named a thousand times would be copied as many times."""
    versions = [{"number": number, "file": "a.stl"} for number in range(1, 40)]
    place = _history(
        "many",
        files=[{"name": "arm.stl", "versions": versions}],
        photos=[{"file": "photo.jpg"}] * 40,
        notes=[{"file": "note.md"}] * 40,
    )
    for name, content in (
        ("arm.stl/a.stl", CUBE),
        ("_attachments/photo.jpg", picture()),
        ("_notes/note.md", b"Glue"),
    ):
        (place / name).parent.mkdir()
        (place / name).write_bytes(content)
    found = _candidates(admin)["many"]
    assert found["files"] == [{"name": "arm.stl", "versions": 1}]
    assert (found["photos"], found["notes"]) == (1, 1)
    assert (found["missing"], found["beyond"]) == ([], 0)
    # And what is past the most stays, with the history that tells what it is.
    monkeypatch.setattr(imports, "_MOST", 39)
    assert _candidates(admin)["many"]["beyond"] == 80
    _import(admin, "many", "Many", remove=True)
    job = _candidates(admin)["many"]["job"]
    assert (job["state"], job["beyond"]) == ("done", 80)
    assert sorted(path.name for path in place.rglob("*") if path.is_file()) == [
        "_slicebook.json",
        "note.md",
        "photo.jpg",
    ]


def test_a_note_too_long_to_be_one_is_left(admin: Browser, monkeypatch: pytest.MonkeyPatch) -> None:
    """It would be read whole each time that the project is opened."""
    monkeypatch.setattr(imports, "_LONGEST_NOTE", 10)
    listed = [{"file": name} for name in ("bytes.md", "accents.md", "letters.md")]
    place = _history("notes", notes=listed)
    (place / "_notes").mkdir()
    for name, text in (
        ("bytes.md", "a" * 41),
        ("accents.md", "\xe9" * 10),
        ("letters.md", "a" * 11),
    ):
        (place / "_notes" / name).write_text(text, encoding="utf-8")
    job = _import(admin, "notes", "Notes")
    assert job["left"] == ["_notes/bytes.md", "_notes/letters.md"]
    (note,) = _project_named(admin, "Notes")["notes"]
    assert note["title"] == "accents"


def test_long_lists_do_not_keep_everyone_waiting(admin: Browser) -> None:
    """The database lets a single one write, and the lists of a history can have any length."""
    place = _history(
        "lists",
        files=[
            {
                "name": "arm.stl",
                "versions": [
                    {
                        "number": 1,
                        "file": "v001_arm.stl",
                        "sources": [{"name": "arm.stl", "number": 1}] * 50_000,
                    }
                ],
            }
        ],
        photos=[{"file": f"{rank}.jpg"} for rank in range(4)],
        hardware=[{"name": f"Screw {rank}"} for rank in range(20_000)],
        links=[{"title": "a", "url": "https://example.com"}] * 600,
        tags=[f"tag {rank}" for rank in range(1000)],
        prints=[
            {
                "printed_at": "2026-12-01T10:00:00+00:00",
                "result": "success",
                "photos": ["0.jpg", *["other.jpg"] * 50_000],
            }
        ]
        * 10,
    )
    (place / "arm.stl").mkdir()
    (place / "arm.stl" / "v001_arm.stl").write_bytes(CUBE)
    (place / "_attachments").mkdir()
    for rank in range(4):
        (place / "_attachments" / f"{rank}.jpg").write_bytes(picture((64, 40 + rank)))
    started = time.monotonic()
    assert _import(admin, "lists", "Lists")["state"] == "done"
    assert time.monotonic() - started < 30
    project = _project_named(admin, "Lists")
    assert len(project["hardware"]) == 500
    assert len(project["links"]) == 500
    assert len(project["tags"]) == 20
    assert len(project["prints"]) == 10
    assert len(project["files"][0]["versions"][0]["sources"]) == 200


def test_names_that_are_all_the_same_are_told_apart_at_once(admin: Browser) -> None:
    """Thousands of folders with one long name, cut to what a disk takes."""
    place = _waiting() / "same"
    long = "a" * 110
    for rank in range(2000):
        (place / f"{long}{rank}").mkdir(parents=True)
        (place / f"{long}{rank}" / "x.stl").write_bytes(CUBE)
    started = time.monotonic()
    found = _candidates(admin)["same"]
    assert time.monotonic() - started < 20
    assert len(found["files"]) == 2000
