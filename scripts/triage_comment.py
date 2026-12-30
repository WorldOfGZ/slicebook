"""Check what the triage agent wrote before it goes on an issue.

The agent reads what strangers write, so its answer is not trusted either: someone may have told it
what to say. It is posted as it is or not at all, except for mentions, which lose their effect.

Usage:
    RESULT='{...}' python scripts/triage_comment.py \\
        <owner/repository> <commit> <labels.json> <comment.md>

Reads the answer in RESULT and the labels of the repository in a file. Writes the comment in the
other one, and the labels to put on the issue on the standard output. Fails without repeating what
it refused: the logs are public too.
"""

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

MARK = "<!-- slicebook-triage-bot -->"
HEADER = "First automated analysis (Claude). A maintainer will take over."
TYPES = ("bug", "enhancement", "question", "documentation")
NEEDS_INFO = "needs-info"
LONGEST = 6000

_FIELDS = {"type": str, "needs_info": bool, "comment": str}
_SECRET = re.compile(
    r"""sk-ant-|github_pat_|gh[opsur]_[a-z0-9]{16}|sb_[a-z0-9_-]{20}|eyJ[a-z0-9_-]{16}
    |private\ key-----|[a-z0-9_+=-]{60}""",
    re.IGNORECASE | re.VERBOSE,
)
# Letters that nobody sees, or that change the direction of the others, and spaces that end a word
# here and not in a link.
_UNSEEN = re.compile(
    r"[\x00-\x08\x0b-\x1f\x7f-\xa0\u1680\u2000-\u200f\u2028-\u202f\u205f-\u206f\u3000\ufeff]"
)
# The languages that a block of code may name: "mermaid" or "math" make GitHub draw what is inside.
LANGUAGES = (
    "bash|css|diff|dockerfile|html|ini|js|json|nginx|powershell|python|sh|sql|text|ts|vue|yaml"
)
# Code as GitHub sees it, in the only two shapes that it cannot read in another way. The lines of a
# block have the margin of its first one, or they could leave the list that it is in, and none
# starts with other backticks. A span stays on its line.
_CODE = re.compile(
    rf"^(?P<margin> {{0,3}})```(?:{LANGUAGES})?[ \t]*\n"
    r"(?>(?P=margin)(?![ \t]*```)[^\n]+\n|[ \t]*\n)*?(?P=margin)```[ \t]*$"
    r"|(?<!`)(?P<ticks>`+)(?!`).+?(?<!`)(?P=ticks)(?!`)",
    re.MULTILINE,
)
# In text, all that may begin or end some code for GitHub alone, "&#96;" for a letter included.
_UNCLEAR = re.compile(r"[`\\]|~~~|&#?\w+;")
# Where an address begins. GitHub makes a link of "www." after "_" too.
_ADDRESS = re.compile(
    r"""(?:[a-z][a-z0-9+.-]*:)?//(?=[^\s<>`"')\]])|(?<![a-z0-9])www\.(?=\S)""", re.IGNORECASE
)
_LOCAL = r"https?://(?:localhost|127\.0\.0\.1)(?::\d++)?+(?:/[\w~/%+=?#.-]*+)?+(?![\w@\\-]|[:.]\w)"
# The way up, in what GitHub may take for the rest of an address.
_DETOUR = re.compile(r"/(?:\.|%2e){2}|\\", re.IGNORECASE)
# Where a link of Markdown leads: [text](here), and [name]: here
_TARGET = re.compile(r"\](?:\(|:)\s*<?([^\s)>]*)")
_TAG = re.compile(r"<[a-z/!?]", re.IGNORECASE)
# It would leave a line on the page of another repository, for everyone there to see.
_ELSEWHERE = re.compile(r"[\w.-]+/[\w.-]+#\d")
_COMMIT = re.compile(r"(?<!\w)[0-9a-f]{7,40}(?!\w)")
_MENTION = re.compile(r"@[a-z0-9][\w./-]*", re.IGNORECASE)


class RefusedError(Exception):
    """The answer is not posted. The message says why, and never what was in it."""


def _read(result: str) -> dict[str, Any]:
    try:
        answer = json.loads(result)
    except ValueError:
        raise RefusedError("the answer is not JSON") from None
    if not isinstance(answer, dict) or answer.keys() != _FIELDS.keys():
        raise RefusedError("the answer does not have the expected fields")
    if any(type(answer[name]) is not kind for name, kind in _FIELDS.items()):
        raise RefusedError("a field is not of the expected kind")
    return answer


def _pages(repository: str, commit: str) -> re.Pattern[str]:
    """The addresses that a comment may hold.

    Not all those of the repository: GitHub shows the commits of any fork there, and the files that
    anyone attached to an issue. What is named here was written by the project, or is plainly a
    discussion.
    """
    version = r"v\d+\.\d+\.\d+"
    page = rf"""(?:blob|tree)/(?:{re.escape(commit)}|main|{version})(?:/[\w~/%+.-]*+)?+
        |(?:issues|pull|discussions)(?:/\d++)?+|issues/new(?:/choose)?+
        |releases(?:/latest|/tag/{version})?+"""
    page = re.sub(r"\s", "", page)
    home = re.escape(f"https://github.com/{repository}/")
    return re.compile(
        rf"{home}(?:{page})(?:\#[\w-]*+)?+(?![\w~/%+=@&\\(#-]|\?\w)|{_LOCAL}", re.ASCII
    )


def _check_addresses(text: str, pages: re.Pattern[str]) -> None:
    """Every address stays in the repository, even in code: people copy commands."""
    for start in _ADDRESS.finditer(text):
        known = pages.match(text, start.start())
        # A link may go on after a quote or a bracket, up to the next space.
        whole = re.compile(r"[^\s<>]*").match(text, start.start())
        if not known or not whole or _DETOUR.search(whole[0].rstrip(".")):
            raise RefusedError("an address leads out of the pages of the project")


def _pieces(text: str) -> list[tuple[str, bool]]:
    """The text in pieces, and whether each one is code."""
    pieces, at = [], 0
    for code in _CODE.finditer(text):
        pieces += [(text[at : code.start()], False), (code[0], True)]
        at = code.end()
    return [*pieces, (text[at:], False)]


def _check_text(piece: str, home: str, commit: str) -> None:
    """A piece that is not code, where nobody is called and every link stays here."""
    if _UNCLEAR.search(piece):
        # GitHub would read as text something that was taken for code, or the other way round.
        raise RefusedError("it is not clear where the code ends")
    if _TAG.search(piece):
        raise RefusedError("the comment holds HTML")
    if _ELSEWHERE.search(piece):
        raise RefusedError("the comment names an issue of another repository")
    if _MENTION.search(piece):
        raise RefusedError("someone would be called")
    if not all(target.startswith(home) for target in _TARGET.findall(piece)):
        raise RefusedError("a link leads out of the repository")
    if not all(commit.startswith(found) for found in _COMMIT.findall(piece)):
        # GitHub makes a link of it, to a commit that may come from a fork.
        raise RefusedError("the comment names another commit")


def _check_lines(pieces: list[tuple[str, bool]], home: str, commit: str) -> None:
    """In a table, a bar ends a cell even in some code, and what follows it is read as text."""
    lines: list[list[str]] = [[]]
    for piece, code in pieces:
        if code and "\n" not in piece:
            lines[-1].append(piece.strip("`"))
        elif "\n" in piece:
            lines.append([])
    for spans in lines:
        if any("|" in span for span in spans):
            for span in spans:
                _check_text(span, home, commit)


def _check_page(text: str, home: str, commit: str) -> None:
    """The text that is about to be posted, once nothing changes in it any more."""
    pieces = _pieces(text)
    for at, (piece, code) in enumerate(pieces):
        if code:
            continue
        _check_text(piece, home, commit)
        if piece.endswith("$") and at + 1 < len(pieces):
            # A formula, which GitHub draws.
            raise RefusedError("it is not clear where the code ends")
    _check_lines(pieces, home, commit)


def check(result: str, repository: str, commit: str, known: set[str]) -> tuple[str, list[str]]:
    """The comment to post and the labels to put, or ``RefusedError``."""
    answer = _read(result)
    if answer["type"] not in TYPES:
        raise RefusedError("the type is not one of ours")
    text = answer["comment"].replace("\r\n", "\n").strip()
    if not text:
        raise RefusedError("the comment is empty")
    if len(text) > LONGEST:
        raise RefusedError("the comment is too long")
    if _UNSEEN.search(text):
        raise RefusedError("the comment holds characters that nobody sees")
    if _SECRET.search(text):
        raise RefusedError("something looks like a secret")
    _check_addresses(text, _pages(repository, commit))
    # GitHub notifies nobody for a name written as code.
    written = "".join(
        piece if code else _MENTION.sub(r"`\g<0>`", piece) for piece, code in _pieces(text)
    )
    _check_page(written, f"https://github.com/{repository}/", commit)
    wanted = [answer["type"], *([NEEDS_INFO] if answer["needs_info"] else [])]
    return f"{HEADER}\n\n{written}\n\n{MARK}\n", [label for label in wanted if label in known]


def main(repository: str, commit: str, labels: str, comment: str) -> int:
    """Write the comment, and print the labels."""
    known = {label["name"] for label in json.loads(Path(labels).read_text(encoding="utf-8"))}
    try:
        text, wanted = check(os.environ.get("RESULT", ""), repository, commit, known)
    except RefusedError as refusal:
        print(f"::error::Nothing was posted: {refusal}.", file=sys.stderr)
        return 1
    Path(comment).write_text(text, encoding="utf-8", newline="\n")
    print("\n".join(wanted))
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:5]))
