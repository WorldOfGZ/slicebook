"""Who designed a model and under which licence: files only propose what someone then writes."""

import io
import zipfile
from collections.abc import Callable
from typing import Any

import pytest
from conftest import Browser
from fastapi.testclient import TestClient
from library import CUBE, add_version, allow_sharing, manifest, new_project, refused, reload

from slicebook.metadata.credits import named
from slicebook.services import isolated

CREDIT = {
    "designer": "Marie",
    "license": "CC BY 4.0",
    "origin": "https://example.com/models/12",
}


def _model(**texts: str) -> bytes:
    """A 3MF with this heading."""
    said = "".join(f'<metadata name="{name}">{text}</metadata>' for name, text in texts.items())
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as archive:
        archive.writestr("3D/3dmodel.model", f"<model>{said}<resources></resources></model>")
    return content.getvalue()


def _credit(project: dict[str, Any]) -> dict[str, Any]:
    return {name: project[name] for name in CREDIT}


def _proposed(browser: Browser, project: dict[str, Any]) -> Any:
    return browser.send("GET", f"/projects/{project['id']}/credits").json()


def test_a_credit_is_written_and_forgotten(admin: Browser) -> None:
    """One field at a time, or all of them with the project."""
    nobody = dict.fromkeys(CREDIT, "")
    project = new_project(admin)
    assert _credit(project) == nobody
    path = f"/projects/{project['id']}"
    assert _credit(admin.send("PATCH", path, CREDIT).json()) == CREDIT
    assert manifest(project) | CREDIT == manifest(project)
    changed = admin.send("PATCH", path, {"license": "", "title": "Lamp"}).json()
    assert _credit(changed) == CREDIT | {"license": ""}
    assert _credit(new_project(admin, "Vase", **CREDIT)) == CREDIT
    assert _credit(reload(admin, project)) == CREDIT | {"license": ""}


@pytest.mark.parametrize("origin", ["javascript:alert(1)", "ftp://example.com", "http://", "a b"])
def test_an_origin_is_the_address_of_a_page(admin: Browser, origin: str) -> None:
    """Nothing that a click could run: everybody with a public link sees it."""
    project = new_project(admin)
    answer = admin.send("PATCH", f"/projects/{project['id']}", {"origin": origin})
    assert answer.status_code == 422


def test_a_public_link_names_who_designed_it(admin: Browser, client: TestClient) -> None:
    """Also when it only gives a file: the licence goes with it."""
    project = new_project(admin, **CREDIT)
    file = add_version(admin, project).json()
    version = {"file_id": file["id"], "number": 1}
    allow_sharing()
    for body in ({}, {"extras": False}, {"version": version}):
        path = admin.send("POST", f"/projects/{project['id']}/shares", body).json()["path"]
        assert _credit(client.get(f"{path}/data").json()) == CREDIT


def test_files_propose_and_decide_nothing(admin: Browser, invite: Callable[..., Browser]) -> None:
    """What they say is read when someone asks, each answer once."""
    project = new_project(admin)
    says = {"Designer": " Marie  Curie ", "License": "BY-NC-SA"}
    add_version(admin, project, "arm.3mf", _model(**says))
    add_version(admin, project, "copy.3mf", _model(**says))
    add_version(admin, project, "base.3mf", _model(LicenseTerms="Do what you want"))
    add_version(admin, project, "silent.3mf", _model(Title="Lamp"))
    add_version(admin, project, "broken.3mf", b"not an archive")
    add_version(admin, project, "arm.stl", CUBE)
    assert _proposed(admin, project) == [
        {"file": "arm.3mf", "designer": "Marie Curie", "license": "CC BY-NC-SA 4.0"},
        {"file": "base.3mf", "designer": "", "license": "Do what you want"},
    ]
    after = reload(admin, project)
    assert _credit(after) == dict.fromkeys(CREDIT, "")
    assert "Marie" not in str(after)
    assert "Marie" not in str(manifest(project))
    reader = invite("reader")
    member = {"username": "reader", "role": "viewer"}
    admin.send("PUT", f"/projects/{project['id']}/members", member)
    assert reader.send("GET", f"/projects/{project['id']}/credits").status_code == 403


def test_without_an_answer_it_is_typed(admin: Browser, monkeypatch: pytest.MonkeyPatch) -> None:
    """No file, a disk that keeps one to itself, or a file that is a trap."""
    project = new_project(admin)
    assert _proposed(admin, project) == []
    add_version(admin, project, "arm.3mf", _model(Designer="Marie"))
    with refused("v001_arm.3mf"):
        assert _proposed(admin, project) == []

    def fail(*_arguments: str, **_named: object) -> bytes:
        raise isolated.Failed

    monkeypatch.setattr(isolated, "run", fail)
    assert _proposed(admin, project) == []


def test_only_some_files_are_opened(admin: Browser, monkeypatch: pytest.MonkeyPatch) -> None:
    """A project of a hundred parts does not make anyone wait."""
    monkeypatch.setattr("slicebook.services.credits._MOST_FILES", 2)
    project = new_project(admin)
    for name in ("Ada", "Marie", "Rosalind"):
        add_version(admin, project, f"{name}.3mf", _model(Designer=name))
    assert [one["designer"] for one in _proposed(admin, project)] == ["Ada", "Marie"]


@pytest.mark.parametrize(
    ("written", "read"),
    [
        ("BY", "CC BY 4.0"),
        ("by-nc-nd", "CC BY-NC-ND 4.0"),
        ("CC-BY-SA-3.0", "CC BY-SA 3.0"),
        ("CC BY 4.0", "CC BY 4.0"),
        ("CC0", "CC0 1.0"),
        ("CC0-1.0", "CC0 1.0"),
        ("Standard  Digital File License", "Standard Digital File License"),
        ("", ""),
        ("x" * 300, "x" * 80),
    ],
)
def test_a_licence_has_one_name(written: str, read: str) -> None:
    """Whatever the site or the program that wrote it."""
    assert named(written) == read


def test_a_designer_is_searched(admin: Browser) -> None:
    """To find again everything from the same person."""
    new_project(admin, **CREDIT)
    new_project(admin, "Vase")
    (found,) = admin.send("GET", "/search?q=marie").json()
    assert (found["title"], found["excerpt"]) == ("Desk lamp", "Marie")
