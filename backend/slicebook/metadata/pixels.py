"""Write a picture again, from its pixels alone, in a process of its own (services/isolated.py).

Pictures come from anywhere, and the libraries that read them are large. Nothing else of the file is
kept: no position, no date, no camera (docs/adr/0011).

    python -m slicebook.metadata.pixels photo|drawing <picture> <copy>
"""

import io
import sys
from contextlib import suppress
from pathlib import Path

from PIL import Image, ImageCms, ImageOps

from slicebook.metadata import limit

# Enough to look closely at a print. The original is never kept.
_LARGEST = (2560, 2560)
_LARGEST_DRAWING = 1600
QUALITY = 88
# A small file can hide a picture that fills the memory. Checked before anything is decoded.
_MOST = 50_000_000
# A JPEG can be read at a smaller size, unless it is progressive: all of it is then in memory.
_MOST_JPEG = 250_000_000
Image.MAX_IMAGE_PIXELS = None


class Refused(ValueError):
    """Not a picture, or too large."""


def photo(
    source: Path | io.BytesIO, copy: Path, largest: tuple[int, int] = _LARGEST
) -> tuple[int, int]:
    """The picture alone, upright, at a reasonable size, in the usual colours."""
    with Image.open(source, formats=("JPEG", "PNG", "WEBP")) as sent:
        shrinks = sent.format == "JPEG" and not sent.info.get("progressive")
        if sent.width * sent.height > (_MOST_JPEG if shrinks else _MOST):
            raise Refused
        sent.draft("RGB", largest)
        upright = ImageOps.exif_transpose(sent)
        upright.thumbnail(largest)
        flat = _flatten(upright)
    flat.save(copy, "JPEG", quality=QUALITY, optimize=True, progressive=True)
    return flat.size


def _flatten(picture: Image.Image) -> Image.Image:
    """Copy the pixels on a new picture, which leaves everything else behind."""
    profile = picture.info.get("icc_profile")
    if profile and picture.mode == "RGB":
        # Phones use wider colours, which look dull once the profile is gone.
        with suppress(ImageCms.PyCMSError, OSError):
            source = ImageCms.ImageCmsProfile(io.BytesIO(profile))
            converted = ImageCms.profileToProfile(picture, source, ImageCms.createProfile("sRGB"))
            picture = converted or picture
    flat = Image.new("RGB", picture.size, "white")
    if picture.has_transparency_data:
        layer = picture.convert("RGBA")
        flat.paste(layer, mask=layer)
    else:
        flat.paste(picture.convert("RGB"))
    return flat


def drawing(source: Path, copy: Path) -> tuple[int, int]:
    """What a browser drew, transparent parts included."""
    with Image.open(source, formats=("WEBP", "PNG")) as sent:
        if max(sent.size) > _LARGEST_DRAWING:
            raise Refused
        pixels = Image.new("RGBA", sent.size)
        pixels.paste(sent.convert("RGBA"))
    pixels.save(copy, "WEBP", quality=QUALITY)
    return pixels.size


KINDS = {"photo": photo, "drawing": drawing}

if __name__ == "__main__":
    limit.apply()
    width, height = KINDS[sys.argv[1]](Path(sys.argv[2]), Path(sys.argv[3]))
    sys.stdout.write(f"{width} {height}")
