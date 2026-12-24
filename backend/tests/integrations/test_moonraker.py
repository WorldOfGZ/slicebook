"""Reading a Klipper printer."""

from collections.abc import Iterator

import pytest
from integrations.moonraker import FakePrinter, fake_printer

from slicebook.integrations.contract import (
    IntegrationError,
    Job,
    JobFilament,
    LeftOut,
    Loaded,
    PrinterActivity,
    PrinterState,
    Problem,
)
from slicebook.integrations.moonraker.integration import Moonraker, Settings


@pytest.fixture
def printer() -> Iterator[FakePrinter]:
    """A pretend printer."""
    with fake_printer() as fake:
        yield fake


def _client(fake: FakePrinter, **more: str) -> Moonraker:
    return Moonraker(Settings.model_validate({"address": f"{fake.address}/", **more}))


def test_it_says_what_it_is_doing(printer: FakePrinter) -> None:
    """The progress leaves out what is not a movement, and the file is described once."""
    client = _client(printer)
    client.check()
    assert client.state().activity == PrinterActivity.IDLE
    printer.start("Pièce n°1_PLA_16m40s.gcode")
    printer.position = 350
    state = client.state()
    assert (state.activity, state.progress, state.left) == (PrinterActivity.PRINTING, 0.25, 750)
    assert state.job == Job("Pièce n°1_PLA_16m40s.gcode", 4, "SnapmakerOrca")
    printer.state = "paused"
    assert client.state().activity == PrinterActivity.PAUSED
    assert printer.asked.count(("GET", "/server/files/metadata")) == 1
    printer.state = "error"
    assert client.state().activity == PrinterActivity.STOPPED


def test_a_file_that_nobody_described(printer: FakePrinter) -> None:
    """Written by hand: there is still a progress."""
    printer.start("test.gcode")
    printer.metadata.clear()
    printer.position = 500
    state = _client(printer).state()
    assert (state.progress, state.left, state.job) == (0.25, None, Job("test.gcode"))


def test_what_is_loaded_for_each_filament(printer: FakePrinter) -> None:
    """The file numbers its filaments, and the printer says which head prints each one."""
    client = _client(printer)
    printer.start("a.gcode", filament_weight=[10, 0, 5])
    assert client.state().loaded == []
    brown, red = ("Acme", "PLA", "CB8748FF"), ("NONE", "PETG", "E72F1DFF")
    printer.load(None, ("Acme", "PLA", "FFFFFFFF"), brown, red, order=[2, 1, 3])
    assert client.state().loaded == [Loaded("PLA", "#cb8748", "Acme"), Loaded("PETG", "#e72f1d")]
    # A spool that was taken out, a head that is not there, and one that only has a colour.
    printer.load(brown, None, order=[1, 0, 7])
    assert client.state().loaded == [None, None]
    printer.load(("Acme", "NONE", "CB8748FF"))
    assert client.state().loaded == [None, None]
    printer.heads["extruder_map_table"] = [0]
    printer.heads["filament_type"] = ["PLA"]
    assert client.state().loaded == [Loaded("PLA", "#cb8748", "Acme"), None]
    # Another printer, for which the same word is something else.
    printer.heads["filament_exist"] = "yes"
    assert client.state().loaded == []


def test_objects_that_were_stopped(printer: FakePrinter) -> None:
    """While it prints, and until the next one starts."""
    client = _client(printer)
    printer.start("plate.gcode")
    assert client.state().left_out is None
    printer.stopped = ["ARM_ID_1_COPY_0"]
    assert client.state().left_out == LeftOut("plate.gcode", ["ARM_ID_1_COPY_0"])
    printer.end()
    assert client.state() == PrinterState(
        PrinterActivity.IDLE, left_out=LeftOut("plate.gcode", ["ARM_ID_1_COPY_0"])
    )
    printer.start("plate.gcode")
    assert client.state().left_out is None
    # Another program, which means something else by it.
    printer.stopped = {"arm": True}
    assert client.state().left_out is None


def test_nothing_that_tells_a_spool_from_its_twins_is_asked(
    printer: FakePrinter, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Snapmaker reads the chip of a spool, with its number."""
    client = _client(printer)
    asked: list[str] = []
    real = client._server.get

    def noted(path: str) -> object:
        asked.append(path)
        return real(path)

    monkeypatch.setattr(client._server, "get", noted)
    printer.start("a.gcode")
    client.state()
    (query,) = (path for path in asked if "objects" in path)
    assert query.partition("?")[2].split("&") == [
        "print_stats",
        "virtual_sdcard",
        "print_task_config=filament_vendor,filament_type,filament_color_rgba,filament_exist,"
        "extruder_map_table",
        # Neither their shape nor where they are: the file says it.
        "exclude_object=excluded_objects",
    ]


def test_jobs_that_ended_are_read_from_the_history(printer: FakePrinter) -> None:
    """What was really used, and the colours that were."""
    client = _client(printer)
    assert client.last_job() == "0"
    printer.start("old.gcode")
    printer.end()
    old = client.last_job()
    printer.start("one.gcode")
    printer.end()
    printer.start("two.gcode")
    printer.end("cancelled", used=100)
    printer.start("now.gcode")
    one, two = client.finished(old)
    assert (one.job.file, one.worked, one.seconds) == ("one.gcode", True, 1234)
    assert one.filament == [
        JobFilament("PLA", "#111111", 10),
        JobFilament("PETG", "#f0b010", 5),
    ]
    assert (two.job.file, two.worked) == ("two.gcode", False)
    assert [used.grams for used in two.filament] == [1, 0.5]
    assert client.last_job() == two.id
    assert client.finished(two.id) == []


def test_other_printers_name_things_otherwise(printer: FakePrinter) -> None:
    """Lists in place of texts, or a single weight."""
    printer.start("a.gcode", filament_colour=None, filament_colors=["#112233FF", "", "x"])
    printer.end()
    printer.start("b.gcode", filament_weight=None, filament_weight_total=7.5, filament_type=None)
    printer.end()
    printer.start("c.gcode", filament_weight=None)
    printer.end()
    a, b, c = _client(printer).finished("0")
    assert [used.color for used in a.filament] == ["#112233", None]
    assert b.filament == [JobFilament(None, "#111111", 7.5)]
    assert c.filament == []


def test_the_key_is_only_sent_when_there_is_one(printer: FakePrinter) -> None:
    """As Moonraker wants it."""
    _client(printer).check()
    assert printer.keys == {None}
    _client(printer, key="abc").check()
    assert printer.keys == {None, "abc"}


def test_failures(printer: FakePrinter) -> None:
    """A printer that starts is not a mistake in the settings."""
    client = _client(printer)
    for mood, problem in (
        (503, Problem.NOT_READY),
        (401, Problem.REFUSED),
        (404, Problem.UNEXPECTED),
    ):
        printer.mood = mood
        with pytest.raises(IntegrationError) as failure:
            client.state()
        assert failure.value.problem == problem
    printer.mood = None
    printer.start("a.gcode", b"12345")
    with pytest.raises(IntegrationError):
        client.digest(Job("a.gcode"))
    # Another file took its place in the meantime.
    for size in (4, 6):
        with pytest.raises(IntegrationError):
            client.digest(Job("a.gcode", size))


def test_answers_that_make_no_sense(printer: FakePrinter) -> None:
    """Said once in the settings, and never a crash."""
    client = _client(printer)
    with pytest.raises(IntegrationError) as failure:
        client.digest(Job("cube.gcode"))
    assert failure.value.problem == Problem.UNEXPECTED
    printer.start("cube.gcode")
    printer.end()
    printer.jobs[0]["job_id"] = "not a number"
    with pytest.raises(IntegrationError) as failure:
        client.finished("0")
    assert failure.value.problem == Problem.UNEXPECTED


def test_a_printer_that_goes_away_while_its_file_is_described(
    printer: FakePrinter, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It is away, and not printing a file that nobody knows."""
    client = _client(printer)
    printer.start("cube.gcode")
    real = client._server.get

    def gone(path: str) -> object:
        if "metadata" in path:
            raise IntegrationError(Problem.UNREACHABLE)
        return real(path)

    monkeypatch.setattr(client._server, "get", gone)
    with pytest.raises(IntegrationError) as failure:
        client.state()
    assert failure.value.problem == Problem.UNREACHABLE


def test_the_firmware_is_not_ready(printer: FakePrinter, monkeypatch: pytest.MonkeyPatch) -> None:
    """Moonraker answers, but not Klipper."""
    client = _client(printer)
    answer = {"result": {"klippy_connected": False}}
    monkeypatch.setattr(client._server, "get", lambda _path: answer)
    with pytest.raises(IntegrationError) as failure:
        client.check()
    assert failure.value.problem == Problem.NOT_READY
