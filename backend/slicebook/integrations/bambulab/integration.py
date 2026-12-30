"""Reads what a printer of Bambu Lab is doing, on its own network, without its cloud.

It keeps no list of what it did: a print is only known by those who were there. The connection stays
open between two looks, and what the printer said meanwhile is read in its order.

Checked against an A1 mini with the firmware 01.09, without LAN mode nor developer mode, and without
an AMS (docs/adr/0042).
"""

import hashlib
import re
import secrets
import time
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints, ValidationError

from slicebook.core import untrusted
from slicebook.integrations.bambulab.link import Files, Report, Reports
from slicebook.integrations.bounds import Amount, Count, Line, Word
from slicebook.integrations.contract import (
    Finished,
    IntegrationError,
    Job,
    JobFilament,
    LeftOut,
    Loaded,
    PrinterActivity,
    PrinterSource,
    PrinterState,
    Problem,
    Traces,
)
from slicebook.metadata import sent, values

_ACTIVITIES = {"RUNNING": PrinterActivity.PRINTING, "PAUSE": PrinterActivity.PAUSED}
_WELL, _BADLY = "FINISH", "FAILED"
# What the printer calls a print that did not come from a cloud.
_NO_NUMBER = {"", "0"}
# What holds the spool of a printer without an AMS.
_OUTSIDE = "254"
# In seconds. Out of reach for longer than that, nobody can say when a print ended.
_BLIND = 120
# A connection that fell sooner than that would only fall again.
_STEADY = 60
# As many as Slicebook proposes, to fill in a print.
_REMEMBERED = 25
# How many looks try to read the file under way. The printer may be busy at first.
_TRIES = 3
# Of a file: the pictures of its plate, and the start of its G-code.
_LONGEST, _LONGEST_NOTE = 2 * 1024 * 1024, 64 * 1024
_PATIENCE = 10
# Of a line of the folder of notes, and far more objects than fit on a plate.
_LONGEST_ENTRY, _MOST_OBJECTS = 500, 5000
_NOTES = "/cache"
_CARD = "/sdcard"
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_ENTRY = re.compile(
    rf" (?P<month>{'|'.join(_MONTHS)}) +(?P<day>\d{{1,2}}) +(?P<clock>\d\d:\d\d|\d{{4}}) "
    r"(?P<name>(?P<plate>\d{1,4})_(?P<stem>.+)\.bbl)$"
)


class Settings(BaseModel):
    """Where the printer is, and what opens it."""

    host: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, max_length=253, pattern=r"^[0-9A-Za-z]([0-9A-Za-z.:-]*)$"
        ),
    ]
    code: SecretStr


class _Known(BaseModel):
    # Other versions say more, or write a number as a text.
    model_config = ConfigDict(extra="ignore", coerce_numbers_to_str=True)


class _Spool(_Known):
    tray_type: Word = ""
    tray_color: Word = ""


class _Changer(_Known):
    tray_now: Word = ""


class _Said(_Known):
    """What matters of what it says."""

    gcode_state: Word = ""
    gcode_file: Line = ""
    subtask_name: Line = ""
    task_id: Word = ""
    mc_percent: Amount = 0
    # In minutes.
    mc_remaining_time: Amount = 0
    layer_num: Count = 0
    total_layer_num: Count = 0
    # The objects that someone stopped, as the G-code numbers them.
    s_obj: Annotated[list[Count], Field(max_length=_MOST_OBJECTS)] = []
    ams: _Changer = _Changer()
    vt_tray: _Spool = _Spool()

    @property
    def key(self) -> str:
        """What tells a print from another, as long as nobody starts the same one again."""
        return self.subtask_name if self.task_id in _NO_NUMBER else self.task_id

    @property
    def file(self) -> str:
        """Its name, which says the same whether it came from the cloud or from the card."""
        name = self.subtask_name or self.gcode_file.rpartition("/")[2]
        whole = not name or name.lower().endswith((".3mf", ".gcode"))
        return name if whole else f"{name}.3mf"


@dataclass
class _Work:
    """The print under way."""

    key: str
    job: Job
    # Of the monotonic clock. None when it had started before anyone looked.
    began: float | None
    filament: list[JobFilament] = field(default_factory=list)
    tries: int = 0


class BambuLab(PrinterSource):
    """A printer."""

    settings_type = Settings

    def __init__(self, settings: Settings) -> None:
        self._host, self._code = settings.host, settings.code.get_secret_value().strip()
        self._known: Callable[[str], bool] = lambda _serial: True
        self._line: Reports | None = None
        self._serial = ""
        # What it said since it was first asked, one report over the other.
        self._report: Report = {}
        self._said = _Said()
        # When it was last heard, by the monotonic clock.
        self._heard: float | None = None
        self._work: _Work | None = None
        # Replaced and never changed: others read it meanwhile.
        self._ended: tuple[Finished, ...] = ()

    def close(self) -> None:
        """Hang up. What was seen stays."""
        line, self._line = self._line, None
        if line:
            line.close()

    def expect(self, known: Callable[[str], bool]) -> None:
        """Its serial number is in its certificate, which it shows before it gets the code."""
        self._known = known

    def proof(self) -> str | None:
        """Its serial number."""
        return self._serial or None

    def state(self) -> PrinterState:
        """What it is doing now."""
        try:
            self._listen()
        except BaseException:
            self.close()
            raise
        activity = _ACTIVITIES.get(self._said.gcode_state, PrinterActivity.IDLE)
        work = self._work
        if work is None:
            return PrinterState(activity)
        if work.job.traces is None and work.tries < _TRIES:
            work.tries += 1
            self._read_file(work)
        said = self._said
        return PrinterState(
            activity,
            work.job,
            progress=min(1.0, max(0.0, said.mc_percent / 100)),
            left=round(said.mc_remaining_time * 60) or None,
            loaded=self._loaded(work),
            left_out=LeftOut(work.job.file, [str(one) for one in said.s_obj])
            if said.s_obj
            else None,
        )

    def last_job(self) -> str:
        """Not a number of the printer: it gives none to what is printed from its own card."""
        return self._ended[-1].id if self._ended else "0"

    def finished(self, after: str | None = None) -> list[Finished]:
        """What was seen. Of what ended while nobody looked, only the last one is known."""
        ended = list(self._ended)
        if after is None:
            return ended
        known = [one.id for one in ended]
        if after in known:
            return ended[known.index(after) + 1 :]
        # Slicebook started again. What the printer still shows may be what was seen before that.
        seen = after.partition("-")[0]
        return [one for one in ended if one.id != seen]

    def digest(self, job: Job) -> str:
        """Never asked: what is on the printer is not a file that people have."""
        raise IntegrationError(Problem.UNEXPECTED)

    # What it says

    def _listen(self) -> None:
        if line := self._line:
            try:
                self._take(line.lately())
            except IntegrationError as exc:
                steady = time.monotonic() - line.opened > _STEADY
                if exc.problem != Problem.UNREACHABLE or not steady:
                    raise
                self.close()
            else:
                return
        self._line = Reports(self._host, self._code, self._known)
        self._serial = self._line.serial
        self._take(self._line.whole(), first=True)

    def _take(self, reports: list[Report], *, first: bool = False) -> None:
        for said in reports:
            report = _kept(said, _Said)
            self._report = report if first else _over(self._report, report)
            before = self._said
            try:
                self._said = _Said.model_validate(self._report)
            except ValidationError as exc:
                raise IntegrationError(Problem.UNEXPECTED) from exc
            self._follow(before, first=first)
            first = False
        self._heard = time.monotonic()

    def _follow(self, before: _Said, *, first: bool) -> None:
        """See prints start and end."""
        said, work = self._said, self._work
        same = work is not None and work.key == said.key
        if said.gcode_state in _ACTIVITIES:
            # The same one may also have started again while nobody looked.
            if not same or (first and said.mc_percent < before.mc_percent):
                # Seen when it starts, unless this is the first thing that the printer says.
                began = None if first else time.monotonic()
                self._work = _Work(said.key, Job(said.file), began) if said.file else None
            return
        self._work = None
        if said.gcode_state not in {_WELL, _BADLY}:
            return
        if work and same:
            blind = self._heard is None or time.monotonic() - self._heard > _BLIND
            self._end(work, f"{self._mark()}-{secrets.token_hex(4)}", seen=not blind)
        elif first and said.file:
            self._find()

    def _find(self) -> None:
        """What had ended before anyone looked. It says neither when, nor how long it took."""
        mark = self._mark()
        if self._ended and self._ended[-1].id.partition("-")[0] == mark:
            return
        work = _Work(self._said.key, Job(self._said.file), None)
        self._read_file(work)
        self._end(work, mark, seen=False)

    def _end(self, work: _Work, name: str, *, seen: bool) -> None:
        said, worked, share = self._said, self._said.gcode_state == _WELL, 1.0
        if not worked:
            # The printer does not weigh what it lays down: its layers are the nearest thing.
            share = min(1.0, said.layer_num / max(1, said.total_layer_num))
        done = Finished(
            id=name,
            job=work.job,
            worked=worked,
            ended_at=datetime.now(UTC) if seen else None,
            seconds=round(time.monotonic() - work.began)
            if seen and work.began is not None
            else None,
            filament=[replace(one, grams=round(one.grams * share, 2)) for one in work.filament],
        )
        self._ended = (*self._ended, done)[-_REMEMBERED:]

    def _mark(self) -> str:
        """What tells the last print apart, once Slicebook starts again. Its name is not in it."""
        said = self._said
        told = "/".join((self._serial, said.gcode_state, said.key))
        return hashlib.sha256(told.encode()).hexdigest()[:8]

    def _loaded(self, work: _Work) -> list[Loaded | None]:
        """The spool outside, which people describe on the screen. An AMS was never tried."""
        spool = self._said.vt_tray
        material = values.words(spool.tray_type)
        if self._said.ams.tray_now != _OUTSIDE or len(work.filament) != 1 or not material:
            return []
        return [Loaded(material, values.color(f"#{spool.tray_color}"))]

    # Its files

    def _read_file(self, work: _Work) -> None:
        """What the slicer sent. Without it, only the name says where a print comes from."""
        try:
            with closing(Files(self._host, self._code, self._serial)) as files:
                found = _described(files, self._stems())
        except IntegrationError:
            return
        if found is None:
            return
        work.job = Job(work.job.file, traces=Traces(found.plate, found.drawings, found.md5))
        work.filament = [
            JobFilament(one.type, one.color, one.grams or 0) for one in found.filaments
        ]

    def _stems(self) -> list[str]:
        """How the printer may have called its note about the print."""
        names = (self._said.gcode_file.rpartition("/")[2], self._said.subtask_name)
        return [re.sub(r"\.3mf$", "", name, flags=re.IGNORECASE) for name in names if name]


def _described(files: Files, stems: list[str]) -> sent.Sent | None:
    """Read the note of a print, which says where its file is, then the start of that file."""
    note = _note(files.listing(_NOTES), stems)
    if note is None:
        return None
    plate, name = note
    path = _path(files.beginning(f"{_NOTES}/{name}", longest=_LONGEST_NOTE, seconds=_PATIENCE))
    if path is None:
        return None

    def enough(some: bytes) -> bool:
        return bool(sent.read(some, plate).filaments)

    return sent.read(files.beginning(path, enough, longest=_LONGEST, seconds=_PATIENCE), plate)


def _note(lines: list[str], stems: list[str]) -> tuple[int, str] | None:
    """The newest note about a print: "1_Cube.bbl" for the first plate of "Cube"."""
    found = []
    for line in lines:
        entry = _ENTRY.search(line) if len(line) <= _LONGEST_ENTRY else None
        if entry is None or entry["stem"] not in stems:
            continue
        # Those that are older than six months have a year in place of a time. The others do not say
        # it: December comes before January. The clock of a printer may be a little ahead.
        month = (_MONTHS.index(entry["month"]) - datetime.now(UTC).month + 11) % 12
        when = (":" in entry["clock"], month, int(entry["day"]), entry["clock"])
        found.append((when, int(entry["plate"]), entry["name"]))
    return max(found)[1:] if found else None


def _path(note: bytes) -> str | None:
    """Where the file is, for who reads it from outside."""
    try:
        path: Any = untrusted.loads(note).get("file path")
    except AttributeError, ValueError:
        return None
    if not isinstance(path, str) or not path.lower().endswith(".3mf"):
        return None
    return path.removeprefix(_CARD)


def _kept(report: Report, kind: type[BaseModel]) -> Report:
    """What matters of a report. The rest would pile up for as long as the line stays open."""
    found: Report = {}
    for name, about in kind.model_fields.items():
        if name not in report:
            continue
        value, inside = report[name], about.annotation
        if isinstance(value, dict) and isinstance(inside, type) and issubclass(inside, BaseModel):
            value = _kept(value, inside)
        found[name] = value
    return found


def _over(old: Report, new: Report) -> Report:
    """A report says what changed, also inside of what it holds."""
    found = dict(old)
    for name, value in new.items():
        before = found.get(name)
        if isinstance(before, dict) and isinstance(value, dict):
            found[name] = _over(before, value)
        else:
            found[name] = value
    return found


INTEGRATION = BambuLab
