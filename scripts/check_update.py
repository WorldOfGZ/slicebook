"""Check that an image takes over the data of every version that was published.

For each version: start it on empty folders, fill it as people do, stop it, then start the new image
on the same folders. What the API said before must still be said, every file must have the same
content, and who was signed in must still be. A file that is read again must say all that it did.
Nothing here touches another container or its data.

Usage: python scripts/check_update.py slicebook:e2e [0.1.0 0.2.0]

Without a version, all those of CHANGELOG.md. It takes Docker, and the network for the images.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "backend" / "tests" / "fixtures"
PUBLISHED = "ghcr.io/worldofgz/slicebook"
RELEASE = re.compile(r"^## (\d+\.\d+\.\d+) \(", re.MULTILINE)
PASSWORD = "three quiet otters"  # noqa: S105 - of instances that live for a minute
PATIENCE = 90
AT_ONCE = 4
SIGNED_OUT = 401
# A price and a margin, which 0.3.0 kept while it changed what a margin is.
PRICES = {"filament_price": 25, "power": 120, "electricity_price": 0.25, "margin": 50}

type Answer = Any

# What is not the same on purpose, and why.
MOVED = {
    # Says when each thing was last used, and it was.
    "last_used_at",
    "used_at",
    # Files are read again by a version that finds more in them. ``plates`` looks at what matters.
    "details",
    "analysis",
    # Of the version, and not of what people wrote.
    "version",
}


class Problem(Exception):
    """Something that did not survive the update."""


def docker(*options: str) -> str:
    """Run a command of Docker, and give what it says."""
    done = subprocess.run(  # noqa: S603 - the words are ours
        ["docker", *options],  # noqa: S607
        capture_output=True,
        check=False,
        encoding="utf-8",
        # Git Bash on Windows would change the paths of the container.
        env={**os.environ, "MSYS_NO_PATHCONV": "1"},
    )
    if done.returncode:
        raise Problem(f"docker {options[0]}: {(done.stderr or done.stdout).strip()[-600:]}")
    return done.stdout.strip()


def until(ready: Callable[[], bool], what: str) -> None:
    """Wait for something, and give up after a while."""
    end = time.monotonic() + PATIENCE
    while not ready():
        if time.monotonic() > end:
            raise Problem(f"waited {PATIENCE} s in vain: {what}")
        time.sleep(0.3)


class Instance:
    """A container on folders of its own, which stay when another image takes its place."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.address = ""

    def start(self, image: str) -> None:
        """Start an image on the folders, and wait until it answers."""
        folders = [f"--volume={self.name}-{one}:/{one}" for one in ("data", "library")]
        docker("run", "--detach", "--name", self.name, "--publish=127.0.0.1::8020", *folders, image)
        self.address = f"http://{docker('port', self.name, '8020').splitlines()[0]}"
        until(self._answers, f"{image} does not start")

    def _answers(self) -> bool:
        if docker("inspect", "--format={{.State.Running}}", self.name) != "true":
            raise Problem(f"it stopped by itself:\n{self.logs()[-1500:]}")
        try:
            with urlopen(f"{self.address}/api/v1/health", timeout=5):  # noqa: S310 - ours
                return True
        except OSError:
            return False

    def command(self, *words: str) -> str:
        """Run a command of Slicebook, as whoever runs the server."""
        return docker(
            "exec", "--user=1000:1000", self.name, "python", "-m", "slicebook", *words
        ).strip()

    def logs(self) -> str:
        """All that the container said."""
        return docker("logs", self.name)

    def stop(self) -> None:
        """Stop it, and leave its folders."""
        docker("stop", self.name)
        code = docker("inspect", "--format={{.State.ExitCode}}", self.name)
        docker("rm", self.name)
        if code != "0":
            raise Problem(f"it stopped with an error: {code}")

    def clean(self) -> None:
        """Leave nothing behind."""
        docker("rm", "--force", self.name)
        docker("volume", "rm", "--force", f"{self.name}-data", f"{self.name}-library")


class Person:
    """Someone who uses the API, with the cookie of a browser or with a token."""

    def __init__(self, instance: Instance, token: str = "") -> None:
        self._instance = instance
        self._token = token
        self._cookie = ""
        self._csrf = ""

    def raw(self, method: str, path: str, body: Answer = None) -> bytes:
        """Ask for something, and give the answer as it is."""
        plain = isinstance(body, bytes)
        headers = {
            "Content-Type": "application/octet-stream" if plain else "application/json",
            "X-CSRF-Token": self._csrf,
            "Cookie": self._cookie,
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        data = body if plain or body is None else json.dumps(body).encode()
        address = self._instance.address + (path if path.startswith("/s/") else f"/api/v1{path}")
        request = Request(address, data, headers, method=method)  # noqa: S310 - ours
        try:
            with urlopen(request, timeout=60) as answer:  # noqa: S310
                if cookie := answer.headers.get("Set-Cookie"):
                    self._cookie = cookie.partition(";")[0]
                return answer.read()
        except HTTPError as exc:
            said = exc.read().decode(errors="replace")[:300]
            raise Problem(f"{method} {path}: {exc.code} {said}") from exc

    def ask(self, method: str, path: str, body: Answer = None) -> Answer:
        """Ask for something, and read the answer."""
        content = self.raw(method, path, body)
        found = json.loads(content) if content else None
        if isinstance(found, dict) and found.get("csrf_token"):
            self._csrf = found["csrf_token"]
        return found

    def get(self, path: str) -> Answer:
        """Read something."""
        return self.ask("GET", path)

    def send(self, project: str, content: bytes) -> str:
        """Send a file, and give the identifier of what arrived."""
        upload = self.ask("POST", f"{project}/uploads", {"size": len(content)})
        self.ask("PUT", f"{project}/uploads/{upload['id']}?offset=0", content)
        return upload["id"]

    def add(self, project: str, name: str, content: bytes, comment: str = "") -> Answer:
        """Send a version of a file."""
        body = {"upload_id": self.send(project, content), "name": name, "comment": comment}
        return self.ask("POST", f"{project}/files", body)


def solid(height: int) -> bytes:
    """An object that slicers accept, taller each time."""
    corners = [(0, 0, 0), (20, 0, 0), (0, 20, 0), (0, 0, height)]
    faces = [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)]
    lines = ["solid arm"]
    for face in faces:
        points = [f"vertex {x} {y} {z}" for x, y, z in (corners[one] for one in face)]
        lines += ["facet normal 0 0 0", "outer loop", *points, "endloop", "endfacet"]
    return "\n".join([*lines, "endsolid arm", ""]).encode()


def fill(instance: Instance, version: tuple[int, ...]) -> tuple[Person, Person, Person, str]:
    """Do what people do: an account, a project with all it can hold, a link, the trash."""
    owner = Person(instance)
    account = {"username": "alex", "password": PASSWORD}
    owner.ask("POST", "/setup", {"code": instance.command("setup-code"), **account})
    settings = {"trash_days": 45, "audit_days": 60}
    # Since 0.4.0, nobody shares before an administrator allows it.
    sharing = {"public_sharing": True} if version >= (0, 4, 0) else {}
    owner.ask("PUT", "/settings", {**settings, **sharing})
    owner.ask("PUT", "/integrations/cost", {"enabled": True, "settings": PRICES})

    invitation = owner.ask("POST", "/links", {"role": "member"})
    guest = Person(instance)
    newcomer = {"username": "sam", "password": PASSWORD}
    guest.ask("POST", "/links/join", {"secret": _secret(invitation), **newcomer})

    about = {"title": "Desk lamp", "description": "For the workshop", "tags": ["petg", "lamp"]}
    project = f"/projects/{owner.ask('POST', '/projects', about)['id']}"
    arm = owner.add(project, "arm.stl", solid(30), "First draft")
    owner.add(project, "arm.stl", solid(44), "Taller")
    plate = owner.add(project, "plate.gcode", _fixture("snapmaker-orca-2.4.3.gcode"))
    owner.add(project, "scene.3mf", _fixture("snapmaker-orca-2.4.2.3mf"))
    owner.add(project, "base.gcode.3mf", _fixture("bambu-studio-2.9.2.gcode.3mf"))
    origin = {"sources": [{"file_id": arm["id"], "number": 2}]}
    owner.ask("PUT", f"{project}/files/{plate['id']}/versions/1/sources", origin)
    owner.ask("PUT", f"{project}/files/{arm['id']}/color", {"color": "#2f6f8f"})
    until(lambda: _all_read(owner, project), "files are not read")

    note = owner.ask("POST", f"{project}/notes", {"title": "Assembly", "content": "Glue it"})
    changed = {"title": "Assembly", "content": "Screw it", "revision": note["revision"]}
    owner.ask("PUT", f"{project}/notes/{note['id']}", changed)
    owner.ask("POST", f"{project}/links", {"title": "Model", "url": "https://example.com/lamp"})
    picture = (ROOT / "docs" / "images" / "phone-home.webp").read_bytes()
    printed = {
        "result": "success",
        "version": {"file_id": plate["id"], "number": 1},
        "printer": "Snapmaker U1",
        "seconds": 5400,
        "grams": 42.5,
        "notes": "Slow first layer",
    }
    good = owner.ask("POST", f"{project}/prints", printed)
    failed = {**printed, "result": "failed", "cause": "adhesion", "notes": ""}
    owner.ask("POST", f"{project}/prints", failed)
    shown = {"upload_id": owner.send(project, picture), "caption": "Done"}
    owner.ask("POST", f"{project}/photos", {**shown, "print_id": good["id"]})
    if version >= (0, 3, 0):
        _fill_more(owner, project, arm["id"])

    owner.ask("PUT", f"{project}/members", {"username": "sam", "role": "editor"})
    share = owner.ask("POST", f"{project}/shares", {"name": "For Kim", "days": 30})
    token = owner.ask("POST", "/me/tokens", {"name": "Script", "scope": "write"})
    spare = owner.add(project, "spare.stl", solid(12))
    owner.ask("DELETE", f"{project}/files/{spare['id']}")
    old = owner.ask("POST", "/projects", {"title": "Old idea"})
    owner.add(f"/projects/{old['id']}", "idea.stl", solid(8))
    owner.ask("DELETE", f"/projects/{old['id']}")
    return owner, guest, Person(instance, token["secret"]), f"/s/{_secret(share)}/data"


def send_every_slicer(owner: Person) -> str:
    """The real files that the tests have, in a project of their own.

    A newer version may find a weight in them, and give another cost: only what is lost matters.
    """
    project = f"/projects/{owner.ask('POST', '/projects', {'title': 'Every slicer'})['id']}"
    for path in sorted(FIXTURES.iterdir()):
        owner.add(project, path.name, path.read_bytes())
    until(lambda: _all_read(owner, project), "the files of every slicer are not read")
    return project


def of_every_slicer(owner: Person, project: str) -> dict[str, Answer]:
    """What people see of their plates."""
    found = {}
    for file in owner.get(project)["files"]:
        at = f"{project}/files/{file['id']}/versions/1"
        found[file["name"]] = plates(file["versions"][0], _pictures(owner, at))
    return found


def erase(owner: Person, project: str) -> None:
    """Leave the instance as it was before these files."""
    # The proof of a session changed with the session itself, once 0.1.0 is updated.
    owner.get("/session")
    before = {entry["id"] for entry in owner.get("/trash")}
    owner.ask("DELETE", project)
    for entry in owner.get("/trash"):
        if entry["id"] not in before:
            owner.ask("DELETE", f"/trash/{entry['id']}")


def poorer(owner: Person) -> Iterator[str]:
    """What the files said before they were read again, and do not say any more."""
    for file in owner.get("/library/losses")["files"]:
        for one in file["lost"]:
            plate = f" of plate {one['plate']}" if one["plate"] else ""
            yield f"{file['file']} does not say any more: {one['what']}{plate}"


def _secret(link: Answer) -> str:
    """The end of the address of an invitation or of a public link."""
    return re.split(r"[/#=]", link["path"])[-1]


def _fill_more(owner: Person, project: str, arm: str) -> None:
    """What came with 0.3.0."""
    owner.ask("PUT", f"{project}/files/{arm}/good", {"number": 1})
    owner.ask("PATCH", f"{project}/files/{arm}", {"quantity": 4})
    owner.ask("POST", f"{project}/hardware", {"name": "M3 screw", "quantity": 8, "price": 0.05})
    content = solid(21)
    upload = owner.ask("POST", "/waiting/uploads", {"size": len(content)})
    owner.ask("PUT", f"/waiting/uploads/{upload['id']}?offset=0", content)
    owner.ask("POST", "/waiting", {"upload_id": upload["id"], "name": "hook.stl"})


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _all_read(person: Person, project: str) -> bool:
    files = person.get(project)["files"]
    return all(one["analysis"] != "pending" for file in files for one in file["versions"])


def plates(version: Answer, picture: Callable[[int], bytes]) -> dict[str, Answer]:
    """What people see of the plates of a version: the time, the weight, and the picture itself.

    Not what the picture looks like: a version may draw it larger. It has to be there, and to open.
    """
    found = {}
    for one in (version["details"] or {}).get("plates", []):
        said = {name: one[name] for name in ("seconds", "grams") if one[name]}
        if one["picture"] and picture(one["number"]).startswith(b"RIFF"):
            said["picture"] = True
        found[str(one["number"])] = said
    return found


def seen(owner: Person, guest: Person, link: str, paths: list[str]) -> dict[str, Answer]:
    """All that people read, and a fingerprint of all that they can download."""
    found = {path: owner.get(path) for path in paths}
    found["as sam"] = guest.get("/projects")
    found["public"] = guest.get(link)
    for project in found["/projects"]:
        path = f"/projects/{project['id']}"
        whole = found[path] = owner.get(path)
        found[f"{path}/shares"] = owner.get(f"{path}/shares")
        for file in whole["files"]:
            for one in file["versions"]:
                at = f"{path}/files/{file['id']}/versions/{one['number']}"
                content = owner.raw("GET", f"{at}/content")
                found[f"{at}/content"] = hashlib.sha256(content).hexdigest()
                found[f"{at}/plates"] = plates(one, _pictures(owner, at))
        for photo in whole["photos"]:
            at = f"{path}/photos/{photo['id']}/content"
            found[at] = hashlib.sha256(owner.raw("GET", at)).hexdigest()
    return found


def _pictures(owner: Person, version: str) -> Callable[[int], bytes]:
    return lambda plate: owner.raw("GET", f"{version}/picture?plate={plate}")


def lost(before: Answer, after: Answer, path: str = "") -> Iterator[str]:
    """What was said and is not any more. New things may be said, also where nothing was."""
    if before is None or before == []:
        return
    if isinstance(before, dict) and isinstance(after, dict):
        for name, value in _margin_apart(before).items():
            if name in MOVED:
                continue
            if name not in after:
                yield f"{path}.{name} is gone"
            else:
                yield from lost(value, after[name], f"{path}.{name}")
    elif isinstance(before, list) and isinstance(after, list) and len(before) == len(after):
        for index, (old, new) in enumerate(zip(before, after, strict=True)):
            yield from lost(old, new, f"{path}[{index}]")
    elif before != after:
        yield f"{path}: {json.dumps(before)[:200]} became {json.dumps(after)[:200]}"


def _margin_apart(said: dict[str, Answer]) -> dict[str, Answer]:
    """A cost as 0.3.0 says it: the margin left it, and no price moved (docs/adr/0025)."""
    parts = said.get("parts")
    if not isinstance(parts, dict) or "margin" not in parts:
        return said
    others = {name: value for name, value in parts.items() if name != "margin"}
    price = said["total"]
    cost = round(price - parts["margin"], 2)
    return {**said, "parts": others, "total": cost, "sale": {"price": price}}


def check(image: str, version: str) -> list[str]:
    """Update one version, and give what went wrong."""
    number = tuple(int(part) for part in version.split("."))
    instance = Instance(f"slicebook-update-{os.getpid()}-{version}")
    paths = ["/me", "/projects", "/prints", "/shares", "/trash", "/me/tokens", "/users"]
    paths += ["/settings", "/recent-files", "/search?q=lamp"]
    if number >= (0, 3, 0):
        paths += ["/waiting", "/hardware"]
    try:
        instance.start(f"{PUBLISHED}:{version}")
        owner, guest, script, link = fill(instance, number)
        before = seen(owner, guest, link, paths)
        others = send_every_slicer(owner)
        known = of_every_slicer(owner, others)
        instance.stop()

        instance.start(image)
        for path in [others, *(f"/projects/{project['id']}" for project in before["/projects"])]:
            until(lambda at=path: _all_read(owner, at), "files are not read again")
        problems = list(poorer(owner))
        problems += lost(known, of_every_slicer(owner, others), "plates")
        erase(owner, others)
        problems += lost(before, seen(owner, guest, link, paths))
        problems += _still_works(instance, script, before["/projects"][0]["id"])
        instance.stop()
        return problems
    except Problem as exc:
        return [str(exc)]
    finally:
        instance.clean()


def _still_works(instance: Instance, script: Person, project_id: str) -> Iterator[str]:
    """What people do next: sign in, send a version, and ask whether the library is whole."""
    someone = Person(instance)
    someone.ask("POST", "/session", {"username": "alex", "password": PASSWORD})
    script.add(f"/projects/{project_id}", "arm.stl", solid(50), "After the update")
    # It ends with an error when a file needs someone.
    instance.command("check-library")
    for line in instance.logs().splitlines():
        if re.search(r'"level": "(error|critical)"', line):
            yield f"in the logs: {line[:400]}"


def published() -> list[str]:
    """The versions of the changelog, from the first one."""
    return RELEASE.findall((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))[::-1]


def main(image: str, *versions: str) -> int:
    """Update every version, a few at once, and say what each one lost."""
    chosen = versions or tuple(published())
    failed = False
    with ThreadPoolExecutor(AT_ONCE) as several:
        for version, problems in zip(
            chosen, several.map(lambda one: check(image, one), chosen), strict=True
        ):
            print(f"{'FAIL ' if problems else 'ok   '} from {version}")
            for problem in problems:
                failed = True
                print(f"      {problem}")
    return int(failed)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
