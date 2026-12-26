"""The documentation is right: its examples are taken out of its pages, and run."""

import ast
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

import check_docs
import pytest
from conftest import Browser
from library import CUBE, TALLER, new_project, reload

import slicebook.__main__
import slicebook.integrations
from slicebook import serve
from slicebook.core import backups as update_copies
from slicebook.core import http, limits
from slicebook.core.config import get_settings
from slicebook.integrations import catalogue
from slicebook.metadata import __main__ as readers
from slicebook.metadata import clean
from slicebook.models import LinkPurpose
from slicebook.services import (
    articles,
    backups,
    handovers,
    imports,
    links,
    planned,
    printers,
    sessions,
    shares,
)
from slicebook.services.instance import InstanceSettings
from slicebook.storage import kinds

DOCS = Path(__file__).resolve().parents[2] / "docs"


def _example(page: str, language: str) -> str:
    """The only block of code of a page in this language."""
    text = (DOCS / page).read_text(encoding="utf-8")
    (block,) = re.findall(rf"^```{language}\n(.*?)^```$", text, re.MULTILINE | re.DOTALL)
    return block


def test_links_and_names_are_right(capsys: pytest.CaptureFixture[str]) -> None:
    """Links lead somewhere, and the buttons that pages name exist."""
    assert check_docs.main() == 0, capsys.readouterr().out


def test_a_decision_names_the_one_that_completes_it(tmp_path: Path) -> None:
    """Whoever reads the first has to know that it is not the last word."""
    first = "# First\n\nAccepted.{}\n\n## Context\n"
    second = "# Second\n\nCompletes [1](0001-a.md).\n\n## Context\n"
    (tmp_path / "README.md").write_text("[1](0001-a.md)\n", encoding="utf-8")
    (tmp_path / "0001-a.md").write_text(first.format(""), encoding="utf-8")
    (tmp_path / "0002-b.md").write_text(second, encoding="utf-8")
    assert list(check_docs.forgotten_decisions(tmp_path)) == [
        "0002-b.md: not in docs/adr/README.md",
        "0001-a.md: does not say that 0002-b.md completes it",
    ]
    (tmp_path / "README.md").write_text("[1](0001-a.md) [2](0002-b.md)\n", encoding="utf-8")
    (tmp_path / "0001-a.md").write_text(
        first.format(" Completed by [2](0002-b.md)."), encoding="utf-8"
    )
    assert list(check_docs.forgotten_decisions(tmp_path)) == []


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


def test_a_message_that_changes_is_noticed(monkeypatch: pytest.MonkeyPatch) -> None:
    """One that the page does not have, and one that the interface does not say any more."""
    known = [re.compile(re.escape(one)) for one in ("Wrong password.", "Settings", "Logs")]
    monkeypatch.setattr(check_docs, "labels", lambda _name: known[:1])
    right = "| **Wrong password.** | See **Settings > Logs** |"
    assert list(check_docs.wrong_messages(right, known)) == []
    assert list(check_docs.wrong_messages("| **No such text.** | |", known)) == [
        'does not explain "Wrong password."',
        'the interface has no "No such text"',
    ]


# The lists and the numbers of docs/reference.md, and the lines of docs/messages.md


def _table(page: str, title: str, number: int = 0) -> list[list[str]]:
    """The lines of a table under a title, without its first one."""
    text = (DOCS / page).read_text(encoding="utf-8")
    part = re.split(r"^#+ ", text.partition(f"\n## {title}\n")[2], maxsplit=1, flags=re.MULTILINE)[
        0
    ]
    tables = re.findall(r"(?:^\|.*\|\n)+", part, re.MULTILINE)
    lines = tables[number].splitlines()[2:]
    return [[cell.strip() for cell in line.strip("|").split("|")] for line in lines]


def _codes(text: str) -> set[str]:
    return set(re.findall(r"`([^`]+)`", text))


def test_every_setting_is_in_the_reference() -> None:
    """With its default and its bounds."""
    rows = {
        row[-1].strip("`"): " ".join(row)
        for row in _table("reference.md", "Settings of the server")
    }
    assert rows.keys() == InstanceSettings.model_fields.keys()
    for name, field in InstanceSettings.model_fields.items():
        bounds = [
            getattr(rule, bound, None)
            for rule in field.metadata
            for bound in ("ge", "le", "max_length")
        ]
        for number in (field.default, *bounds):
            if type(number) is int:
                assert re.search(rf"\b{number}\b", rows[name]), f"{name}: {number}"


def test_every_format_is_in_the_reference() -> None:
    """The role that it gets, then what Slicebook does with it."""
    roles = {row[0].strip("*"): _codes(row[1]) for row in _table("reference.md", "File formats")}
    names = {"source": "Source", "mesh": "Mesh", "sliced": "Sliced file"}
    for role, name in names.items():
        known = {one for one, found in kinds._BY_EXTENSION.items() if found == role}
        assert roles[name] == known
    done = {row[0]: _codes(row[1]) for row in _table("reference.md", "File formats", 1)}
    assert done["Shown in three dimensions, measured and compared"] == set(kinds.DRAWN)
    assert done["Cleaned before a visitor gets them"] == clean.EXTENSIONS
    assert done["Refused when the content is something else"] == (
        kinds._ZIP | kinds._TEXT | {".stl", ".step", ".stp", ".bgcode"}
    )
    # The page names SolidWorks and FreeCAD, and not their extensions.
    drawings = {".sldprt", ".sldasm", ".slddrw", ".fcstd"}
    assert done["Time, weight, filaments, plates and settings"] == readers.EXTENSIONS - drawings


@pytest.mark.parametrize(
    ("title", "row", "number"),
    [
        ("Limits", "A piece of a file, by the API", http.MAX_PIECE // 1024**2),
        ("Limits", "Any other request", http.MAX_BODY // 1024**2),
        ("Limits", "Requests", limits.requests._limit),
        ("Limits", "Wrong passwords or codes", limits.accounts._limit),
        ("Limits", "Wrong passwords or codes", limits.accounts._seconds // 60),
        (
            "Limits",
            "Checks of a password, a code or a link, for whoever is not signed in",
            limits.anonymous._limit,
        ),
        ("Limits", "Prints of one line of **To print**", planned.MOST),
        ("Limits", "Of one item in a project", articles.MOST),
        ("Limits", "An imported folder", imports._MOST),
        ("Limits", "A text that becomes a note when it is imported", imports._LONGEST_NOTE // 1000),
        ("How long things last", "A session with **Stay signed in**", sessions.KEPT[0].days),
        ("How long things last", "A session with **Stay signed in**", sessions.KEPT[1].days),
        ("How long things last", "A session without it", sessions.SHORT[1].days),
        (
            "How long things last",
            "The password, before it is asked again for a sensitive action",
            sessions._CONFIRMED.seconds // 60,
        ),
        (
            "How long things last",
            "An invitation",
            links._LIFETIMES[LinkPurpose.INVITE].days,
        ),
        (
            "How long things last",
            "A link for a new password",
            links._LIFETIMES[LinkPurpose.RESET].days,
        ),
        (
            "How long things last",
            "The password of a public link, once typed",
            shares._UNLOCKED // 3600,
        ),
        (
            "How long things last",
            "The address that a slicer gets to open a file",
            handovers.LASTS.seconds // 60,
        ),
        ("How long things last", "The daily copies of the database", backups.KEPT),
        ("How long things last", "The copies made before an update", update_copies.KEPT),
        (
            "How long things last",
            "A print that a printer finished, proposed on the home page",
            printers.OFFERED.days,
        ),
        (
            "How long things last",
            "A cleaned copy of a shared file",
            shares._COPY_LIFE.days,
        ),
    ],
)
def test_the_numbers_of_the_reference_are_right(title: str, row: str, number: int) -> None:
    """Those that the code knows."""
    said = {one[0]: one[1] for one in _table("reference.md", title)}
    assert re.search(rf"\b{number}\b", said[row]), f"{row}: {number}"


def test_every_command_is_in_the_reference() -> None:
    """As their own help gives them, with a username at the end or not."""
    told = {command for row in _table("reference.md", "Commands") for command in _codes(row[0])}
    commands = re.findall(r"^docker exec .+$", slicebook.__main__.__doc__ or "", re.MULTILINE)
    assert commands
    assert {re.sub(r" \[.+", "", command) for command in commands} <= told


def test_every_problem_in_the_logs_is_explained() -> None:
    """What the server writes when something is wrong, and nothing that it does not write."""
    code = Path(slicebook.integrations.__file__).parents[1]
    written = {
        str(node.args[0].value)
        for path in code.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in {"warning", "error"}
        and node.args
        and isinstance(node.args[0], ast.Constant)
    }
    # It comes from the pages of the browser.
    written.add("the interface had a problem")
    told = {line for row in _table("messages.md", "Lines of the logs") for line in _codes(row[0])}
    assert sorted(one for one in written if not any(one.startswith(line) for line in told)) == []
    assert sorted(line for line in told if not any(one.startswith(line) for one in written)) == []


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
def server() -> Iterator[tuple[str, list[tuple[str, str | None]]]]:
    """A pretend Shelf, and what it was asked."""
    asked: list[tuple[str, str | None]] = []

    class Handler(BaseHTTPRequestHandler):
        def _answer(self) -> None:
            asked.append((f"{self.command} {self.path}", self.headers["authorization"]))
            spools = [{"id": 3, "name": "Blue", "material": "PLA", "grams_left": 410}]
            content = json.dumps(spools if self.path == "/spools" else {}).encode()
            self.send_response(200)
            self.send_header("content-length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        do_GET = _answer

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
    admin: Browser, server: tuple[str, list[tuple[str, str | None]]]
) -> None:
    """Its form, its spools, and a print that used one of them."""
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
    (used,) = reload(admin, project)["prints"][0]["spools"]
    assert (used["name"], used["grams"]) == ("Blue", 12.5)
    assert set(asked) == {("GET /spools", "Bearer s3cret")}
