"""Check the documentation: it must not promise what is not there.

- Links between documents lead to a file, and to a title when they name one.
- In the pages for users, what is in bold is a text of the interface, written the same way. A bold
  sentence, with its full stop, is only an emphasis.
- docs/messages.md has every message that says that something did not work, word for word, and
  nothing that the interface does not say.
- Every page is in docs/README.md, and every picture in a page.
- A decision that another one completes says so: whoever reads the first has to know of the second.
- Pages, code and comments have no curly quote, long dash nor ellipsis: people type none of them.

The examples of code are run by backend/tests/test_docs.py, which also compares docs/reference.md
with the code.

Usage: python scripts/check_docs.py
"""

import re
import sys
from collections.abc import Iterator
from pathlib import Path

from validate_i18n import FANCY, FOLDERS, REFERENCE, ROOT, load

DOCS = ROOT / "docs"
INDEX = DOCS / "README.md"
MESSAGES = DOCS / "messages.md"
DECISIONS = DOCS / "adr"
# Notes of projects, written as people do.
EXAMPLES = DOCS / "examples" / "library"
AT_THE_ROOT = ("README.md", "CLAUDE.md", "CONTRIBUTING.md", "ROADMAP.md", "SECURITY.md")
FENCE = re.compile(r"^( *)```.*?^\1```$", re.MULTILINE | re.DOTALL)
CODE = re.compile(r"`[^`\n]+`")
# In Markdown, or in the few tags that give a picture its size or its theme.
LINK = re.compile(r"\]\(([^)\s]+)\)|(?:src|srcset)=\"([^\"\s]+)\"")
TITLE = re.compile(r"^#+ (.+)$", re.MULTILINE)
BOLD = re.compile(r"\*\*(.+?)\*\*", re.DOTALL)
DECISION = re.compile(r"\((\d{4}-[^)]+)\)")
PLACEHOLDER = re.compile(r"\\\{.+?\\\}")
# The names of the texts that people read when something did not work.
FAILURE = re.compile(
    r"errors\.|(integrations|updates)\.problem_|viewer\.(failed|gave_up|missing|refused)$"
)
TOO_FANCY = "a curly quote, a long dash or an ellipsis"
# Where people write, besides the pages. The language files have validate_i18n.py.
WRITTEN_IN = (".github", "backend", "docker", "e2e", "frontend", "scripts")
WRITTEN_AT_THE_ROOT = ("CHANGELOG.md", "Dockerfile", "compose.dev.yaml", "compose.yaml")
WRITTEN = {
    ".css",
    ".html",
    ".js",
    ".md",
    ".mjs",
    ".py",
    ".sh",
    ".svg",
    ".toml",
    ".ts",
    ".vue",
    ".yaml",
    ".yml",
}
# Installed, built, or made by other programs.
NOT_OURS = {
    "coverage",
    "dist",
    "fixtures",
    "htmlcov",
    "licenses",
    "node_modules",
    "playwright-report",
    "test-results",
}


def anchors(path: Path) -> set[str]:
    """The titles of a document, as GitHub writes them in an address."""
    text = FENCE.sub("", path.read_text(encoding="utf-8"))
    found = (re.sub(r"[^\w\- ]", "", title.lower()) for title in TITLE.findall(text))
    return {title.strip().replace(" ", "-") for title in found}


def broken_links(path: Path, text: str) -> Iterator[str]:
    """Links that lead nowhere in the repository."""
    for link in ("".join(found) for found in LINK.findall(CODE.sub("", text))):
        if re.match(r"[a-z]+:", link):
            continue
        name, _, anchor = link.partition("#")
        target = (path.parent / name).resolve() if name else path
        if not target.exists():
            yield f"nothing at {link}"
        elif anchor and anchor not in anchors(target):
            yield f"no title for {link}"


def labels(name: re.Pattern[str] | None = None) -> list[re.Pattern[str]]:
    """The texts of the interface, or those with a name, whatever is in their placeholders."""
    texts = {
        form.strip()
        for folder in FOLDERS
        for key, text in load(folder / f"{REFERENCE}.json").items()
        if name is None or name.match(key)
        for form in text.split("|")
    }
    return [re.compile(PLACEHOLDER.sub(".+", re.escape(text))) for text in sorted(texts)]


def unknown_labels(text: str, known: list[re.Pattern[str]]) -> Iterator[str]:
    """What is said to be in the interface, and is not."""
    for bold in BOLD.findall(text):
        words = " ".join(bold.split())
        if words.endswith(".") or words.startswith("`"):
            continue
        for label in words.split(" > "):
            if not any(one.fullmatch(label) for one in known):
                yield f'the interface has no "{label}"'


def wrong_messages(text: str, known: list[re.Pattern[str]]) -> Iterator[str]:
    """What the page of the messages lacks, and what it has that nobody will ever read."""
    told = [" ".join(bold.split()) for bold in BOLD.findall(text)]
    for message in labels(FAILURE):
        if not any(message.fullmatch(one) for one in told):
            yield f'does not explain "{re.sub(r"\\(.)", r"\1", message.pattern)}"'
    for one in told:
        if not any(label.fullmatch(one) for label in known):
            yield from unknown_labels(f"**{one.rstrip('.')}**", known)


def forgotten_decisions(folder: Path) -> Iterator[str]:
    """Decisions that the index lacks, or that do not name the one that completes them."""
    index = (folder / "README.md").read_text(encoding="utf-8")
    # The line under the title says when it was taken, and what changed since.
    states = {
        path.name: path.read_text(encoding="utf-8").split("\n\n", 2)[1]
        for path in sorted(folder.glob("0*.md"))
    }
    for name, state in states.items():
        if f"({name})" not in index:
            yield f"{name}: not in docs/adr/README.md"
        for other in DECISION.findall(state.partition("Completes ")[2]):
            if f"({name})" not in states.get(other, ""):
                yield f"{other}: does not say that {name} completes it"


def written(root: Path) -> Iterator[Path]:
    """The code, and what is written next to it."""
    yield from (root / name for name in WRITTEN_AT_THE_ROOT)
    for start in WRITTEN_IN:
        for place, folders, names in (root / start).walk():
            folders[:] = sorted(
                name for name in folders if name not in NOT_OURS and not name.startswith(".")
            )
            yield from (place / name for name in sorted(names) if Path(name).suffix in WRITTEN)


def fancy_lines(root: Path) -> Iterator[str]:
    """Lines of code or comment with a sign that people do not type."""
    for path in written(root):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if FANCY.search(line):
                yield f"{path.relative_to(root).as_posix()}:{number}: {TOO_FANCY}"


def main() -> int:
    """Print the problems."""
    known = labels()
    index = INDEX.read_text(encoding="utf-8")
    messages = wrong_messages(MESSAGES.read_text(encoding="utf-8"), known)
    problems = [f"docs/{MESSAGES.name}: {problem}" for problem in messages]
    problems += [f"docs/adr/{problem}" for problem in forgotten_decisions(DECISIONS)]
    pages = [path for path in sorted(DOCS.rglob("*.md")) if not path.is_relative_to(EXAMPLES)]
    for path in [*(ROOT / name for name in AT_THE_ROOT), *pages]:
        name = path.relative_to(ROOT).as_posix()
        text = FENCE.sub("", path.read_text(encoding="utf-8"))
        problems += [f"{name}: {problem}" for problem in broken_links(path, text)]
        if FANCY.search(text):
            problems.append(f"{name}: {TOO_FANCY}")
        # The pages for users have a name in small letters, right in the folder.
        if path.parent == DOCS and path.name.islower():
            problems += [f"{name}: {problem}" for problem in unknown_labels(text, known)]
        listed = path.relative_to(DOCS).as_posix() if path.is_relative_to(DOCS) else ""
        if (
            listed
            and path != INDEX
            and not listed.startswith("adr/")
            and f"({listed})" not in index
        ):
            problems.append(f"{name}: not in docs/README.md")
    shown = "".join(
        path.read_text(encoding="utf-8") for path in [ROOT / "README.md", *DOCS.rglob("*.md")]
    )
    problems += [
        f"docs/images/{picture.name}: no page shows it"
        for picture in sorted((DOCS / "images").iterdir())
        if f"images/{picture.name}" not in shown
    ]
    problems += fancy_lines(ROOT)
    print("\n".join(problems) or "the documentation holds together")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
