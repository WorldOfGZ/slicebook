"""Forms read while they arrive (core/forms.py)."""

import pytest

from slicebook.core.forms import Form, Malformed, boundary_of

# As libcurl writes it, which every slicer uses.
CONTENT = bytes(range(256)) * 3 + b"\r\n--not the mark\r\n--mar\r\n-"
FORM = (
    b'--mark\r\nContent-Disposition: form-data; name="print"\r\n\r\nfalse\r\n'
    b'--mark\r\nContent-Disposition: form-data; name="path"\r\n\r\n\r\n'
    b'--mark\r\nContent-Disposition: form-data; name="file"; '
    b'filename="C:\\\\a\\\\arm \\"1\\".gcode"\r\n'
    b"Content-Type: application/octet-stream\r\n\r\n" + CONTENT + b"\r\n--mark--\r\nand more"
)


@pytest.mark.parametrize("size", [1, 2, 3, 7, 64, 1000, len(FORM)])
def test_a_form_is_the_same_however_it_is_cut(size: int) -> None:
    """The network cuts anywhere, in the middle of a mark too."""
    kept = bytearray()
    form = Form(b"mark", kept.extend)
    for start in range(0, len(FORM), size):
        form.feed(FORM[start : start + size])
    assert form.done
    assert kept == CONTENT
    assert form.fields == {"print": "false", "path": ""}
    assert form.filename == 'arm "1".gcode'


def _read(content: bytes) -> tuple[Form, bytes]:
    kept = bytearray()
    form = Form(b"mark", kept.extend)
    form.feed(content)
    return form, bytes(kept)


def _part(heading: bytes, content: bytes = b"x") -> bytes:
    return b"--mark\r\nContent-Disposition: form-data" + heading + b"\r\n\r\n" + content + b"\r\n"


@pytest.mark.parametrize(
    ("written", "read"),
    [
        ("Boîte.gcode".encode(), "Boîte.gcode"),
        ("Boîte.gcode".encode("latin-1"), "Boîte.gcode"),
        (b"arm%22.gcode", 'arm".gcode'),
        (b"../../etc/arm.gcode", "arm.gcode"),
        (b"", ""),
    ],
)
def test_a_name_is_read_as_it_was_written(written: bytes, read: str) -> None:
    """In the letters of today, or in those of an old Windows. Without its folders."""
    form, kept = _read(_part(b'; name="file"; filename="' + written + b'"') + b"--mark--")
    assert (form.filename, kept) == (read, b"x")


def test_only_one_file_is_taken() -> None:
    """A second one is left aside, and so is what has no name."""
    file = b'; name="file"; filename="%s.gcode"'
    content = _part(file % b"a", b"first") + _part(file % b"b", b"second") + _part(b"", b"lost")
    form, kept = _read(content + b"--mark--")
    assert (form.filename, kept, form.fields, form.done) == ("a.gcode", b"first", {}, True)


@pytest.mark.parametrize(
    "content",
    [
        b"--mark\r\n" + b"x" * 10_000,
        b"--marked\r\n",
        _part(b'; name="path"', b"x" * 10_000),
        b"".join(_part(b'; name="%d"' % number) for number in range(30)),
    ],
)
def test_what_comes_around_a_file_is_short(content: bytes) -> None:
    """It is held in memory, unlike the file."""
    with pytest.raises(Malformed):
        _read(content)


def test_what_is_cut_short_is_not_done() -> None:
    """The caller then refuses it."""
    form, _kept = _read(FORM[:-40])
    assert not form.done


@pytest.mark.parametrize(
    ("header", "boundary"),
    [
        ("multipart/form-data; boundary=mark", b"mark"),
        ('Multipart/Form-Data;charset=utf-8; boundary="a mark"', b"a mark"),
        ("application/json", None),
        ("multipart/form-data", None),
        ("", None),
    ],
)
def test_the_mark_is_in_the_heading(header: str, boundary: bytes | None) -> None:
    """Without one, it is not a form."""
    if boundary:
        assert boundary_of(header) == boundary
    else:
        with pytest.raises(Malformed):
            boundary_of(header)
