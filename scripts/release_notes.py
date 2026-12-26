"""Write what GitHub says of a version: its release, and the discussion that comes with it.

Nothing is written by hand: the changelog gives the words, and the pages of ``docs/`` the pictures
that came since the version before.

Usage: python scripts/release_notes.py 0.4.0
"""

import re
import subprocess
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from slicebook.services.releases import Release, read  # noqa: E402 - it needs the line above

HOME = "https://github.com/WorldOfGZ/slicebook"
RAW = "https://raw.githubusercontent.com/WorldOfGZ/slicebook"
IMAGE = "ghcr.io/worldofgz/slicebook"
SITE = "https://slicebook.eu"
# The rest is in the documentation.
MOST_PICTURES = 4
# A sentence ends before a capital or a word in bold, and not in the middle of a number.
END_OF_SENTENCE = re.compile(r"(?<=[.])\s+(?=[A-Z*])")
PICTURE = re.compile(r"!\[([^\]]+)\]\((images/[\w-]+\.webp)\)")


def git(*words: str) -> str:
    """What git answers, or nothing when it cannot."""
    done = subprocess.run(  # noqa: S603 - the words are ours
        ["git", *words],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout.strip() if done.returncode == 0 else ""


def new_pictures(before: str) -> list[tuple[str, str]]:
    """The pictures that came since a version, and what the documentation says that they show."""
    listed = git("diff", "--name-only", "--no-renames", "--diff-filter=A", before, "--", "docs")
    new = set(listed.splitlines())
    pages = "".join(page.read_text("utf-8") for page in sorted((ROOT / "docs").glob("*.md")))
    shown = {f"docs/{path}": words for words, path in PICTURE.findall(pages)}
    return [(path, words) for path, words in shown.items() if path in new][:MOST_PICTURES]


def count(number: int, word: str, words: str) -> str:
    return f"{number} {word if number == 1 else words}"


def bullets(entries: list[str]) -> str:
    return "\n".join(f"- {entry}" for entry in entries)


def folded(title: str, entries: list[str]) -> str:
    """A list that opens with a click. GitHub wants the empty lines, or it shows the Markdown."""
    return f"<details>\n<summary>{title}</summary>\n\n{bullets(entries)}\n\n</details>"


def wide(picture: Path) -> bool:
    """Whether a picture wants a line of its own. They all have round corners, so this header."""
    head = picture.read_bytes()[:30]
    width, height = (int.from_bytes(head[at : at + 3], "little") + 1 for at in (24, 27))
    return head[12:16] == b"VP8X" and width > 1.5 * height


def gallery(pictures: list[tuple[str, str]], files: str) -> str:
    """The wide ones first, then the others two by two."""
    large, small = [], []
    for path, words in pictures:
        alone = wide(ROOT / path)
        image = f'<img src="{files}/{path}" alt="{escape(words)}" width="{100 if alone else 49}%"'
        (large if alone else small).append(f'{image} align="top">')
    # The last one of an odd number would leave a hole next to it.
    small = small[: len(small) // 2 * 2] or small
    lines = large + ["\n".join(small[at : at + 2]) for at in range(0, len(small), 2)]
    # Without a paragraph, GitHub gives one to each picture.
    return "\n\n".join(f"<p>\n{line}\n</p>" for line in lines)


def write(release: Release, before: str = "", pictures: list[tuple[str, str]] | None = None) -> str:
    """The whole text, in the order that someone needs it."""
    tag = f"v{release.version}"
    files = f"{RAW}/{tag}"
    banner = f"{files}/docs/images/banner"
    what = [
        count(len(entries), one, many)
        for entries, one, many in (
            (release.features, "new feature", "new features"),
            (release.fixes, "fix", "fixes"),
        )
        if entries
    ]
    parts = [
        "<picture>\n"
        f'<source media="(prefers-color-scheme: dark)" srcset="{banner}-dark.webp">\n'
        f'<img src="{banner}.webp" alt="slicebook">\n'
        "</picture>"
    ]
    if what:
        parts.append(f"**{' and '.join(what)}.**")
    if release.breaking:
        parts += ["## Before you update", bullets(release.breaking)]
    if release.features:
        parts += [
            "## What is new",
            bullets([END_OF_SENTENCE.split(one)[0] for one in release.features]),
        ]
        if pictures:
            parts.append(gallery(pictures, files))
        parts.append(folded("More about each one", release.features))
        if release.fixes:
            parts.append(folded(count(len(release.fixes), "fix", "fixes"), release.fixes))
    elif release.fixes:
        parts += ["## What is fixed", bullets(release.fixes)]
    links = [f"[Documentation]({HOME}/blob/{tag}/docs/README.md)", f"[slicebook.eu]({SITE})"]
    if before:
        links.append(f"[Every change in the code]({HOME}/compare/{before}...{tag})")
    parts += [
        "## To update",
        "```bash\ndocker compose pull && docker compose up -d\n```",
        f"The image is `{IMAGE}:{release.version}`.",
        " | ".join(links),
    ]
    return "\n\n".join(parts)


def main() -> int:
    version = sys.argv[1]
    changelog = (ROOT / "CHANGELOG.md").read_text("utf-8")
    # A tag is made before its entries leave [Unreleased], which takes its number here.
    known = {one.version: one for one in read(changelog, version, site=f"{HOME}/blob/v{version}")}
    if version not in known:
        raise SystemExit(f"CHANGELOG.md says nothing of {version}")
    # The tag of this version may be on this commit already.
    before = git("describe", "--tags", "--abbrev=0", "--match=v*", f"--exclude=v{version}")
    print(write(known[version], before, new_pictures(before) if before else []))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
