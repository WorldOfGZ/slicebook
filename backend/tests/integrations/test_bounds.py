"""Another server or a printer that says too much, or that never finishes (docs/adr/0050)."""

import json
import socket
import struct
import time
import zipfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from threading import Thread
from typing import Any

import pytest
from integrations.bambulab import CODE, SERIAL, FakeBambu, fake_bambu, published
from integrations.moonraker import FakePrinter, fake_printer
from integrations.spoolman import FakeSpoolman, fake_spoolman
from metadata.test_readers import BAMBU
from metadata.test_sent import _archive, _sent

from slicebook.core import untrusted
from slicebook.integrations import outgoing, patience
from slicebook.integrations.bambulab import integration, link
from slicebook.integrations.bambulab.integration import BambuLab
from slicebook.integrations.bambulab.integration import Settings as BambuSettings
from slicebook.integrations.contract import IntegrationError, Job, Problem
from slicebook.integrations.moonraker.integration import Moonraker
from slicebook.integrations.moonraker.integration import Settings as MoonrakerSettings
from slicebook.integrations.outgoing import Outgoing
from slicebook.integrations.spoolman.integration import Settings as SpoolmanSettings
from slicebook.integrations.spoolman.integration import Spoolman
from slicebook.metadata import sent, values
from slicebook.services import recognition

# In seconds. What is measured here took minutes or hours before.
SOON = 3


@contextmanager
def _quick() -> Iterator[None]:
    started = time.monotonic()
    yield
    assert time.monotonic() - started < SOON


@contextmanager
def _refused(problem: Problem = Problem.UNEXPECTED) -> Iterator[None]:
    with pytest.raises(IntegrationError) as failure:
        yield
    assert failure.value.problem == problem


@contextmanager
def _server(answer: Callable[[socket.socket], None]) -> Iterator[str]:
    """Something that answers whatever it wants, once."""
    door = socket.create_server(("127.0.0.1", 0))

    def serve() -> None:
        with suppress(OSError):
            guest = door.accept()[0]
            with guest:
                guest.recv(65536)
                answer(guest)

    thread = Thread(target=serve)
    thread.start()
    try:
        yield f"http://127.0.0.1:{door.getsockname()[1]}"
    finally:
        door.close()
        thread.join()


def _drip(guest: socket.socket) -> None:
    for _ in range(400):
        guest.sendall(b"x")
        time.sleep(0.05)


@pytest.mark.parametrize(
    "start",
    [
        # It never ends its headings, or its content.
        b"HTTP/1.1 200 OK\r\nX-Long: ",
        b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\n",
    ],
)
def test_an_answer_that_never_ends(monkeypatch: pytest.MonkeyPatch, start: bytes) -> None:
    """Each byte comes in time, and the whole does not."""
    monkeypatch.setattr(outgoing, "_PATIENCE", 0.4)

    def answer(guest: socket.socket) -> None:
        guest.sendall(start)
        _drip(guest)

    with _server(answer) as address, _quick(), _refused(Problem.UNREACHABLE):
        Outgoing(address).get("/")


def test_a_line_that_opens_too_late() -> None:
    """Time was over before there was anything to hang up on."""
    one, other = socket.socketpair()
    with one, other, patience.Patience(0) as limit:
        limit._timer.join()
        limit.watch(one)
        assert other.recv(1) == b""


def test_an_answer_in_crumbs() -> None:
    """A chunk for each byte, after a large one."""

    def answer(guest: socket.socket) -> None:
        guest.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n")
        large = b'"' + b"x" * (9 * 1024 * 1024)
        guest.sendall(f"{len(large):x}\r\n".encode() + large + b"\r\n")
        guest.sendall(b"1\r\ny\r\n" * 20_000 + b'1\r\n"\r\n0\r\n\r\n')

    with _server(answer) as address, _quick():
        assert len(Outgoing(address).get("/")) == 9 * 1024 * 1024 + 20_000


def test_an_answer_packed_several_times() -> None:
    """Nobody does it for something that is worth reading."""

    def answer(guest: socket.socket) -> None:
        guest.sendall(b"HTTP/1.1 200 OK\r\nContent-Encoding: gzip, gzip\r\n\r\n")

    with _server(answer) as address, _refused():
        Outgoing(address).get("/")


@pytest.mark.parametrize("content", [b'{"name": "\\ud800"}', b"[" * 100_000, b'"\xff"', b"{"])
def test_json_that_cannot_be_written_again(content: bytes) -> None:
    """Refused where it comes in, and not when something is made of it."""
    with pytest.raises(ValueError):
        untrusted.loads(content)


def test_json_with_an_emoji() -> None:
    """Two halves make a character."""
    assert untrusted.loads(json.dumps({"name": "\U0001f600"}).encode()) == {"name": "\U0001f600"}
    assert untrusted.loads('{"name": "\u00e9"}'.encode()) == {"name": "\u00e9"}


# Names


@pytest.mark.parametrize(
    "name",
    ["a" + "_" * 200_000 + "b.stl", "a" + ".stl" * 200_000, "a" + "._v1" * 100_000 + ".stl"],
)
def test_a_name_as_long_as_one_wants(name: str) -> None:
    """The time that it takes grows with the square of its length."""
    with _quick():
        recognition.core(name)


# Moonraker


@pytest.fixture
def printer() -> Iterator[FakePrinter]:
    """A pretend Klipper printer, with a print that ended."""
    with fake_printer() as fake:
        fake.start("cube.gcode")
        fake.end()
        yield fake


def _moonraker(fake: FakePrinter) -> Moonraker:
    return Moonraker(MoonrakerSettings.model_validate({"address": fake.address}))


@pytest.mark.parametrize(
    "said",
    [
        {"filename": "." * 1_000_000 + "x"},
        {"end_time": 1e300},
        {"end_time": -5.0},
        {"print_duration": float("inf")},
        {"metadata": {"filament_weights": [1.0] * 10_000}},
        {"metadata": {"size": 10**40}},
        {"filename": "\ud800"},
    ],
)
def test_a_job_that_makes_no_sense(printer: FakePrinter, said: dict[str, Any]) -> None:
    """Refused as a whole: the printer is said to answer something else."""
    printer.jobs[0] |= said
    with _quick(), _refused():
        _moonraker(printer).finished()


def test_a_printer_that_only_pulled_its_filament_back(printer: FakePrinter) -> None:
    """A little less than nothing is nothing."""
    printer.jobs[0]["filament_used"] = -0.8
    (done,) = _moonraker(printer).finished()
    assert [one.grams for one in done.filament] == [0, 0]


def test_more_jobs_than_asked_for(printer: FakePrinter) -> None:
    """Only those that were asked for are looked at."""
    printer.jobs = printer.jobs * 100
    real = _moonraker(printer)
    server = Outgoing(printer.address)
    answer = server.get("/server/history/list?limit=100&order=desc")
    assert len(answer["result"]["jobs"]) == 100
    real._server.get = lambda _path: answer  # type: ignore[method-assign, assignment]
    assert len(real.finished()) == 25


@pytest.mark.parametrize("file", ["../../../reboot", "a/../b.gcode", "./a.gcode", "/a.gcode"])
def test_a_name_that_leads_out_of_the_files(printer: FakePrinter, file: str) -> None:
    """The key of the printer would go with the question."""
    before = len(printer.asked)
    with _refused():
        _moonraker(printer).digest(Job(file, 4))
    assert len(printer.asked) == before


# Spoolman


@pytest.fixture
def spoolman() -> Iterator[FakeSpoolman]:
    """A pretend server."""
    with fake_spoolman() as fake:
        yield fake


@pytest.mark.parametrize(
    "said",
    [
        {"name": "x" * 1000},
        {"name": "\ud800"},
        {"price": float("inf")},
        {"weight": 1e300},
    ],
)
def test_a_filament_that_makes_no_sense(spoolman: FakeSpoolman, said: dict[str, Any]) -> None:
    """It would stay in the prints that were written down."""
    spoolman.spools[1]["filament"] |= said
    client = Spoolman(SpoolmanSettings.model_validate({"address": spoolman.address}))
    with _refused():
        client.spools()


def test_a_price_that_nobody_can_pay(spoolman: FakeSpoolman) -> None:
    """A weight that is nearly nothing, or a price below zero, gives no price."""
    client = Spoolman(SpoolmanSettings.model_validate({"address": spoolman.address}))
    for price, weight in ((20, 1e-300), (-20, 1000)):
        spoolman.spools[1]["filament"] |= {"price": price, "weight": weight}
        assert client.spools()[0].price_per_kg is None


def test_more_spools_than_anyone_has(spoolman: FakeSpoolman) -> None:
    """Every page with a price would go through all of them."""
    spoolman.spools = {number: {**spoolman.spools[1], "id": number} for number in range(5001)}
    client = Spoolman(SpoolmanSettings.model_validate({"address": spoolman.address}))
    with _refused():
        client.spools()


# Bambu Lab


@pytest.fixture
def mini(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[FakeBambu]:
    """A pretend printer."""
    with fake_bambu(monkeypatch, tmp_path) as fake:
        yield fake


@pytest.fixture
def source(mini: FakeBambu) -> Iterator[BambuLab]:
    """What reads it."""
    assert mini
    found = BambuLab(BambuSettings.model_validate({"host": "127.0.0.1", "code": CODE}))
    yield found
    found.close()


def test_only_what_matters_of_a_report_is_kept(mini: FakeBambu, source: BambuLab) -> None:
    """What the printer adds each time would fill the memory."""
    source.state()
    for number in range(20):
        mini.tell(
            {
                "print": {
                    "command": "push_status",
                    f"new_{number}": "x" * 1000,
                    "ams": {f"new_{number}": "x" * 1000, "tray_now": "254"},
                }
            }
        )
        source.state()
    assert len(json.dumps(source._report)) < 1000


@pytest.mark.parametrize(
    "said",
    [
        {"subtask_name": "." * 50_000 + "x"},
        {"s_obj": list(range(6000))},
        {"mc_percent": float("inf")},
        {"gcode_state": {"a": "b"}},
        {"subtask_name": "\ud800"},
    ],
)
def test_a_report_that_makes_no_sense(
    mini: FakeBambu, source: BambuLab, said: dict[str, Any]
) -> None:
    """The line is opened again, and the printer has another chance."""
    source.state()
    mini.tell({"print": {"command": "push_status", **said}})
    with _quick(), _refused():
        source.state()
    source.state()


def test_a_printer_that_talks_without_end(
    mini: FakeBambu, source: BambuLab, monkeypatch: pytest.MonkeyPatch
) -> None:
    """In size, in number, or in time."""
    source.state()
    monkeypatch.setattr(link, "_LARGEST_LOOK", 1000)
    mini.tell({"print": {"command": "push_status", "note": "x" * 2000}})
    with _refused():
        source.state()
    monkeypatch.setattr(link, "_LARGEST_LOOK", 1024 * 1024)
    monkeypatch.setattr(link, "_MOST_REPORTS", 3)
    source.state()
    for _ in range(5):
        mini.say(mc_percent=1)
    with _refused():
        source.state()


def test_a_printer_that_answers_byte_by_byte(
    mini: FakeBambu, source: BambuLab, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The lock of all the printers is held meanwhile."""
    source.state()
    monkeypatch.setattr(link, "_EXCHANGE", 0.4)
    (guest,) = mini.guests
    slow = published(b'{"print": {}}' + b" " * 1000)

    def talk() -> None:
        with suppress(OSError):
            for one in slow:
                guest.sendall(bytes([one]))
                time.sleep(0.05)

    thread = Thread(target=talk)
    thread.start()
    # Another look starts afresh, so only what the line itself does is of interest here.
    with _quick(), _refused(Problem.UNREACHABLE):
        source._line.lately()  # type: ignore[union-attr]
    source.close()
    thread.join()


def _files(mini: FakeBambu, source: BambuLab) -> link.Files:
    assert mini.report
    source.state()
    return link.Files("127.0.0.1", CODE, SERIAL)


@pytest.mark.parametrize(
    "answer",
    ["227 " + "1" * 5000, "227-a\r\n" + "227-b\r\n" * 3000 + "227 c", "227 (1,2,3"],
)
def test_an_answer_about_files_that_does_not_end(
    mini: FakeBambu, source: BambuLab, monkeypatch: pytest.MonkeyPatch, answer: str
) -> None:
    """The library of Python goes back and forth in it."""
    files = _files(mini, source)
    monkeypatch.setattr(link._Implicit, "putcmd", lambda *_: None)
    lines = iter(["200 Well", *answer.split("\r\n")])

    class Said:
        def readline(self, size: int) -> str:
            return next(lines)[:size]

        def close(self) -> None:
            """Nothing to close."""

    files._server.file = Said()  # type: ignore[assignment]
    with _quick(), _refused():
        files.listing("/cache")
    files.close()


def test_a_listing_made_to_be_long() -> None:
    """One line that looks like the start of many entries."""
    line = " Jan 1 2024 1_" * 70_000
    with _quick():
        assert integration._note([line, " Jan 1 2024 1_Cube.bbl"], ["Cube"]) == (1, "1_Cube.bbl")
        assert integration._path(b"[" * 60_000) is None


def test_a_file_given_by_another_printer(
    mini: FakeBambu, source: BambuLab, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With a certificate of the same maker: only the first line had been looked at."""
    files = _files(mini, source)
    seen = iter(["SOMEONEELSE00001"])
    monkeypatch.setattr(link, "_serial_of", lambda _line: next(seen))
    with _refused():
        files.listing("/cache")
    files.close()


# The start of a file that a printer gives


def _entry(name: bytes, content: bytes, flags: int = 0, how: int = 0) -> bytes:
    head = struct.pack(
        "<4s5H3I2H", b"PK\x03\x04", 20, flags, how, 0, 0, 0, len(content), 0, len(name), 0
    )
    return head + name + content


GCODE = b"Metadata/plate_1.gcode"


@pytest.mark.parametrize(
    "content",
    [
        # Thousands of files that hold nothing, or that each unpack to a megabyte.
        _entry(b"x", b"\x03\x00", how=8) * 60_000,
        _archive({f"a{n}": bytes(1024 * 1024) for n in range(300)}, zipfile.ZIP_DEFLATED),
        # A file that looks like its own end at each step.
        _entry(b"x", b"", flags=8)
        + b"".join(b"PK\x07\x08" + b"\0\0\0\0" + struct.pack("<I", 12 * n) for n in range(150_000)),
        # The same picture and the same G-code again and again.
        _entry(b"Metadata/plate_1.png", b"") * 30_000,
        _entry(GCODE, BAMBU.encode() + b"; filament used [g] = " + b"1," * 5000) * 100,
    ],
    ids=["empty", "large", "ends", "pictures", "gcodes"],
)
def test_a_file_made_to_keep_the_server_busy(content: bytes) -> None:
    """It is read in the server itself, while the lock of all the printers is held."""
    with _quick():
        found = sent.read(content[: 2 * 1024 * 1024], 1)
    assert len(found.drawings) <= 1


def test_numbers_that_do_not_end() -> None:
    """They say nothing, instead of taking the watch of the printer down."""
    digits = b"9" * 5000
    gcode = BAMBU.encode().replace(b"; total layer number: 40", b"; total layer number: " + digits)
    long = b"; total layer number: " + digits + b"\n"
    assert sent.read(_entry(GCODE, gcode.replace(b"\n", b"\n" + long, 1)), 1).filaments
    sliced = (
        b'<config><plate><metadata key="index" value="1"/><metadata key="prediction" value="%b"/>'
    )
    slices = _sent(**{"Metadata/slice_info.config": sliced % digits + b"</plate></config>"})
    slices[f"Metadata/plate_{digits.decode()}.png"] = b""
    del slices["Metadata/plate_1.gcode"]
    assert sent.read(_archive(slices, zipfile.ZIP_STORED), 1).filaments == []
    text = digits.decode()
    assert (values.number(text), values.numbers(f"{text}, 2"), values.plate(text)) == (
        None,
        [0, 2],
        None,
    )
    assert len(values.numbers("1," * 1000)) == 256
    assert values.seconds("999999999d 1h") is None
