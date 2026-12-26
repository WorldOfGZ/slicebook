"""What GitHub says of a version, that nobody writes by hand (scripts/release_notes.py)."""

from pathlib import Path

import pytest
import release_notes
from release_notes import HOME, RAW, ROOT, gallery, main, write

from slicebook.services.releases import Release

FILES = f"{RAW}/v0.9.0"


def _picture(name: str) -> tuple[str, str]:
    return f"docs/images/{name}.webp", f"What {name} shows"


def test_a_version_is_told_in_order() -> None:
    """What to do first, then one sentence for each feature. The rest opens with a click."""
    release = Release(
        "0.9.0",
        features=["**Print later** keeps a list, in 0.5 second. Nothing is sent.", "One sentence."],
        fixes=["It works. It did not."],
        breaking=["Do this first."],
    )
    text = write(release, "v0.8.0")
    shown, more, fixes = text.split("<details>")
    assert "**2 new features and 1 fix.**" in shown
    assert "- **Print later** keeps a list, in 0.5 second.\n- One sentence." in shown
    assert shown.index("Do this first.") < shown.index("## What is new")
    assert "<summary>More about each one</summary>\n\n- **Print later**" in more
    assert "Nothing is sent." in more
    assert "<summary>1 fix</summary>\n\n- It works. It did not.\n\n</details>" in fixes
    assert f"{HOME}/compare/v0.8.0...v0.9.0" in fixes
    assert "`ghcr.io/worldofgz/slicebook:0.9.0`" in fixes


def test_a_version_that_only_fixes_hides_nothing() -> None:
    text = write(Release("0.9.0", fixes=["One.", "Two."]))
    assert "**2 fixes.**" in text
    assert "## What is fixed\n\n- One.\n- Two." in text
    assert "<details>" not in text
    # The first version of all has nothing to be compared with.
    assert "/compare/" not in text


def test_pictures_fill_their_line() -> None:
    """The wide ones have one of their own, and the others go two by two."""
    planned, label, spools, spent = map(_picture, ("planned", "label", "spools", "spent"))
    lines = gallery([label, planned, spools], FILES).split("\n\n")
    assert [line.count("<img") for line in lines] == [1, 2]
    assert (
        f'<img src="{FILES}/docs/images/planned.webp" alt="What planned shows" width="100%"'
        in lines[0]
    )
    assert gallery([label, spools, spent], FILES).count("<img") == 2
    # Alone, it has no neighbour to miss.
    assert gallery([label], FILES).count('width="49%"') == 1


def test_the_size_of_every_picture_is_known() -> None:
    """It is read from one kind of header only."""
    heads = {path.read_bytes()[12:16] for path in (ROOT / "docs" / "images").glob("*.webp")}
    assert heads == {b"VP8X"}


def test_only_new_pictures_are_shown(monkeypatch: pytest.MonkeyPatch) -> None:
    """With the words that the documentation has for them. One that no page shows stays out."""
    new = "docs/images/label.webp\ndocs/images/banner-dark.webp\ndocs/printing.md"
    monkeypatch.setattr(release_notes, "git", lambda *_: new)
    ((path, words),) = release_notes.new_pictures("v0.8.0")
    assert path == "docs/images/label.webp"
    assert words.startswith("The window of a label")


def test_the_changelog_can_be_told(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The real one. Its lines end where the file is full, and GitHub would keep them so."""
    monkeypatch.setattr("sys.argv", ["release_notes.py", "0.3.2"])
    assert main() == 0
    text = capsys.readouterr().out
    assert "**6 new features and 1 fix.**" in text
    assert "the address and the access code. It works on your network" in text


def test_a_version_without_a_word_stops_the_release(monkeypatch: pytest.MonkeyPatch) -> None:
    changelog = "# Changelog\n\n## [Unreleased]\n\n### Features\n\n- None.\n"
    monkeypatch.setattr(Path, "read_text", lambda *_: changelog)
    monkeypatch.setattr("sys.argv", ["release_notes.py", "0.9.0"])
    with pytest.raises(SystemExit, match="says nothing of"):
        main()


def test_the_first_version_has_none_before() -> None:
    assert release_notes.git("describe", "--tags", "--match=never") == ""
