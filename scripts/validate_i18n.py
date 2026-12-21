"""Check the language files.

English is the reference. Every other language must have the same keys and placeholders, every
error code of the API must have a text, and texts use plain ASCII punctuation (accents are fine).

Usage: python scripts/validate_i18n.py
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = "en"
# One folder per interface; integrations bring their own (docs/adr/0005).
FOLDERS = [
    ROOT / "frontend" / "src" / "locales",
    ROOT / "frontend" / "share" / "locales",
    *sorted((ROOT / "backend" / "slicebook" / "integrations").glob("*/locales")),
]
PLACEHOLDER = re.compile(r"\{\s*(\w+)\s*\}")
FANCY = re.compile("[\u2018\u2019\u201c\u201d\u2013\u2014\u2026]")

type Tree = dict[str, "Tree | str"]


def flatten(tree: Tree, prefix: str = "") -> dict[str, str]:
    """Turn nested keys into dotted ones."""
    flat: dict[str, str] = {}
    for key, value in tree.items():
        if isinstance(value, dict):
            flat |= flatten(value, f"{prefix}{key}.")
        else:
            flat[prefix + key] = value
    return flat


def load(path: Path) -> dict[str, str]:
    return flatten(json.loads(path.read_text(encoding="utf-8")))


def check_folder(folder: Path) -> list[str]:
    """Problems found in one folder of language files."""
    reference = load(folder / f"{REFERENCE}.json")
    problems: list[str] = []
    for path in sorted(folder.glob("*.json")):
        name = path.relative_to(ROOT).as_posix()
        texts = load(path)
        problems += [f"{name}: missing key {key}" for key in sorted(reference.keys() - texts)]
        problems += [f"{name}: unknown key {key}" for key in sorted(texts.keys() - reference)]
        for key in sorted(reference.keys() & texts.keys()):
            wanted = set(PLACEHOLDER.findall(reference[key]))
            if set(PLACEHOLDER.findall(texts[key])) != wanted:
                problems.append(f"{name}: {key} must use the placeholders {sorted(wanted)}")
            if not texts[key].strip():
                problems.append(f"{name}: {key} is empty")
            if FANCY.search(texts[key]):
                problems.append(f"{name}: {key} has a curly quote, a long dash or an ellipsis")
    return problems


def check_error_codes() -> list[str]:
    """API error codes without a text."""
    sys.path.insert(0, str(ROOT / "backend"))
    from slicebook.core.errors import ErrorCode  # noqa: PLC0415 - needs the path above

    texts = load(FOLDERS[0] / f"{REFERENCE}.json")
    return [
        f"no errors.{code} text for this API code"
        for code in ErrorCode
        if f"errors.{code}" not in texts
    ]


def main() -> int:
    problems = [problem for folder in FOLDERS for problem in check_folder(folder)]
    problems += check_error_codes()
    for problem in problems:
        print(problem)
    print(f"{len(problems)} problem(s) in {len(FOLDERS)} folder(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
