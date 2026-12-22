"""Pictures are written again from their pixels. The rest is tested through the API."""

from pathlib import Path

import pytest
from library import picture
from PIL import Image

from slicebook.metadata import pixels


def test_a_photo_is_turned_reduced_and_flattened(tmp_path: Path) -> None:
    """Whatever its colours are."""
    source, copy = tmp_path / "source", tmp_path / "copy"
    source.write_bytes(picture((6000, 3000)))
    assert pixels.photo(source, copy) == (2560, 1280)
    Image.new("RGBA", (40, 30), (255, 0, 0, 0)).save(source, "PNG")
    assert pixels.photo(source, copy) == (40, 30)
    with Image.open(copy) as kept:
        assert (kept.format, kept.mode, kept.getpixel((5, 5))) == ("JPEG", "RGB", (255,) * 3)


def test_a_drawing_keeps_what_is_transparent(tmp_path: Path) -> None:
    """The object stands on the page, without a background."""
    source, copy = tmp_path / "source", tmp_path / "copy"
    Image.new("RGBA", (40, 30), (255, 0, 0, 0)).save(source, "PNG")
    assert pixels.drawing(source, copy) == (40, 30)
    with Image.open(copy) as kept:
        assert (kept.format, kept.getchannel("A").getextrema()) == ("WEBP", (0, 0))


@pytest.mark.parametrize(("kind", "size"), [("photo", (8000, 7000)), ("drawing", (1601, 10))])
def test_a_picture_that_is_too_large_is_refused(
    tmp_path: Path, kind: str, size: tuple[int, int]
) -> None:
    """Before its points are read."""
    source = tmp_path / "source"
    Image.new("1", size).save(source, "PNG")
    with pytest.raises(pixels.Refused):
        pixels.KINDS[kind](source, tmp_path / "copy")
