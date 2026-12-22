"""Reading a Klipper printer."""

from collections.abc import Iterator

import pytest
from integrations.moonraker import FakePrinter, fake_printer

from slicebook.integrations.contract import (
    IntegrationError,
    Job,
    JobFilament,
    PrinterActivity,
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
