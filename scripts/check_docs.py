"""Check the documentation: it must not promise what is not there.

- Links between documents lead to a file, and to a title when they name one.
- In the pages for users, what is in bold is a text of the interface, written the same way. A bold
  sentence, with its full stop, is only an emphasis.
- Every page is in docs/README.md, and every picture in a page.

The examples of code are run by backend/tests/test_docs.py.

Usage: python scripts/check_docs.py
"""

import re
import sys
from collections.abc import Iterator
from pathlib import Path

from validate_i18n import FANCY, FOLDERS, REFERENCE, ROOT, load

DOCS = ROOT / "docs"
INDEX = DOCS / "README.md"
# Notes of projects, written as people do.
EXAMPLES = DOCS / "examples" / "library"
AT_THE_ROOT = ("README.md", "CLAUDE.md", "CONTRIBUTING.md", "SECURITY.md")
FENCE = re.compile(r"^( *)```.*?^\1```$", re.MULTILINE | re.DOTALL)
CODE = re.compile(r"`[^`\n]+`")
# In Markdown, or in the few tags that give a picture its size or its theme.
LINK = re.compile(r"\]\(([^)\s]+)\)|(?:src|srcset)=\"([^\"\s]+)\"")
TITLE = re.compile(r"^#+ (.+)$", re.MULTILINE)
BOLD = re.compile(r"\*\*(.+?)\*\*", re.DOTALL)
PLACEHOLDER = re.compile(r"\\\{.+?\\\}")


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


def labels() -> list[re.Pattern[str]]:
    """The texts of the interface, whatever stands in their placeholders."""
    texts = {
        form.strip()
        for folder in FOLDERS
        for text in load(folder / f"{REFERENCE}.json").values()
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


def main() -> int:
    """Print the problems."""
    known = labels()
    index = INDEX.read_text(encoding="utf-8")
    problems: list[str] = []
    pages = [path for path in sorted(DOCS.rglob("*.md")) if not path.is_relative_to(EXAMPLES)]
    for path in [*(ROOT / name for name in AT_THE_ROOT), *pages]:
        name = path.relative_to(ROOT).as_posix()
        text = FENCE.sub("", path.read_text(encoding="utf-8"))
        problems += [f"{name}: {problem}" for problem in broken_links(path, text)]
        if FANCY.search(text):
            problems.append(f"{name}: a curly quote, a long dash or an ellipsis")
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
    print("\n".join(problems) or "the documentation holds together")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
