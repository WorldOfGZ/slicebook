"""What is read from a printer of Bambu Lab: whatever it says, and never more than asked."""

import json
import socket
import ssl
import struct
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from integrations.bambulab import CODE, SERIAL, FakeBambu, fake_bambu, published
from library import archive
from metadata.test_readers import BAMBU, FIXTURES, png

from slicebook.integrations.bambulab import integration, link
from slicebook.integrations.bambulab.integration import BambuLab, Settings
from slicebook.integrations.contract import (
    Finished,
    IntegrationError,
    Job,
    JobFilament,
    LeftOut,
    Loaded,
    PrinterActivity,
    PrinterState,
    Problem,
    Traces,
)

PETG = BAMBU.replace("3.60,0.00,0.90", "4.00").replace("PLA;PLA;PETG", "PETG")
SENT = archive(
    **{
        "Metadata/plate_1.png": png(),
        "Metadata/plate_1.gcode.md5": b"0123456789ABCDEF0123456789ABCDEF",
        "Metadata/plate_1.gcode": PETG.encode() + b"G1 X10\n" * 40_000,
        "Metadata/slice_info.config": b"<config/>",
    }
)


@pytest.fixture
def mini(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[FakeBambu]:
    """A pretend printer."""
    with fake_bambu(monkeypatch, tmp_path) as fake:
        yield fake


@pytest.fixture
def source(mini: FakeBambu) -> Iterator[BambuLab]:
    """What reads it."""
    found = _reader()
    yield found
    found.close()


def _reader(code: str = CODE) -> BambuLab:
    return BambuLab(Settings.model_validate({"host": " 127.0.0.1 ", "code": code}))


def _problem(source: BambuLab) -> Problem:
    with pytest.raises(IntegrationError) as failure:
        source.state()
    return failure.value.problem


def _later(monkeypatch: pytest.MonkeyPatch, seconds: float) -> None:
    """Let time go by."""
    now = time.monotonic() + seconds
    monkeypatch.setattr(integration.time, "monotonic", lambda: now)


def test_a_print_from_its_start_to_its_end(
    mini: FakeBambu, source: BambuLab, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What it says while it prints, and what is left of it afterwards."""
    assert source.state() == PrinterState(PrinterActivity.IDLE)
    assert (source.last_job(), source.finished()) == ("0", [])
    mini.hold("Cube", SENT)
    mini.start(vt_tray={"tray_type": "PETG"})
    state = source.state()
    assert state == PrinterState(
        PrinterActivity.PRINTING,
        Job("Cube.3mf"),
        progress=0,
        left=600,
        # A report only says what changed, also inside of what it holds.
        loaded=[Loaded("PETG", "#ff9016")],
    )
    assert state.job
    assert state.job.traces
    (drawing,) = state.job.traces.drawings
    assert state.job.traces == Traces(1, [drawing], "0123456789abcdef0123456789abcdef")
    mini.say(mc_percent=62, mc_remaining_time=4, layer_num=20)
    mini.say(gcode_state="PAUSE", s_obj=[93])
    state = source.state()
    assert (state.activity, state.progress, state.left) == (PrinterActivity.PAUSED, 0.62, 240)
    assert state.left_out == LeftOut("Cube.3mf", ["93"])
    _later(monkeypatch, 100)
    mini.say(gcode_state="RUNNING")
    mini.say(gcode_state="FINISH", mc_percent=100, layer_num=40)
    assert source.state() == PrinterState(PrinterActivity.IDLE)
    (done,) = source.finished()
    assert done.ended_at
    assert datetime.now(UTC) - done.ended_at < timedelta(minutes=1)
    assert done.seconds in {100, 101}
    assert (done.job, done.worked) == (Job("Cube.3mf"), True)
    assert done.job.traces == Traces(1, [drawing], "0123456789abcdef0123456789abcdef")
    assert done.filament == [JobFilament("PETG", "#ffffff", 4)]
    assert source.last_job() == done.id
    assert source.finished(done.id) == []
    # Its file was read once, and it was asked one thing.
    assert [one for one in mini.wanted if one.startswith(("RETR", "LIST"))] == [
        "LIST /cache",
        "RETR /cache/1_Cube.bbl",
        "RETR /cache/Cube.3mf",
    ]
    assert mini.asked == [
        (f"device/{SERIAL}/request", {"pushing": {"sequence_id": "0", "command": "pushall"}})
    ]


def test_one_that_is_cancelled_then_started_again(mini: FakeBambu, source: BambuLab) -> None:
    """What was laid down counts for its part. The screen gives no number, but the same file."""
    mini.hold("Cube", SENT)
    source.state()
    mini.start()
    source.state()
    mini.say(layer_num=10)
    mini.say(gcode_state="FAILED", print_error=50348044)
    mini.say(gcode_file="", print_error=0)
    assert source.state().job is None
    (first,) = source.finished()
    assert (first.worked, first.filament) == (False, [JobFilament("PETG", "#ffffff", 1)])
    mini.say(gcode_state="IDLE", task_id="0", subtask_name="Cube.3mf")
    mini.start("Cube.3mf", "0")
    assert source.state().job == Job("Cube.3mf")
    mini.say(gcode_state="FINISH")
    # Between two looks: it is known all the same, and before the next one.
    mini.start("Vase", "1618")
    job = source.state().job
    assert (job, job and job.traces) == (Job("Vase.3mf"), None)
    (second,) = source.finished(first.id)
    assert (second.worked, second.job.file, second.id) != (first.worked, first.job.file, first.id)
    assert second.job.traces == first.job.traces


def test_what_ended_before_anyone_looked(mini: FakeBambu, source: BambuLab) -> None:
    """It is still shown by the printer, without a date. Its file says where it comes from."""
    mini.hold("Bed scraper.gcode", SENT, folder="model")
    ended = {"gcode_state": "FINISH", "task_id": "0", "subtask_name": "Bed scraper.gcode.3mf"}
    mini.report |= ended
    assert source.state() == PrinterState(PrinterActivity.IDLE)
    (done,) = source.finished()
    assert (done.ended_at, done.seconds, done.worked) == (None, None, True)
    assert done.job.file == "Bed scraper.gcode.3mf"
    assert done.job.traces
    assert done.filament[0].grams == 4
    assert source.last_job() == done.id
    # The same one after a restart, which says nothing of it to anyone.
    other = _reader()
    other.state()
    assert other.last_job() == done.id
    assert other.finished(done.id) == []
    assert other.finished("0") == other.finished() == [done]
    assert "scraper" not in done.id
    other.close()


def test_what_was_seen_is_not_found_again(mini: FakeBambu, source: BambuLab) -> None:
    """The printer still shows it when Slicebook starts again, or when the network comes back."""
    source.state()
    mini.start()
    source.state()
    mini.say(gcode_state="FINISH")
    source.state()
    (done,) = source.finished()
    source.close()
    source.state()
    assert source.finished() == [done]
    other = _reader()
    other.state()
    assert other.finished(done.id) == []
    other.close()


def test_what_ended_while_the_network_was_away(
    mini: FakeBambu, source: BambuLab, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After a moment without news, nobody knows when it ended, but still which one it was."""
    mini.start()
    assert source.state().job
    source.close()
    mini.report["gcode_state"] = "FINISH"
    _later(monkeypatch, 3600)
    source.state()
    (done,) = source.finished()
    assert (done.ended_at, done.seconds, done.worked) == (None, None, True)


def test_the_same_one_again_while_nobody_looked(
    mini: FakeBambu, source: BambuLab, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It is less far than it was. When it started is not known."""
    mini.start("Cube.3mf", "0", mc_percent=80)
    source.state()
    source.close()
    mini.report["mc_percent"] = 10
    source.state()
    mini.say(gcode_state="FINISH")
    _later(monkeypatch, 60)
    source.state()
    (done,) = source.finished()
    assert done.ended_at
    assert done.seconds is None


def test_a_line_that_falls_is_opened_again(
    mini: FakeBambu, source: BambuLab, monkeypatch: pytest.MonkeyPatch
) -> None:
    """At once when it was steady. Otherwise the next look does it, a little later."""
    source.state()
    mini.hang_up()
    assert _problem(source) == Problem.UNREACHABLE
    assert source.state().activity == PrinterActivity.IDLE
    _later(monkeypatch, 61)
    mini.hang_up()
    assert source.state().activity == PrinterActivity.IDLE
    assert len(mini.asked) == 3


@pytest.mark.parametrize("why", ["busy", "rude"])
def test_it_works_without_its_files(mini: FakeBambu, source: BambuLab, why: str) -> None:
    """The name is still known. The file is not asked for ever."""
    setattr(mini, why, True)
    mini.start()
    mini.note("Cube", {"file path": "/sdcard/cache/Cube.3mf"})
    states = [source.state() for _ in range(5)]
    assert {state.job for state in states} == {Job("Cube.3mf")}
    assert not any(state.job and state.job.traces for state in states)
    assert states[-1].loaded == []
    assert mini.wanted.count("LIST /cache") == 3


@pytest.mark.parametrize(
    "note", [[], {}, {"file path": 3}, {"file path": "/sdcard/cache/Cube.gcode"}]
)
def test_a_note_that_leads_nowhere(mini: FakeBambu, source: BambuLab, note: object) -> None:
    """It is a file of the printer: it may say anything."""
    mini.start()
    mini.note("Cube", note)
    assert source.state().job == Job("Cube.3mf")
    assert not any("Cube.3mf" in one for one in mini.wanted)


def test_the_newest_note_says_which_plate(mini: FakeBambu, source: BambuLab) -> None:
    """The same project printed several times, over the end of a year."""
    now = datetime.now(UTC)
    before = (now.replace(day=1) - timedelta(days=1)).strftime("%b %d 23:59")
    second = SENT.replace(b"plate_1", b"plate_2")
    mini.note("Cube", {}, 1, f"{now:%b %d} {now.year - 1}")
    mini.note("Cube", {}, 3, before)
    mini.note("Other", {}, 4)
    mini.listing += ["total 12", "drwxr-xr-x 1 root root 0 Dec 24 20:26 cache"]
    mini.hold("Cube", second, 2)
    mini.start()
    job = source.state().job
    assert job
    assert job.traces
    assert (job.traces.plate, len(job.traces.drawings)) == (2, 1)


def test_a_real_file_of_bambu_studio(mini: FakeBambu, source: BambuLab) -> None:
    """Two filaments: what is outside of the printer cannot be both."""
    mini.hold("Boxes", (FIXTURES / "bambu-studio-2.9.2.gcode.3mf").read_bytes())
    mini.start("Boxes")
    assert source.state().loaded == []
    mini.say(gcode_state="FINISH")
    source.state()
    (done,) = source.finished()
    assert [one.grams for one in done.filament] == [4.41, 1.67]


@pytest.mark.parametrize(
    "changed", [{"ams": {"tray_now": "1"}}, {"vt_tray": {"tray_type": ""}}, {"vt_tray": None}]
)
def test_a_spool_that_it_does_not_know(
    mini: FakeBambu, source: BambuLab, changed: dict[str, object]
) -> None:
    """Nothing is said rather than something wrong."""
    mini.hold("Cube", SENT)
    mini.report |= {name: value for name, value in changed.items() if value is not None}
    if None in changed.values():
        del mini.report["vt_tray"]
    mini.start()
    assert source.state().loaded == []


def test_no_name_at_all(mini: FakeBambu, source: BambuLab) -> None:
    """It moves, and does not say for what."""
    mini.report["gcode_state"] = "RUNNING"
    assert source.state() == PrinterState(PrinterActivity.PRINTING)
    mini.say(gcode_state="FINISH")
    assert source.state() == PrinterState(PrinterActivity.IDLE)
    assert source.finished() == []


def test_only_the_last_ones_are_remembered(mini: FakeBambu, source: BambuLab) -> None:
    """As many as are proposed to someone who writes a print down."""
    source.state()
    for number in range(1, 31):
        mini.start(f"Part {number}", str(number))
        mini.say(gcode_state="FINISH")
    source.state()
    ended = source.finished()
    assert [one.job.file for one in (ended[0], ended[-1])] == ["Part 6.3mf", "Part 30.3mf"]
    assert source.finished(ended[-3].id) == ended[-2:]


def test_the_code_is_only_told_to_a_printer_of_bambu_lab(
    mini: FakeBambu, source: BambuLab, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whatever answers there instead does not get it."""
    monkeypatch.setattr(
        link, "AUTHORITIES", integration.__file__.replace("integration.py", "authorities.pem")
    )
    assert _problem(source) == Problem.UNEXPECTED
    assert (mini.guests, mini.wanted) == ([], [])


@pytest.mark.parametrize("serial", ["printer.example", "x"])
def test_a_certificate_without_a_serial_number(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, serial: str
) -> None:
    """Its number is a part of the subject of its reports."""
    with fake_bambu(monkeypatch, tmp_path, serial) as fake:
        assert _problem(_reader()) == Problem.UNEXPECTED
        assert fake.asked == []


def test_old_versions_of_tls_are_refused(
    mini: FakeBambu, source: BambuLab, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Also where Python was built to accept them."""
    make, wrap = ssl.SSLContext.__new__, ssl.SSLContext.wrap_socket
    lowest: list[int] = []

    def lenient(cls: type[ssl.SSLContext], protocol: int) -> ssl.SSLContext:
        context = make(cls, protocol)
        context.minimum_version = ssl.TLSVersion.MINIMUM_SUPPORTED
        return context

    def watched(context: ssl.SSLContext, line: socket.socket, **how: Any) -> ssl.SSLSocket:
        if not how.get("server_side"):
            lowest.append(context.minimum_version)
        return wrap(context, line, **how)

    monkeypatch.setattr(ssl.SSLContext, "__new__", lenient)
    monkeypatch.setattr(ssl.SSLContext, "wrap_socket", watched)
    source.state()
    link.Files("127.0.0.1", CODE, SERIAL).close()
    assert set(lowest) == {ssl.TLSVersion.TLSv1_2}


def test_files_of_another_printer(mini: FakeBambu) -> None:
    """Two printers may take the address of each other."""
    with pytest.raises(IntegrationError) as failure:
        link.Files("127.0.0.1", CODE, "0309AB000000002")
    assert failure.value.problem == Problem.UNEXPECTED
    with pytest.raises(IntegrationError) as failure:
        link.Files("127.0.0.1", "87654321", SERIAL)
    assert failure.value.problem == Problem.REFUSED


def test_another_printer_does_not_get_the_code(mini: FakeBambu, source: BambuLab) -> None:
    """Bambu Lab made it too. It is asked who it is at each connection."""
    seen: list[str] = []

    def known(serial: str) -> bool:
        seen.append(serial)
        return len(seen) == 1

    source.expect(known)
    assert source.proof() is None
    source.state()
    assert (source.proof(), mini.codes) == (SERIAL, [CODE])
    source.close()
    assert _problem(source) == Problem.ANOTHER
    assert (seen, mini.codes) == ([SERIAL, SERIAL], [CODE])


def test_a_wrong_code(mini: FakeBambu) -> None:
    """It changes on the printer when someone asks for another one."""
    source = _reader("87654321")
    assert _problem(source) == Problem.REFUSED
    # Nothing says yet that this is the right printer.
    assert source.proof() is None


@pytest.mark.parametrize(
    ("welcome", "subscribed", "problem"),
    [(3, 0, Problem.NOT_READY), (0, 0x80, Problem.REFUSED)],
)
def test_a_printer_that_is_not_willing(
    mini: FakeBambu, source: BambuLab, welcome: int, subscribed: int, problem: Problem
) -> None:
    """It knows the code, and still says no."""
    mini.welcome, mini.subscribed = welcome, subscribed
    assert _problem(source) == problem


def test_a_printer_that_says_nothing(
    mini: FakeBambu, source: BambuLab, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It is only waited for a moment, also when it goes on about something else."""
    monkeypatch.setattr(link, "_ANSWER", 0.3)
    mini.silent = True
    assert _problem(source) == Problem.UNREACHABLE
    reports = link.Reports("127.0.0.1", CODE, lambda _serial: True)
    mini.tell({"info": {}})
    monkeypatch.setattr(link, "_ANSWER", 0)
    with pytest.raises(IntegrationError) as failure:
        reports.whole()
    assert failure.value.problem == Problem.NOT_READY
    reports.close()


def test_nobody_there(monkeypatch: pytest.MonkeyPatch) -> None:
    """Switched off for the night."""
    with socket.create_server(("127.0.0.1", 0)) as taken:
        monkeypatch.setattr(link, "REPORTS_PORT", taken.getsockname()[1])
    assert _problem(_reader()) == Problem.UNREACHABLE


@pytest.mark.parametrize(
    ("greeting", "problem"),
    [(b"", Problem.UNREACHABLE), (link.packet(0xD0), Problem.UNEXPECTED)],
)
def test_a_strange_welcome(
    mini: FakeBambu, source: BambuLab, greeting: bytes, problem: Problem
) -> None:
    """It leaves without a word, or says something else."""
    mini.greeting = greeting
    assert _problem(source) == problem


@pytest.mark.parametrize("message", [[], {"print": 3}, {"print": {"command": "ledctrl"}}])
def test_what_is_not_a_report(mini: FakeBambu, source: BambuLab, message: object) -> None:
    """It says other things as well."""
    source.state()
    mini.guests[0].sendall(link.packet(0x90, b"\0\1\0"))
    mini.tell(message)
    assert source.state() == PrinterState(PrinterActivity.IDLE)


@pytest.mark.parametrize(
    "raw",
    [
        published(b"not json"),
        published(json.dumps({"print": {"command": "push_status", "layer_num": {}}}).encode()),
        # Larger than anything it says, and a length that never ends.
        struct.pack("!B4B", 0x30, 0x80, 0x80, 0x80, 0x01),
        struct.pack("!B5B", 0x30, 0xFF, 0xFF, 0xFF, 0xFF, 0x01),
    ],
)
def test_what_nobody_can_read(mini: FakeBambu, source: BambuLab, raw: bytes) -> None:
    """The line is closed: what follows could be anything."""
    source.state()
    mini.guests[0].sendall(raw)
    assert _problem(source) == Problem.UNEXPECTED
    assert source.state().activity == PrinterActivity.IDLE


def test_a_long_message() -> None:
    """Its length takes several digits."""
    assert link.packet(0x30, b"x" * 321)[:3] == bytes([0x30, 0xC1, 0x02])


def test_its_files_are_never_read_whole(mini: FakeBambu) -> None:
    """Only as much as asked, or for as long."""
    content = bytes(300_000)
    mini.files["/large"] = mini.files["/small"] = content
    for longest, seconds in ((100_000, 10), (1_000_000, 0)):
        files = link.Files("127.0.0.1", CODE, SERIAL)
        found = files.beginning("/large", longest=longest, seconds=seconds)
        assert 0 < len(found) < len(content)
        files.close()
    files = link.Files("127.0.0.1", CODE, SERIAL)
    assert files.beginning("/small", lambda _some: False, longest=10**6, seconds=10) == content
    files.close()


def test_a_digest_is_not_for_this_printer() -> None:
    """What it holds is not a file that people have."""
    with pytest.raises(IntegrationError):
        _reader().digest(Job("Cube.3mf"))


@pytest.mark.parametrize("host", ["", "http://192.168.1.20", "a b", "printer/path"])
def test_addresses_that_are_refused(host: str) -> None:
    """A name or an address, and nothing around."""
    with pytest.raises(ValueError, match="host"):
        Settings.model_validate({"host": host, "code": CODE})


def test_finished_are_told_apart() -> None:
    """Two prints of the same file are two."""
    one = Finished("a-1", Job("Cube.3mf"), True, None, None)
    assert one != Finished("a-2", Job("Cube.3mf"), True, None, None)
