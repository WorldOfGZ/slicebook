"""Check what the triage agent wrote before it goes on an issue.

The agent reads what strangers write, so its answer is not trusted either: someone may have told it
what to say. It is posted as it is or not at all, except for mentions, which lose their effect.

Usage: RESULT='{...}' python scripts/triage_comment.py <owner/repository> <labels.json> <comment.md>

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
# Letters that nobody sees, or that change the direction of the others.
_UNSEEN = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff]")
# Code as GitHub sees it: a block between fences, or a span on one line.
_CODE = re.compile(
    r"^ {0,3}(?P<fence>`{3,}|~{3,})[^`\n]*\n(?:.*\n)*? {0,3}(?P=fence)[ \t]*$"
    r"|(?<!`)(?P<ticks>`+)(?!`).+?(?<!`)(?P=ticks)(?!`)",
    re.MULTILINE,
)
_ADDRESS = re.compile(r"(?:[a-z][a-z0-9+.-]*:)?//[^\s<>`\"')\]]+|\bwww\.\S+", re.IGNORECASE)
_LOCAL = re.compile(r"https?://(?:localhost|127\.0\.0\.1)(?::\d+)?(?:/[^@]*)?", re.IGNORECASE)
# What a browser reads as another way out: "..", also written "%2e%2e" or "&#46;", and "\\" for "/".
_DETOUR = re.compile(r"\.\.|%2e|[\\@&]", re.IGNORECASE)
# Where a link of Markdown leads: [text](here), and [name]: here
_TARGET = re.compile(r"\](?:\(|:)\s*<?([^\s)>]*)")
_TAG = re.compile(r"<[a-z/!?]", re.IGNORECASE)
# It would leave a line on the page of another repository, for everyone there to see.
_ELSEWHERE = re.compile(r"[\w.-]+/[\w.-]+#\d")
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


def _check_addresses(text: str, home: str) -> None:
    """Every address stays in the repository, even in code: people copy commands."""
    for found in _ADDRESS.findall(text):
        address = found.rstrip(".,;:!?*_")
        inside = address.startswith(home) and not _DETOUR.search(address)
        if not inside and not _LOCAL.fullmatch(address):
            raise RefusedError("an address leads out of the repository")


def _prose(text: str) -> list[tuple[str, bool]]:
    """The text in pieces, and whether each one is code."""
    pieces, at = [], 0
    for code in _CODE.finditer(text):
        pieces += [(text[at : code.start()], False), (code[0], True)]
        at = code.end()
    return [*pieces, (text[at:], False)]


def _harmless(piece: str, home: str) -> str:
    """A piece that is not code, where nobody is called and every link stays here."""
    if "`" in piece or "\\" in piece:
        # GitHub would read as text something that was taken for code, or the other way round.
        raise RefusedError("it is not clear where the code ends")
    if _TAG.search(piece):
        raise RefusedError("the comment holds HTML")
    if _ELSEWHERE.search(piece):
        raise RefusedError("the comment names an issue of another repository")
    if not all(target.startswith(home) for target in _TARGET.findall(piece)):
        raise RefusedError("a link leads out of the repository")
    # GitHub notifies nobody for a name written as code.
    return _MENTION.sub(r"`\g<0>`", piece)


def check(result: str, repository: str, known: set[str]) -> tuple[str, list[str]]:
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
    home = f"https://github.com/{repository}/"
    _check_addresses(text, home)
    written = "".join(piece if code else _harmless(piece, home) for piece, code in _prose(text))
    wanted = [answer["type"], *([NEEDS_INFO] if answer["needs_info"] else [])]
    return f"{HEADER}\n\n{written}\n\n{MARK}\n", [label for label in wanted if label in known]


def main(repository: str, labels: str, comment: str) -> int:
    """Write the comment, and print the labels."""
    known = {label["name"] for label in json.loads(Path(labels).read_text(encoding="utf-8"))}
    try:
        text, wanted = check(os.environ.get("RESULT", ""), repository, known)
    except RefusedError as refusal:
        print(f"::error::Nothing was posted: {refusal}.", file=sys.stderr)
        return 1
    Path(comment).write_text(text, encoding="utf-8", newline="\n")
    print("\n".join(wanted))
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
