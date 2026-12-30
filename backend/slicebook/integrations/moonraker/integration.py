"""Reads what a Klipper printer is doing, from Moonraker. Only reads: no command is ever sent.

Checked against a Snapmaker U1 as it comes, whose Moonraker says a little more than others do.
"""

import re
from datetime import UTC, datetime
from typing import Annotated, Any
from urllib.parse import quote

from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError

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
)
from slicebook.integrations.outgoing import Address, Outgoing

_ACTIVITIES = {
    "printing": PrinterActivity.PRINTING,
    "paused": PrinterActivity.PAUSED,
    "error": PrinterActivity.STOPPED,
}
_COLOR = re.compile(r"^#?([0-9a-fA-F]{6})")
# Jobs looked at once: more than anyone prints while Slicebook is away for an evening.
_JOBS = 25
# Far more than any printer can load, or than fits on a plate.
_MOST_FILAMENTS, _MOST_OBJECTS = 256, 5000
# The year 3000, in seconds.
_LAST = 32_503_680_000
# Less filament than this on a plate is a purge line.
_CRUMBS = 0.05
# What the heads of a Snapmaker hold. It reads a chip on the spools: its number is never asked.
_HEADS = "filament_vendor,filament_type,filament_color_rgba,filament_exist,extruder_map_table"
# How it writes that it does not know.
_NOTHING = {"", "NONE"}


class Settings(BaseModel):
    """Where the printer is."""

    address: Address
    key: SecretStr | None = None


class _Known(BaseModel):
    # Newer versions say more.
    model_config = ConfigDict(extra="ignore")


type _Each[T] = Annotated[list[T], Field(max_length=_MOST_FILAMENTS)]


class _PrintStats(_Known):
    state: Word
    filename: Line | None = None


class _Card(_Known):
    progress: Amount = 0
    file_position: Count | None = None


class _Heads(_Known):
    # One for each head.
    filament_vendor: _Each[Word] = []
    filament_type: _Each[Word] = []
    filament_color_rgba: _Each[Word] = []
    filament_exist: _Each[bool] = []
    # The head that prints each filament of the file.
    extruder_map_table: _Each[int] = []


class _Objects(_Known):
    # Klipper keeps them until the next job starts.
    excluded_objects: Annotated[list[Line], Field(max_length=_MOST_OBJECTS)] = []


class _Status(_Known):
    print_stats: _PrintStats
    virtual_sdcard: _Card
    # Klipper answers with nothing for what a printer does not have.
    print_task_config: Any = None
    exclude_object: Any = None


class _Metadata(_Known):
    size: Count | None = None
    slicer: Word | None = None
    estimated_time: Amount | None = None
    gcode_start_byte: Count | None = None
    gcode_end_byte: Count | None = None
    filament_total: Amount | None = None
    filament_weight_total: Amount | None = None
    # One for each filament: "PLA;PETG", and lists whose name depends on the version.
    filament_type: Line | None = None
    filament_colour: Line | None = None
    filament_colors: _Each[Word] | None = None
    filament_weight: _Each[Amount] | None = None
    filament_weights: _Each[Amount] | None = None


class _Job(_Known):
    job_id: Annotated[str, Field(max_length=60)]
    filename: Line
    status: Word
    end_time: Annotated[float, Field(ge=0, le=_LAST)] | None = None
    print_duration: Amount = 0
    filament_used: Amount = 0
    metadata: _Metadata = _Metadata()


class _History(_Known):
    jobs: list[_Job]


class _Server(_Known):
    klippy_connected: bool


class Moonraker(PrinterSource):
    """A printer."""

    settings_type = Settings

    def __init__(self, settings: Settings) -> None:
        key = settings.key.get_secret_value() if settings.key else ""
        self._server = Outgoing(
            settings.address.rstrip("/"), headers={"X-Api-Key": key} if key else None
        )
        # The file under way: read once, not every few seconds.
        self._about: tuple[str, _Metadata] | None = None

    def check(self) -> None:
        """Make sure that it is Moonraker that answers, and that it has found the printer."""
        if not self._read(_Server, "/server/info").klippy_connected:
            raise IntegrationError(Problem.NOT_READY)

    def state(self) -> PrinterState:
        """What it is doing now."""

        class Answer(_Known):
            status: _Status

        path = (
            f"/printer/objects/query?print_stats&virtual_sdcard&print_task_config={_HEADS}"
            "&exclude_object=excluded_objects"
        )
        status = self._read(Answer, path).status
        activity = _ACTIVITIES.get(status.print_stats.state, PrinterActivity.IDLE)
        file = status.print_stats.filename
        left_out = _left_out(status.exclude_object, file)
        if activity == PrinterActivity.IDLE or not file:
            self._about = None
            return PrinterState(activity, left_out=left_out)
        about = self._metadata(file)
        progress = _progress(status.virtual_sdcard, about)
        return PrinterState(
            activity,
            Job(file, about.size, about.slicer),
            progress=round(progress, 4),
            left=round(about.estimated_time * (1 - progress)) if about.estimated_time else None,
            loaded=_loaded(status.print_task_config, about),
            left_out=left_out,
        )

    def last_job(self) -> str:
        """Identifiers grow, and are written in hexadecimal."""
        ended = [job for job in self._history() if job.status != "in_progress"]
        return ended[0].job_id if ended else "0"

    def finished(self, after: str | None = None) -> list[Finished]:
        """From the history that the printer keeps."""
        found = []
        for job in self._history():
            if after is not None and _number(job.job_id) <= _number(after):
                break
            if job.status != "in_progress" and job.end_time:
                found.append(_describe(job))
        return found[::-1]

    def digest(self, job: Job) -> str:
        """Read the whole file. Only asked when one of the same size is known."""
        if job.size is None:
            raise IntegrationError(Problem.UNEXPECTED)
        if not {"", ".", ".."}.isdisjoint(job.file.split("/")):
            # It would lead out of the files of the printer, to something else at its address.
            raise IntegrationError(Problem.UNEXPECTED)
        return self._server.digest(f"/server/files/gcodes/{quote(job.file)}", job.size)

    def _history(self) -> list[_Job]:
        # A printer may give more than it was asked for.
        return self._read(_History, f"/server/history/list?limit={_JOBS}&order=desc").jobs[:_JOBS]

    def _metadata(self, file: str) -> _Metadata:
        if self._about is None or self._about[0] != file:
            try:
                path = f"/server/files/metadata?filename={quote(file, safe='')}"
                self._about = file, self._read(_Metadata, path)
            except IntegrationError as exc:
                if exc.problem != Problem.UNEXPECTED:
                    raise
                # Not read by the printer yet, or not from a slicer.
                return _Metadata()
        return self._about[1]

    def _read[T: BaseModel](self, kind: type[T], path: str) -> T:
        answer: Any = self._server.get(path)
        try:
            return kind.model_validate(answer["result"])
        except (ValidationError, KeyError, TypeError) as exc:
            raise IntegrationError(Problem.UNEXPECTED) from exc


def _number(job_id: str) -> int:
    try:
        return int(job_id, 16)
    except ValueError as exc:
        raise IntegrationError(Problem.UNEXPECTED) from exc


def _progress(card: _Card, about: _Metadata) -> float:
    """Without the pictures and the settings around the movements, which take no time."""
    start, end = about.gcode_start_byte, about.gcode_end_byte
    progress = card.progress
    if card.file_position is not None and start is not None and end is not None and end > start:
        progress = (card.file_position - start) / (end - start)
    return min(1.0, max(0.0, progress))


def _describe(job: _Job) -> Finished:
    about = job.metadata
    # One that was stopped used a part of what the file announces.
    share = 1.0
    if about.filament_total and job.filament_used:
        share = min(1.5, max(0.0, job.filament_used / about.filament_total))
    materials = (about.filament_type or "").split(";")
    colors = about.filament_colors or (about.filament_colour or "").split(";")
    return Finished(
        id=job.job_id,
        job=Job(job.filename, about.size, about.slicer),
        worked=job.status == "completed",
        ended_at=datetime.fromtimestamp(job.end_time or 0, UTC),
        seconds=round(job.print_duration) or None,
        filament=[
            JobFilament(_at(materials, rank), _color(_at(colors, rank)), round(grams * share, 2))
            for rank, grams in _weights(about)
        ],
    )


def _weights(about: _Metadata) -> list[tuple[int, float]]:
    """The filaments that are used, with their rank in the file."""
    weights = about.filament_weights or about.filament_weight
    if not weights:
        weights = [about.filament_weight_total] if about.filament_weight_total else []
    return [(rank, grams) for rank, grams in enumerate(weights) if grams >= _CRUMBS]


def _left_out(said: Any, file: str | None) -> LeftOut | None:
    """What someone stopped, for the printers that can go on without it."""
    try:
        labels = _Objects.model_validate(said or {}).excluded_objects
    except ValidationError:
        return None
    return LeftOut(file, labels) if file and labels else None


def _loaded(said: Any, about: _Metadata) -> list[Loaded | None]:
    """What is in the head of each filament, for the printers that say it."""
    try:
        heads = _Heads.model_validate(said or {})
    except ValidationError:
        # Another printer, which means something else by it.
        return []
    if not heads.extruder_map_table:
        return []
    found = []
    for rank, _grams in _weights(about):
        table = heads.extruder_map_table
        head = table[rank] if rank < len(table) else -1
        found.append(_head(heads, head) if 0 <= head < len(heads.filament_exist) else None)
    return found


def _head(heads: _Heads, head: int) -> Loaded | None:
    material = _at(heads.filament_type, head)
    if not heads.filament_exist[head] or material is None:
        return None
    return Loaded(
        material,
        _color(_at(heads.filament_color_rgba, head)),
        _at(heads.filament_vendor, head),
    )


def _at(values: list[str], rank: int) -> str | None:
    value = values[rank].strip() if rank < len(values) else ""
    return None if value in _NOTHING else value


def _color(text: str | None) -> str | None:
    color = _COLOR.match(text or "")
    return f"#{color[1].lower()}" if color else None


INTEGRATION = Moonraker
