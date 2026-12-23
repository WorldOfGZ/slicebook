"""The documentation is right: its examples are taken out of its pages, and run."""

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import check_docs
import pytest
from conftest import Browser
from library import CUBE, TALLER, new_project, reload

import slicebook.integrations
from slicebook import serve
from slicebook.core.config import get_settings
from slicebook.integrations import catalogue

DOCS = Path(__file__).resolve().parents[2] / "docs"


def _example(page: str, language: str) -> str:
    """The only block of code of a page in this language."""
    text = (DOCS / page).read_text(encoding="utf-8")
    (block,) = re.findall(rf"^```{language}\n(.*?)^```$", text, re.MULTILINE | re.DOTALL)
    return block


def test_links_and_names_are_right(capsys: pytest.CaptureFixture[str]) -> None:
    """Links lead somewhere, and the buttons that pages name exist."""
    assert check_docs.main() == 0, capsys.readouterr().out


def test_long_dashes_are_found_in_comments(tmp_path: Path) -> None:
    """In any language and in the changelog, but not in what is installed or built."""
    for name in (*check_docs.WRITTEN_AT_THE_ROOT, "backend/right.py", "frontend/node_modules/a.js"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("# A plain comment - with a hyphen\n", encoding="utf-8")
    assert list(check_docs.fancy_lines(tmp_path)) == []
    wrong = {
        "CHANGELOG.md": "- New \u2014 and shiny\n",
        "backend/wrong.py": "size = 1\n# From 1 \u2013 2\n",
        "frontend/src/Wrong.vue": "<!-- Wait\u2026 -->\n",
        "frontend/node_modules/a.js": "// Not ours \u2014 at all\n",
        "backend/.cache/README.md": "Not ours \u2014 either\n",
    }
    for name, text in wrong.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    found = [line.partition(": ")[0] for line in check_docs.fancy_lines(tmp_path)]
    assert found == ["CHANGELOG.md:1", "backend/wrong.py:2", "frontend/src/Wrong.vue:1"]


# The script of docs/api.md


@pytest.fixture
def address(admin: Browser) -> Iterator[str]:
    """The same instance, on a real port."""
    server = serve._Server(serve.configuration())
    with serve.listening_socket(port=0) as listening:
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listening]})
        thread.start()
        try:
            while not server.started:
                assert thread.is_alive()
                time.sleep(0.05)
            yield f"http://127.0.0.1:{listening.getsockname()[1]}"
        finally:
            server.should_exit = True
            thread.join(10)


def test_the_script_sends_a_file(admin: Browser, address: str, tmp_path: Path) -> None:
    """The first time makes the project, the second one adds a version."""
    script, file = tmp_path / "send.py", tmp_path / "arm.stl"
    script.write_text(_example("api.md", "python"), encoding="utf-8")
    token = admin.send("POST", "/me/tokens", {"name": "script", "scope": "write"}).json()["secret"]
    said = []
    for content in (CUBE, TALLER):
        file.write_bytes(content)
        done = subprocess.run(  # noqa: S603 - our own example
            [sys.executable, str(script), address, "Desk lamp", str(file)],
            env={**os.environ, "SLICEBOOK_TOKEN": token},
            capture_output=True,
            text=True,
            check=False,
        )
        said.append(done.stdout.strip() or done.stderr)
    assert said == ["arm.stl, version 1", "arm.stl, version 2"]
    (project,) = admin.send("GET", "/projects").json()
    assert project["title"] == "Desk lamp"


# The projects of docs/examples


def test_the_examples_can_be_imported(admin: Browser) -> None:
    """Every file that they name is there, and the history comes with it."""
    examples = DOCS / "examples" / "library"
    shutil.copytree(examples, get_settings().library_dir / "_import")
    waiting = admin.send("GET", "/imports").json()
    assert len(waiting) == len(list(examples.iterdir()))
    for one in waiting:
        about = json.loads((examples / one["name"] / "_slicebook.json").read_text(encoding="utf-8"))
        assert one["exported"] is True
        assert {file["name"]: file["versions"] for file in one["files"]} == {
            file["name"]: len(file["versions"]) for file in about["files"]
        }
        assert one["notes"] == len(about["notes"])
    admin.send("POST", "/imports", {"name": "camera-mount", "title": "Camera mount"})
    for _ in range(200):
        (project, *_others) = admin.send("GET", "/projects").json() or [{"id": None}]
        found = admin.send("GET", f"/projects/{project['id']}").json() if project["id"] else {}
        sliced = [file for file in found.get("files", []) if file["name"] == "arm.gcode"]
        if sliced and sliced[0]["versions"][0]["analysis"] == "done" and found["prints"]:
            break
        time.sleep(0.05)
    else:
        raise AssertionError("never imported")
    (plate,) = sliced[0]["versions"][0]["details"]["plates"]
    assert (plate["seconds"], plate["grams"], plate["picture"]) == (8280, 38.4, True)
    assert {one["result"] for one in found["prints"]} == {"success", "partial"}


# The integration of docs/dev/integrations.md


@pytest.fixture
def shelf(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """The example, put where the page says."""
    page = "dev/integrations.md"
    folder = tmp_path / "integrations" / "shelf"
    (folder / "locales").mkdir(parents=True)
    (folder / "__init__.py").write_text("", encoding="utf-8")
    for name, language in (
        ("manifest.toml", "toml"),
        ("integration.py", "python"),
        ("locales/en.json", "json"),
        ("locales/fr.json", "json"),
    ):
        (folder / name).write_text(_example(page, language), encoding="utf-8")
    monkeypatch.setattr(catalogue, "_ROOT", folder.parent)
    monkeypatch.setattr(
        slicebook.integrations,
        "__path__",
        [*slicebook.integrations.__path__, str(folder.parent)],
    )
    catalogue.manifests.cache_clear()
    catalogue.texts.cache_clear()
    yield
    catalogue.manifests.cache_clear()
    catalogue.texts.cache_clear()
    sys.modules.pop("slicebook.integrations.shelf.integration", None)
    sys.modules.pop("slicebook.integrations.shelf", None)


@pytest.fixture
def server() -> Iterator[tuple[str, list[tuple[str, Any, str | None]]]]:
    """A pretend Shelf, and what it was asked."""
    asked: list[tuple[str, Any, str | None]] = []

    class Handler(BaseHTTPRequestHandler):
        def _answer(self) -> None:
            size = int(self.headers.get("content-length", 0))
            body = json.loads(self.rfile.read(size)) if size else None
            asked.append((f"{self.command} {self.path}", body, self.headers["authorization"]))
            spools = [{"id": 3, "name": "Blue", "material": "PLA", "grams_left": 410}]
            content = json.dumps(spools if self.path == "/spools" else {}).encode()
            self.send_response(200)
            self.send_header("content-length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        do_GET = do_PUT = _answer

        def log_message(self, format: str, *args: object) -> None:
            """Say nothing."""

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as running:
        thread = threading.Thread(target=running.serve_forever)
        thread.start()
        yield f"http://127.0.0.1:{running.server_address[1]}", asked
        running.shutdown()
        thread.join()


@pytest.mark.usefixtures("shelf")
def test_the_example_of_an_integration_works(
    admin: Browser, server: tuple[str, list[tuple[str, Any, str | None]]]
) -> None:
    """Its form, its spools, and a print that takes filament from one of them."""
    address, asked = server
    (found,) = admin.send("GET", "/integrations").json()
    assert (found["id"], found["outgoing"]) == ("shelf", True)
    assert [(one["name"], one["kind"], one["required"]) for one in found["fields"]] == [
        ("address", "url", True),
        ("token", "secret", False),
    ]
    assert {"name", "summary", "help", "address", "token"} <= found["texts"]["en"].keys()
    body = {"enabled": True, "settings": {"address": address, "token": "s3cret"}}
    assert admin.send("PUT", "/integrations/shelf", body).json()["state"]["problem"] is None
    (spool,) = admin.send("GET", "/spools").json()
    assert (spool["name"], spool["left"], spool["source"]) == ("Blue", 410, "Shelf")
    project = new_project(admin)
    written = {"result": "success", "spools": [{"id": "3", "grams": 12.5}]}
    admin.send("POST", f"/projects/{project['id']}/prints", written)
    assert reload(admin, project)["prints"][0]["spools"][0]["told"] == "yes"
    assert asked[-1] == ("PUT /spools/3/used", {"grams": 12.5}, "Bearer s3cret")
