"""Check what the weekly update of the libraries changed, and write its pull request.

An assistant does the update, next to packages that were just published and whose notes anyone may
have written. So nothing that it gives is trusted: neither the files, nor what it says of them. The
versions and their dates are read here, and its sentences lose all that could be a link or a call.

Usage, from the root of the repository, once the changes are in the index (git add -A):
    python scripts/dependency_update.py <commit>
        Checks the files that changed since this commit, and says what moved.
    RESULT='{...}' python scripts/dependency_update.py <commit> <page.md>
        Also reads what the assistant answered, writes the text of the pull request or of the issue
        in the file, and prints its title.

Fails without repeating what it refused: the logs are public.
"""

import json
import os
import re
import subprocess
import sys
import urllib.request
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

# A version waits this long before it is taken, so that a stolen package is found by others first.
# .github/workflows/dependencies.yml gives the same number to uv and npm.
DELAY = 5

CHOSEN = ("backend/requirements.txt", "backend/requirements-dev.txt")
LOCKED = ("backend/requirements.lock", "backend/requirements-dev.lock")
# The folders of JavaScript, and who uses what they install besides us.
JAVASCRIPT = {"frontend": "interface", "e2e": "e2e"}
# Made from the others by a command, or read by people only.
WRITTEN = {"docs/openapi.json", "frontend/src/api/schema.d.ts", "docs/dev/dependency-pins.md"}
LISTS = {
    *CHOSEN,
    *LOCKED,
    *(f"{at}/{n}" for at in JAVASCRIPT for n in ("package.json", "package-lock.json")),
}
# A library that changes its ways may ask for a line there. Never the tests, which judge the update.
CODE = re.compile(
    r"backend/slicebook/(?:\w+/)*\w+\.py|frontend/(?:src|share)/(?:[\w-]+/)*[\w-]+\.(?:css|ts|vue)"
)

STATUSES = ("updated", "stuck", "none")
TITLE_STUCK = "The weekly update of the libraries needs a hand"
LONGEST = 1200
MOST = 80

_NAME = r"(?:@[a-z0-9~._-]+/)?[A-Za-z0-9~._-]+"
_VERSION = r"\d[0-9A-Za-z.+!-]*"
_PIN = re.compile(rf"^({_NAME})(?:\[[\w,-]+\])?==({_VERSION})(?=[\s;\\]|$)", re.MULTILINE)
# All that uv writes in a lock file: no other index, address nor option.
_LOCK_LINE = re.compile(
    rf"#.*|\s+#.*|{_NAME}(?:\[[\w,-]+\])?=={_VERSION}(?: ; [^\\]+)?(?: \\)?"
    r"|    --hash=sha256:[0-9a-f]{64}(?: \\)?|"
)
# In what json.dumps writes: a value, and never the name of a library that begins with a number.
_RANGE = re.compile(rf"(?<=[~^\"]){_VERSION}(?=\"(?!:))")
_SECRET = re.compile(r"sk-ant-|github_pat_|gh[opsur]_[a-z0-9]{16}|private key-----", re.IGNORECASE)
_UNSEEN = re.compile(
    r"[\x00-\x1f\x7f-\xa0\u1680\u2000-\u200f\u2028-\u202f\u205f-\u206f\u3000\ufeff]"
)
# What GitHub makes a link of, or calls someone with: addresses, names, issues and commits.
_LIVE = re.compile(
    r"://|www\.|@|#\d|\bGH-\d|(?<![0-9a-z])(?=[a-z]*\d)[0-9a-f]{7,40}(?![0-9a-z])", re.IGNORECASE
)
_MARKUP = re.compile(r"([\\`*_{}\[\]<>#|~&$])")


class RefusedError(Exception):
    """Nothing is published. The message says why, and never what was in it."""


@dataclass(frozen=True)
class Move:
    """A library whose version is not the same any more."""

    name: str
    place: str
    before: tuple[str, ...]
    after: tuple[str, ...]
    chosen: bool
    python: bool

    @property
    def back(self) -> bool:
        """Whether it went to an older version."""
        return bool(self.before and self.after) and _order(self.after[-1]) < _order(self.before[-1])


def _order(version: str) -> list[int]:
    return [int(number) for number in re.findall(r"\d+", version)]


def _git(*command: str) -> str:
    done = subprocess.run(  # noqa: S603 - our own command
        ["git", *command],  # noqa: S607 - the one of the runner
        capture_output=True,
        check=False,
    )
    if done.returncode:
        raise RefusedError(f"git {command[0]} failed")
    return done.stdout.decode("utf-8", "replace")


def changed(base: str) -> list[str]:
    """The files that changed, all of them among those that an update may touch."""
    raw = _git("diff", "--cached", "--raw", "--no-renames", "-z", base).split("\0")
    paths = []
    for about, path in zip(raw[::2], raw[1::2], strict=False):
        before, after, *_, status = about.lstrip(":").split()
        if path not in LISTS | WRITTEN and not CODE.fullmatch(path):
            raise RefusedError("a file changed that an update has no reason to touch")
        if status != "M" or before != after:
            raise RefusedError("a file was added, removed, or is not of the same kind any more")
        paths.append(path)
    return paths


def _same_but_versions(before: str, after: str, versions: re.Pattern[str]) -> bool:
    return versions.sub("*", before) == versions.sub("*", after)


def check_chosen(before: str, after: str) -> None:
    """A list of Python written by hand keeps its lines: only the versions move."""
    if not _same_but_versions(before, after, re.compile(rf"(?<===){_VERSION}(?=[\s;]|$)")):
        raise RefusedError("a list of Python changed by more than its versions")


def check_package(before: str, after: str) -> None:
    """Neither a new library, nor a command that would run on our computers."""
    lists = ("dependencies", "devDependencies", "overrides")
    old, new = json.loads(before), json.loads(after)
    for name in lists:
        texts = [json.dumps(part.pop(name, {}), indent=1) for part in (old, new)]
        if not _same_but_versions(texts[0], texts[1], _RANGE):
            raise RefusedError("a list of JavaScript changed by more than its versions")
    if old != new:
        raise RefusedError("a package.json changed outside of its lists")


def check_python_lock(text: str) -> None:
    """Every package comes from the usual index, with its fingerprints."""
    if not all(_LOCK_LINE.fullmatch(line) for line in text.splitlines()):
        raise RefusedError("a lock file of Python holds something else than packages")


def check_javascript_lock(text: str) -> None:
    """Every package comes from the registry, under its own name and version."""
    for path, package in _packages(text).items():
        name, version = _name(path), str(package.get("version"))
        if not re.fullmatch(_NAME, name) or not re.fullmatch(_VERSION, version):
            raise RefusedError("a package has a strange name or version")
        address = f"https://registry.npmjs.org/{name}/-/{name.rpartition('/')[2]}-{version}.tgz"
        if package.get("resolved") != address or "name" in package:
            raise RefusedError("a package does not come from where its name says")
        if not str(package.get("integrity")).startswith("sha512-"):
            raise RefusedError("a package has no fingerprint")


def _packages(lock: str) -> dict[str, dict[str, Any]]:
    return {path: package for path, package in json.loads(lock)["packages"].items() if path}


def _name(path: str) -> str:
    return path.rpartition("node_modules/")[2]


def _pins(text: str) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for name, version in _PIN.findall(text):
        found.setdefault(name.lower().replace("_", "-"), set()).add(version)
    return found


def _versions(lock: str) -> tuple[dict[str, set[str]], set[str]]:
    """The versions of every package of JavaScript, and the names of those that people receive."""
    found: dict[str, set[str]] = {}
    runs = set()
    for path, package in _packages(lock).items():
        found.setdefault(_name(path), set()).add(package["version"])
        if not any(package.get(why) for why in ("dev", "devOptional", "optional", "peer")):
            runs.add(_name(path))
    return found, runs


def _compare(
    before: dict[str, set[str]], after: dict[str, set[str]], chosen: Iterable[str], python: bool
) -> list[Move]:
    found = []
    for name in sorted(before.keys() | after.keys()):
        old, new = before.get(name, set()), after.get(name, set())
        if old != new:
            gone, come = (tuple(sorted(some, key=_order)) for some in (old - new, new - old))
            found.append(Move(name, "tools", gone, come, name in chosen, python))
    return found


def _placed(found: list[Move], runs: Iterable[str], place: str) -> list[Move]:
    """The same ones, where those that run for people say so."""
    return [replace(move, place=place) if move.name in runs else move for move in found]


def moves(read: Callable[[str], tuple[str, str]]) -> list[Move]:
    """What moved, from the files that decide of what is installed."""
    chosen = {name for path in CHOSEN for name in _pins(read(path)[1])}
    before, after = (_pins(text) for text in read(LOCKED[1]))
    runs = _pins("\n".join(read(LOCKED[0])))
    found = _placed(_compare(before, after, chosen, python=True), runs, "server")
    for folder, place in JAVASCRIPT.items():
        manifest = json.loads(read(f"{folder}/package.json")[1])
        chosen = {*manifest.get("dependencies", {}), *manifest.get("devDependencies", {})}
        (old, _), (new, runs) = (_versions(text) for text in read(f"{folder}/package-lock.json"))
        found += _placed(_compare(old, new, chosen, python=False), runs, place)
    return found


def check(base: str) -> tuple[list[str], list[Move]]:
    """The files that changed and what moved, or ``RefusedError``."""
    paths = changed(base)

    def read(path: str) -> tuple[str, str]:
        return _git("show", f"{base}:{path}"), _git("show", f":{path}")

    try:
        for path in paths:
            before, after = read(path)
            if path in CHOSEN:
                check_chosen(before, after)
            elif path in LOCKED:
                check_python_lock(after)
            elif path.endswith("package.json"):
                check_package(before, after)
            elif path.endswith("package-lock.json"):
                check_javascript_lock(after)
            if _SECRET.search(after) and not _SECRET.search(before):
                raise RefusedError("something looks like a secret")
        return paths, moves(read)
    except AttributeError, KeyError, TypeError, ValueError:
        raise RefusedError("a list cannot be read") from None


def published(move: Move) -> date | None:
    """The day when the new version came out, as the registry says it."""
    if not move.after:
        return None
    version = move.after[-1]
    try:
        if move.python:
            about = _ask(f"https://pypi.org/pypi/{quote(move.name)}/{quote(version)}/json")
            days = [file["upload_time_iso_8601"] for file in about["urls"]]
        else:
            about = _ask(f"https://registry.npmjs.org/{quote(move.name, safe='@')}")
            days = [about["time"][version]]
        return max(datetime.fromisoformat(day).date() for day in days)
    except OSError, ValueError, KeyError, TypeError:
        return None


def _ask(address: str) -> dict[str, Any]:
    with urllib.request.urlopen(address, timeout=15) as answer:  # noqa: S310 - https, given above
        return json.load(answer)


def plain(text: str) -> str:
    """A sentence of the assistant, where only `code` keeps its meaning."""
    written = ""
    for at, piece in enumerate(re.split(r"`([^`]+)`", " ".join(_UNSEEN.sub(" ", text).split()))):
        for word in [piece] if at % 2 else re.split(r"( +)", piece):
            if (at % 2 or _LIVE.search(word)) and word.strip(" `"):
                # Two pieces of code that touch would be read as one, or as none.
                gap = " " if written.endswith("`") else ""
                written += f"{gap}`{word.replace('`', '').strip()}`"
            else:
                written += _MARKUP.sub(r"\\\1", word)
    return written.strip()


def _read(result: str) -> dict[str, Any]:
    """What the assistant answered, in the shape that was asked for."""
    try:
        answer = json.loads(result)
        status, summary, look = answer["status"], answer["summary"], answer["look"]
        about = [
            [(str(one["name"]), str(one["text"])) for one in answer[part]]
            for part in ("updated", "left")
        ]
    except ValueError, KeyError, TypeError:
        raise RefusedError("the answer does not have the expected fields") from None
    if status not in STATUSES or not isinstance(look, list):
        raise RefusedError("the answer does not have the expected fields")
    if _SECRET.search(result):
        raise RefusedError("something looks like a secret")
    return {
        "status": status,
        "summary": str(summary)[:LONGEST],
        "updated": about[0][:MOST],
        "left": about[1][:MOST],
        "look": [str(line)[:LONGEST] for line in look[:MOST]],
    }


def _code(text: str) -> str:
    return f"`{text}`" if text else ""


def _table(rows: list[Move], days: dict[Move, date | None], today: date) -> list[str]:
    lines = ["| Library | Used by | From | To | Published |", "| --- | --- | --- | --- | --- |"]
    for move in rows:
        day = days[move]
        when = "" if not move.after else "unknown" if day is None else f"{day}"
        if day and (today - day).days < DELAY:
            when = f"**{day}, less than {DELAY} days ago**"
        before = ", ".join(map(_code, move.before)) or "new"
        after = ", ".join(map(_code, move.after)) or "gone"
        if move.back:
            after += " **(goes back)**"
        lines.append(f"| {_code(move.name)} | {move.place} | {before} | {after} | {when} |")
    return lines


def _notes(notes: list[tuple[str, str]]) -> list[str]:
    lines = []
    for name, text in notes:
        shown = _code(name) if re.fullmatch(_NAME, name) else plain(name[:LONGEST])
        lines.append(f"- {shown}: {plain(text[:LONGEST])}")
    return lines


def _part(title: str, lines: list[str]) -> list[str]:
    return [f"## {title}", "", *lines, ""] if lines else []


def page(
    answer: dict[str, Any],
    paths: list[str],
    found: list[Move],
    days: dict[Move, date | None],
    today: date,
) -> str:
    """The text of the pull request, or of the issue when nothing moved."""
    chosen = [move for move in found if move.chosen]
    others = [move for move in found if not move.chosen]
    code = [f"- {_code(path)}" for path in paths if CODE.fullmatch(path) and path not in WRITTEN]
    folded = ["<details>", f"<summary>{len(others)} indirect ones</summary>", ""]
    folded += [*_table(others, days, today), "", "</details>"]
    lines = [
        "Opened by `.github/workflows/dependencies.yml`, for a maintainer to read.",
        "",
        plain(answer["summary"]),
        "",
        *_part("Code that changed, to read first", code),
        *_part("What moved", _table(chosen, days, today) if chosen else []),
        *([*folded, ""] if others else []),
        *_part("What it means for Slicebook", _notes(answer["updated"])),
        *_part("Left as they are", _notes(answer["left"])),
        *_part("To look at", [f"- {plain(line)}" for line in answer["look"]]),
        "Versions and dates come from the files and the registries. The sentences are those of an",
        "assistant (Claude), without their links.",
    ]
    return "\n".join(lines) + "\n"


def main(base: str, target: str | None = None) -> int:
    """Check, and write the page when there is one to write."""
    today = datetime.now(UTC).date()
    try:
        answer = _read(os.environ.get("RESULT", "")) if target else None
        paths, found = check(base)
        if answer and (answer["status"] == "updated") != bool(found):
            raise RefusedError("the answer and the files do not say the same")
    except RefusedError as refusal:
        print(f"::error::Refused: {refusal}.", file=sys.stderr)
        return 1
    if not answer or not target:
        for move in found:
            print(move.place, move.name, *(move.before or ["new"]), "->", *(move.after or ["gone"]))
        return 0
    with ThreadPoolExecutor(8) as several:
        days = dict(zip(found, several.map(published, found), strict=True))
    Path(target).write_text(page(answer, paths, found, days, today), encoding="utf-8", newline="\n")
    # Those that somebody chose, unless only the others moved.
    count = sum(move.chosen for move in found) or len(found)
    print(
        f"chore(deps): update {count} librar{'y' if count == 1 else 'ies'}, {today}"
        if found
        else TITLE_STUCK
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
