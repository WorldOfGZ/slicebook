"""Photos keep the picture and nothing else."""

import io
from typing import Any

import pytest
from conftest import Browser
from library import folder, manifest, new_project, picture, reload, upload
from PIL import ExifTags, Image, ImageCms

from slicebook.core.config import get_settings


def _add(browser: Browser, project: dict[str, Any], content: bytes, **fields: object) -> Any:
    body = {"upload_id": upload(browser, project, content), **fields}
    return browser.send("POST", f"/projects/{project['id']}/photos", body)


def _stored(project: dict[str, Any], name: str = "photo.jpg") -> Image.Image:
    return Image.open(io.BytesIO((folder(project) / "_attachments" / name).read_bytes()))


def _taken_at_home() -> bytes:
    """A photo from a phone held upright: position, serial number, date, thumbnail, comment."""
    exif = Image.Exif()
    exif[ExifTags.Base.Make] = "PhoneMaker"
    exif[ExifTags.Base.BodySerialNumber] = "SN-123456"
    exif[ExifTags.Base.DateTime] = "2026:12:21 14:03:00"
    exif[ExifTags.Base.Orientation] = 6
    exif.get_ifd(ExifTags.IFD.GPSInfo).update(
        {1: "N", 2: (48.0, 51.0, 24.0), 3: "E", 4: (2.0, 21.0, 7.0)}
    )
    xmp = b"<x:xmpmeta xmlns:x='adobe:ns:meta/'>Secret street</x:xmpmeta>"
    return picture((80, 40), exif=exif, xmp=xmp, comment=b"Secret comment")


def test_a_photo_taken_at_home_does_not_say_where(admin: Browser) -> None:
    """Nothing of what the camera wrote reaches the library."""
    sent = _taken_at_home()
    before = Image.open(io.BytesIO(sent)).getexif()
    assert before.get_ifd(ExifTags.IFD.GPSInfo), "the test needs a photo with a position"

    project = new_project(admin)
    photo = _add(admin, project, sent, caption="On the shelf").json()
    # Turned the right way up, since the note about it goes too.
    assert (photo["width"], photo["height"], photo["caption"]) == (40, 80, "On the shelf")

    files = [path for path in get_settings().library_dir.rglob("*") if path.is_file()]
    kept = b"".join(path.read_bytes() for path in files)
    for secret in (b"PhoneMaker", b"SN-123456", b"2026:12:21", b"Secret", b"Exif", b"http://ns"):
        assert secret in sent or secret == b"http://ns"
        assert secret not in kept
    stored = _stored(project)
    assert stored.size == (40, 80)
    assert not stored.getexif()
    assert not {"exif", "xmp", "comment", "icc_profile"} & stored.info.keys()
    assert not list(get_settings().uploads_dir.iterdir())
    kept_as = {"caption": "On the shelf", "file": "photo.jpg", "framing": 50}
    assert manifest(project)["photos"] == [kept_as]


def test_colours_survive_without_their_profile(admin: Browser) -> None:
    """The profile goes, so the colours are converted to the usual ones first."""
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    project = new_project(admin)
    assert _add(admin, project, picture(icc_profile=profile)).status_code == 201
    red, green, blue = _stored(project).convert("RGB").getpixel((5, 5))  # pyright: ignore
    assert abs(red - 200) < 6 and abs(green - 40) < 6 and abs(blue - 30) < 6
    assert _add(admin, project, picture(icc_profile=b"not a profile")).status_code == 201


@pytest.mark.parametrize("kind", ["PNG", "WEBP"])
def test_other_formats_become_a_jpeg(admin: Browser, kind: str) -> None:
    """What is transparent turns white, not black."""
    content = io.BytesIO()
    Image.new("RGBA", (30, 30), (0, 0, 0, 0)).save(content, kind)
    project = new_project(admin)
    assert _add(admin, project, content.getvalue()).status_code == 201
    stored = _stored(project)
    assert (stored.format, stored.convert("L").getpixel((3, 3))) == ("JPEG", 255)


def test_a_large_photo_is_reduced(admin: Browser) -> None:
    """Enough to look closely at a print."""
    project = new_project(admin)
    photo = _add(admin, project, picture((6000, 3000))).json()
    assert (photo["width"], photo["height"]) == (2560, 1280)


def _blank(width: int, height: int) -> bytes:
    content = io.BytesIO()
    Image.new("1", (width, height)).save(content, "PNG")
    return content.getvalue()


def test_what_is_not_a_photo_is_refused(admin: Browser) -> None:
    """A page, a drawing that could hold a script, a file cut short, a bomb."""
    project = new_project(admin)
    for wrong in (
        b"<html></html>",
        b"<svg xmlns='http://www.w3.org/2000/svg'/>",
        picture()[:200],
        # A few kilobytes that take 56 million points.
        _blank(8000, 7000),
        picture(kind="GIF"),
    ):
        answer = _add(admin, project, wrong)
        assert (answer.status_code, answer.json()["code"]) == (422, "unreadable_photo")
    assert reload(admin, project)["photos"] == []


def test_a_photo_and_its_preview(admin: Browser) -> None:
    """The browser asks each time: someone who signed out does not leave photos behind."""
    project = new_project(admin)
    photo = _add(admin, project, picture((1600, 1200))).json()
    base = f"/projects/{project['id']}/photos/{photo['id']}"
    full, small = admin.send_raw(f"{base}/content"), admin.send_raw(f"{base}/preview")
    assert Image.open(io.BytesIO(full.content)).size == (1600, 1200)
    assert Image.open(io.BytesIO(small.content)).size == (800, 600)
    assert full.headers["Cache-Control"] == "private, no-cache"
    assert admin.send_raw(f"{base}/preview").content == small.content
    known = {"If-None-Match": full.headers["ETag"]}
    assert admin.send_raw(f"{base}/content", headers=known).status_code == 304

    other = new_project(admin, "Vase")
    elsewhere = f"/projects/{other['id']}/photos/{photo['id']}/preview"
    assert admin.send("GET", elsewhere).status_code == 404


def test_what_small_pictures_show_of_a_photo(admin: Browser) -> None:
    """The middle until someone moves it. Lists and the search follow, for the photo they show."""
    project = new_project(admin)
    first = _add(admin, project, picture((60, 80)), caption="Front").json()
    second = _add(admin, project, picture((80, 20))).json()
    assert (first["framing"], second["framing"]) == (50, 50)
    path = f"/projects/{project['id']}/photos"

    def shown() -> tuple[str, int]:
        (listed,) = admin.send("GET", "/projects").json()
        (found,) = admin.send("GET", "/search?q=desk").json()
        assert (found["cover"], found["cover_framing"]) == (
            listed["cover"],
            listed["cover_framing"],
        )
        return listed["cover"], listed["cover_framing"]

    changed = admin.send("PATCH", f"{path}/{first['id']}", {"framing": 0}).json()
    assert (changed["framing"], changed["caption"]) == (0, "Front"), "nothing else changes"
    admin.send("PATCH", f"{path}/{second['id']}", {"framing": 100})
    assert shown() == (first["id"], 0)
    admin.send("PUT", f"/projects/{project['id']}/cover", {"item_id": second["id"]})
    assert shown() == (second["id"], 100)
    named = admin.send("PATCH", f"{path}/{second['id']}", {"caption": "Side"}).json()
    assert (named["framing"], named["caption"]) == (100, "Side")
    for wrong in (-1, 101, 1.5, "top"):
        assert admin.send("PATCH", f"{path}/{first['id']}", {"framing": wrong}).status_code == 422

    # The trash gives it back as it was.
    admin.send("DELETE", f"{path}/{second['id']}")
    assert shown() == (first["id"], 0)
    (entry,) = admin.send("GET", "/trash").json()
    admin.send("POST", f"/trash/{entry['id']}/restore")
    assert shown() == (second["id"], 100)


def test_a_project_without_a_photo_has_nothing_to_frame(admin: Browser) -> None:
    """The middle, which changes nothing."""
    new_project(admin)
    (listed,) = admin.send("GET", "/projects").json()
    assert (listed["cover"], listed["cover_framing"]) == (None, 50)


def test_a_deleted_photo_is_gone(admin: Browser) -> None:
    """With its preview."""
    project = new_project(admin)
    body = {"upload_id": upload(admin, project, picture())}
    path = f"/projects/{project['id']}/photos"
    photo = admin.send("POST", path, body).json()
    assert admin.send("POST", path, body).json() == photo, "asked twice, added once"
    admin.send_raw(f"{path}/{photo['id']}/preview")
    assert len(list(get_settings().previews_dir.iterdir())) == 1
    changed = admin.send("PATCH", f"{path}/{photo['id']}", {"caption": "Front"}).json()
    assert changed["caption"] == "Front"
    assert admin.send("DELETE", f"{path}/{photo['id']}").status_code == 204
    assert not list(get_settings().previews_dir.iterdir())
    assert not (folder(project) / "_attachments").exists()
