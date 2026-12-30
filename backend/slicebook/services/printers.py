"""Printers: what they are doing, and what they propose to write down (docs/adr/0021).

What a printer is doing stays in memory, for the time it is shown. A job that comes from a project
becomes an offer when it ends. Of any other job, nothing is kept: neither its name nor its date.
People who know better can say where a job under way comes from, or fill in a print from what the
printer remembers (docs/adr/0029).
"""

import uuid
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timedelta
from threading import Event, Lock, Thread
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from slicebook.core import crypto
from slicebook.core.database import open_database
from slicebook.core.errors import AppError, ErrorCode
from slicebook.core.logging import get_logger
from slicebook.integrations import catalogue
from slicebook.integrations.contract import (
    Capability,
    Finished,
    IntegrationError,
    Job,
    JobFilament,
    LeftOut,
    Loaded,
    Manifest,
    PrinterActivity,
    PrinterSource,
    PrinterState,
    Problem,
)
from slicebook.models import (
    AuditAction,
    FileVersion,
    Offer,
    Print,
    Printer,
    Project,
    ProjectFile,
    Result,
    User,
)
from slicebook.models.base import utc_now
from slicebook.services import audit, costs, instance, integration_settings, recognition, rights
from slicebook.services.integration_settings import FormField, Values

logger = get_logger(__name__)

# An offer that nobody answered is forgotten.
OFFERED = timedelta(days=7)
# Seconds between two looks: at a printer that works, that waits, and that is switched off.
_WORKING, _WAITING, _AWAY = 5, 20, 60
# A printer writes its history a moment after it says that it has finished.
_LOOKS_BACK = 3
# A file may be added while it prints: how many looks before trying again to recognise it.
_AGAIN = 6
# Jobs that a printer remembers, for someone who writes a print down.
_REMEMBERED = 25


@dataclass(frozen=True)
class Live:
    """What a printer is doing."""

    problem: Problem | None = None
    state: PrinterState | None = None
    match: recognition.Match | None = None


@dataclass
class _Watched:
    """A printer that is being looked at."""

    settings: Values
    source: PrinterSource
    live: Live = field(default_factory=Live)
    job: Job | None = None
    # How many more times to look for jobs that ended.
    look_back: int = _LOOKS_BACK
    # How many looks at a job that nobody recognises.
    unknown: int = 0
    # What was in the printer for each filament of the last job that was under way, and its file.
    loaded: tuple[str, Sequence[Loaded | None]] | None = None
    # The objects that it stopped before the end, of the last job.
    left_out: LeftOut | None = None
    _read: tuple[Job, str] | None = None

    def digest(self, job: Job) -> str:
        """The content of a job. A file can be large: read once."""
        if self._read is None or self._read[0] != job:
            self._read = job, self.source.digest(job)
        return self._read[1]

    def remember(self, job: Job, loaded: Sequence[Loaded | None]) -> None:
        """Keep what is loaded: a printer forgets a spool as soon as it is taken out."""
        before = self.loaded[1] if self.loaded and self.job == job else ()
        if len(before) == len(loaded):
            loaded = [now or then for now, then in zip(loaded, before, strict=True)]
        self.loaded = job.file, loaded

    def used(self, done: Finished) -> list[JobFilament]:
        """The filament of a job that ended: what was in the printer, or else what its file says."""
        known, self.loaded = self.loaded, None
        if known is None or known[0] != done.job.file or len(known[1]) != len(done.filament):
            return done.filament
        return [
            replace(
                one,
                material=loaded.material or one.material,
                color=loaded.color or one.color,
                brand=loaded.brand,
                loaded=True,
            )
            if loaded
            else one
            for one, loaded in zip(done.filament, known[1], strict=True)
        ]

    def stopped(self, done: Finished) -> list[str]:
        """The objects of a job that ended which were stopped before."""
        known, self.left_out = self.left_out, None
        return list(known.labels) if known and known.file == done.job.file else []


_watched: dict[uuid.UUID, _Watched] = {}
_one_by_one = Lock()


# Settings


def kinds() -> list[Manifest]:
    """The kinds of printers that exist."""
    return [
        manifest
        for manifest in catalogue.manifests().values()
        if Capability.PRINTER_SOURCE in manifest.capabilities
    ]


def configured(db: Session) -> Sequence[Printer]:
    """The printers, by name."""
    return db.scalars(select(Printer).order_by(Printer.name, Printer.id)).all()


def linked(db: Session) -> list[Printer]:
    """Those that can be read. The others are only there for their prices (docs/adr/0026)."""
    return [printer for printer in configured(db) if printer.integration]


def form(printer: Printer) -> list[FormField]:
    """What links a printer."""
    if printer.integration is None:
        return []
    return integration_settings.form(printer.integration, printer.settings)


@dataclass(frozen=True)
class Described:
    """What someone says of a printer. None: nothing, so it stays as it is."""

    name: str
    # What reads it, and how.
    kind: str | None
    settings: Values
    # Empty: slicers call it by its name.
    slicer_name: str | None
    costs: Values


def add(db: Session, actor: User, described: Described) -> Printer:
    """Add a printer. The jobs it did before are not looked at."""
    printer = Printer(settings={}, costs={}, created_by=actor.id)
    _describe(db, printer, described)
    db.add(printer)
    return _saved(db, actor, printer)


def change(db: Session, actor: User, printer_id: uuid.UUID, described: Described) -> Printer:
    """Change a printer."""
    printer = _find(db, printer_id)
    _describe(db, printer, described)
    return _saved(db, actor, printer)


def _describe(db: Session, printer: Printer, described: Described) -> None:
    kind = described.kind or printer.integration
    if kind is None and described.settings:
        raise AppError(ErrorCode.WRONG_SETTINGS, "Nothing reads this printer", 422)
    if kind is not None:
        if kind not in {manifest.id for manifest in kinds()}:
            raise AppError(ErrorCode.NOT_FOUND, "Unknown kind of printer", 404)
        old = printer.settings if kind == printer.integration else {}
        settings = integration_settings.validated(kind, old, described.settings)
        if settings != printer.settings:
            # Maybe another printer now, which works on something else.
            printer.claimed = None
        if kind != printer.integration or integration_settings.retyped(kind, old, settings):
            # Whoever types a secret gives it to what answers at the address, whatever was there.
            printer.identity = None
        printer.settings = settings
        printer.integration = kind
    printer.name = described.name
    if described.slicer_name is not None:
        printer.slicer_name = described.slicer_name or None
    printer.costs = costs.checked(db, printer.costs, described.costs)


def remove(db: Session, actor: User, printer_id: uuid.UUID) -> None:
    """Forget a printer. The prints that it did stay."""
    db.delete(_find(db, printer_id))
    audit.record(db, AuditAction.INTEGRATION_CHANGED, actor, detail="printer: off")
    db.commit()
    _let_go(printer_id)


def _find(db: Session, printer_id: uuid.UUID) -> Printer:
    printer = db.get(Printer, printer_id)
    if printer is None:
        raise AppError(ErrorCode.NOT_FOUND, "Unknown printer", 404)
    return printer


def _saved(db: Session, actor: User, printer: Printer) -> Printer:
    audit.record(db, AuditAction.INTEGRATION_CHANGED, actor, detail="printer: on")
    db.commit()
    _let_go(printer.id)
    if printer.integration:
        # At once, so that the form says whether it works.
        look(db, printer)
        wake()
    return printer


def _let_go(printer_id: uuid.UUID) -> None:
    """Forget what a printer said, and hang up."""
    with _one_by_one:
        if watched := _watched.pop(printer_id, None):
            watched.source.close()


# Looking


def live(printer: Printer) -> Live | None:
    """What a printer was doing a moment ago. Nothing before the first look."""
    watched = _watched.get(printer.id)
    return watched.live if watched else None


def look(db: Session, printer: Printer) -> None:
    """See what a printer is doing, and whether something ended. Never raises."""
    with _one_by_one:
        _try(db, printer)


def _try(db: Session, printer: Printer) -> None:
    try:
        _look(db, printer)
    except IntegrationError as exc:
        _failed(printer, exc.problem)
    except Exception as exc:
        db.rollback()
        logger.error(
            "looking at a printer failed",
            integration=printer.integration,
            error=type(exc).__name__,
            exc_info=exc,
        )
        _failed(printer, Problem.INTERNAL)


def _failed(printer: Printer, problem: Problem) -> None:
    watched = _watched.get(printer.id)
    if watched is None:
        return
    if watched.live.problem != problem:
        # Once: a printer that is switched off for the night is no news.
        logger.info(
            "a printer does not answer", integration=printer.integration, problem=problem.value
        )
    watched.live = Live(problem=problem)
    # Something may have ended in the meantime.
    watched.look_back = _LOOKS_BACK


def _look(db: Session, printer: Printer) -> None:
    if printer.integration is None:
        return
    watched = _watched.get(printer.id)
    if watched is None or watched.settings != printer.settings:
        source = integration_settings.start(printer.integration, printer.settings)
        if not isinstance(source, PrinterSource):
            raise IntegrationError(Problem.SETTINGS)
        if watched:
            watched.source.close()
        watched = _watched[printer.id] = _Watched(dict(printer.settings), source)
    state = _asked(db, printer, watched.source)
    before = watched.live
    if before.problem:
        logger.info("a printer answers again", integration=printer.integration)
    another = state.job != watched.job or before.state is None
    if another or before.state is None or before.state.activity != state.activity:
        watched.look_back = _LOOKS_BACK
    if state.left_out and state.job is None:
        # Of the job that has just ended.
        watched.left_out = state.left_out
    if watched.look_back:
        watched.look_back -= 1
        # Before the job under way: what someone said of the one that ended goes with it.
        _collect(db, printer, watched)
    if state.job and printer.claimed and not _about(printer.claimed, state.job):
        # The printer forgot the job that it was about, maybe while nobody looked.
        printer.claimed = None
        db.commit()
    watched.live = Live(state=state, match=_match(db, printer, watched, state.job, another=another))
    if state.job:
        watched.remember(state.job, state.loaded)
        watched.left_out = state.left_out
    watched.job = state.job


def _asked(db: Session, printer: Printer, source: PrinterSource) -> PrinterState:
    """What a printer is doing, if it is the one that took the secret the first time."""
    known = printer.identity
    source.expect(lambda proof: known is None or _identity(proof) == known)
    state = source.state()
    if known is None and (proof := source.proof()):
        # Only now: one that refuses the secret may not be the right one.
        printer.identity = _identity(proof)
        db.commit()
    return state


def _identity(proof: str) -> str:
    """A serial number is not kept as it is: it leads to who bought the printer."""
    return crypto.fingerprint("printer", proof)


def _match(
    db: Session, printer: Printer, watched: _Watched, job: Job | None, *, another: bool
) -> recognition.Match | None:
    """Where the job under way comes from, as far as anyone knows."""
    if job is None:
        return None
    if another:
        watched.unknown = 0
        claimed = _claimed(db, printer, job)
        if claimed:
            return claimed
    elif watched.live.match:
        return watched.live.match
    else:
        watched.unknown += 1
        if watched.unknown % _AGAIN:
            return None
    return recognition.recognise(db, job, lambda: watched.digest(job))


def _mark(job: Job) -> dict[str, Any]:
    """What tells a job from the next one. Its name is not kept as it is (docs/adr/0029)."""
    return {"job": crypto.fingerprint("job", job.file), "size": job.size}


def _about(claimed: dict[str, Any], job: Job) -> bool:
    """Whether what someone said was about this job."""
    mark = _mark(job)
    # The printer may only have read its size later on.
    sizes = {claimed.get("size"), job.size} - {None}
    return claimed.get("job", mark["job"]) == mark["job"] and len(sizes) <= 1


def _claimed(db: Session, printer: Printer, job: Job) -> recognition.Match | None:
    """What someone said of a job, while that version is there."""
    if printer.claimed is None or not _about(printer.claimed, job):
        return None
    version = db.get(FileVersion, uuid.UUID(printer.claimed["version_id"]))
    file = db.get(ProjectFile, version.file_id) if version else None
    if version is None or file is None:
        return None
    return recognition.described(file, version, printer.claimed["plate"])


def _collect(db: Session, printer: Printer, watched: _Watched) -> None:
    """Propose to write down what ended since the last time."""
    if printer.last_job is None:
        printer.last_job = watched.source.last_job()
        db.commit()
        return
    ended = watched.source.finished(printer.last_job)
    for done in ended:
        # The printer only knows it of the last one.
        stopped = watched.stopped(done) if done is ended[-1] else []
        # Forgotten with the job, also when it comes from no project.
        filament = watched.used(done)
        lately = done.ended_at is None or done.ended_at > utc_now() - OFFERED
        if instance.read(db).print_journal and lately:
            _propose(db, printer, watched, replace(done, filament=filament), stopped)
        # With the offer, in one step: it is never made twice.
        printer.last_job = done.id
        # A printer does one thing at a time: what someone said was about this one.
        printer.claimed = None
        db.commit()


def _propose(
    db: Session, printer: Printer, watched: _Watched, done: Finished, stopped: list[str]
) -> None:
    match = _claimed(db, printer, done.job) or recognition.recognise(
        db, done.job, lambda: watched.digest(done.job)
    )
    if match is None:
        return
    known = asdict(match)
    del known["file_id"]
    labels = _labels(db.get(FileVersion, match.version_id))
    db.add(
        Offer(
            **known,
            printer=printer.name,
            printed_at=done.ended_at or utc_now(),
            dated=done.ended_at is not None,
            result=_result(done, stopped),
            seconds=done.seconds,
            grams=grams(done),
            filament=[asdict(one) for one in done.filament],
            stopped=[
                # The version does not have it: it may be the name of the file of someone else, and
                # only how many there are is told.
                one if one in labels else f"unknown-{rank}"
                for rank, one in enumerate(stopped, 1)
            ],
        )
    )


def _labels(version: FileVersion | None) -> set[str]:
    """What a printer calls the objects of a version."""
    plates = ((version.details if version else None) or {}).get("plates", [])
    return {piece["label"] for plate in plates for piece in plate.get("pieces", [])}


def _result(done: Finished, stopped: list[str]) -> Result:
    if not done.worked:
        return Result.FAILED
    # The printer went to the end, without some of its objects.
    return Result.PARTIAL if stopped else Result.SUCCESS


def grams(done: Finished) -> float | None:
    """The filament of a job, all colours together."""
    return round(sum(one.grams for one in done.filament), 2) or None


# What people know better


def fits(db: Session, user: User, printer_id: uuid.UUID) -> list[recognition.Match]:
    """Where a job that nobody recognises may come from, in the projects of an account."""
    watched = _watched.get(_find(db, printer_id).id)
    if watched is None or watched.job is None or watched.live.match:
        return []
    found = recognition.closest(recognition.last_versions(db), watched.job)
    return [match for match in found if _editable(db, user, match.project_id)]


@dataclass(frozen=True)
class Claim:
    """The version that a job comes from, as someone says."""

    project_id: uuid.UUID
    file_id: uuid.UUID
    number: int
    plate: int | None


def claim(db: Session, user: User, printer_id: uuid.UUID, said: Claim) -> None:
    """Say where the job under way comes from. It is then followed, and proposed when it ends."""
    printer = _find(db, printer_id)
    row = db.execute(
        select(ProjectFile, FileVersion)
        .join(FileVersion, FileVersion.file_id == ProjectFile.id)
        .where(
            ProjectFile.project_id == said.project_id,
            ProjectFile.id == said.file_id,
            FileVersion.number == said.number,
        )
    ).one_or_none()
    if row is None or not _editable(db, user, said.project_id):
        raise AppError(ErrorCode.NOT_FOUND, "Unknown version", 404)
    file, version = row
    with _one_by_one:
        watched = _watched.get(printer.id)
        job = watched.job if watched else None
        # It may have ended a second ago: the next one would then get what was said of it.
        _try(db, printer)
        if watched is None or job is None or watched.job != job or watched.live.match:
            raise AppError(ErrorCode.JOB_GONE, "This job has ended, or is known by now", 409)
        printer.claimed = {"version_id": str(version.id), "plate": said.plate, **_mark(job)}
        db.commit()
        match = recognition.described(file, version, said.plate)
        watched.live = replace(watched.live, match=match)


@dataclass(frozen=True)
class Remembered:
    """A job that a printer remembers, and that nobody wrote down."""

    printer: str
    done: Finished
    ended_at: datetime
    # In the project where it would be written down.
    match: recognition.Match | None
    # What the printer already proposed of it.
    offer: Offer | None


def remembered(
    db: Session, user: User, project_id: uuid.UUID, *, alone: bool = False
) -> tuple[list[Remembered], list[str]]:
    """The last jobs of the printers, and the names of those that do not answer.

    Read from the printers for whoever asks, and not kept. ``alone``: only those of the project, for
    who may not learn anything of the rest.
    """
    found: list[tuple[str, Finished, datetime]] = []
    away = []
    for printer in linked(db):
        now = live(printer)
        try:
            if now and now.problem:
                raise IntegrationError(now.problem)
            # Without a date, nobody could tell it from one that was written down.
            found += [
                (printer.name, done, done.ended_at) for done in _finished(printer) if done.ended_at
            ]
        except IntegrationError:
            away.append(printer.name)
        except Exception as exc:
            # As in ``_try``: what one of them answers does not hide the jobs of the others.
            logger.error(
                "the jobs of a printer cannot be read",
                integration=printer.integration,
                error=type(exc).__name__,
                exc_info=exc,
            )
            away.append(printer.name)
    found.sort(key=lambda one: one[2], reverse=True)
    rows = recognition.last_versions(db, project_id)
    proposed = {
        (offer.printer, offer.printed_at): offer
        for offer, of in offers(db, user)
        if not alone or of.id == project_id
    }
    written = {
        (name, _minute(printed_at))
        for name, printed_at in db.execute(select(Print.printer, Print.printed_at))
    }
    jobs = [
        Remembered(
            name,
            done,
            ended_at,
            match=next(iter(recognition.closest(rows, done.job)), None),
            offer=proposed.get((name, ended_at)),
        )
        for name, done, ended_at in found
        if (name, _minute(ended_at)) not in written
    ]
    if alone:
        return [one for one in jobs if one.match or one.offer][:_REMEMBERED], []
    return jobs[:_REMEMBERED], away


def _finished(printer: Printer) -> list[Finished]:
    """What a printer remembers, or what was seen of it when it remembers little."""
    watched = _watched.get(printer.id)
    if watched and watched.settings == printer.settings:
        return watched.source.finished()
    source = integration_settings.start(printer.integration or "", printer.settings)
    try:
        return source.finished() if isinstance(source, PrinterSource) else []
    finally:
        source.close()


def _minute(moment: datetime) -> datetime:
    """The field of a date, in a browser, has no seconds."""
    return moment.replace(second=0, microsecond=0)


def _editable(db: Session, user: User, project_id: uuid.UUID) -> bool:
    project = db.get(Project, project_id)
    return project is not None and rights.can_edit(project, user)


# Offers


def offers(db: Session, user: User) -> list[tuple[Offer, Project]]:
    """The prints that an account may write down, the last ones first."""
    if not instance.read(db).print_journal:
        return []
    rows = db.execute(
        select(Offer, Project)
        .join(Project, Offer.project_id == Project.id)
        .where(Offer.printed_at > utc_now() - OFFERED)
        .order_by(Offer.printed_at.desc(), Offer.id.desc())
    )
    return [(offer, project) for offer, project in rows if rights.can_edit(project, user)]


def decline(db: Session, user: User, offer_id: uuid.UUID) -> None:
    """Forget an offer."""
    if not _forget(db, user, offer_id):
        raise AppError(ErrorCode.NOT_FOUND, "Unknown offer", 404)
    db.commit()


def accepted(
    db: Session, user: User, offer_id: uuid.UUID, *, only: uuid.UUID | None = None
) -> None:
    """The print is written down, maybe in another project: the offer goes with the same change.

    An offer of another project than ``only`` stays.
    """
    _forget(db, user, offer_id, only)


def _forget(db: Session, user: User, offer_id: uuid.UUID, only: uuid.UUID | None = None) -> bool:
    offer = db.get(Offer, offer_id)
    if offer is None or not _editable(db, user, offer.project_id):
        return False
    if only is not None and offer.project_id != only:
        return False
    db.delete(offer)
    return True


def purge(db: Session) -> None:
    """Forget the offers that nobody answered."""
    db.execute(delete(Offer).where(Offer.printed_at < utc_now() - OFFERED))


# The thread that looks

# One in the application. The tests start several.
_watchers: set[Watcher] = set()


def wake() -> None:
    """A printer was added or changed."""
    for watcher in list(_watchers):
        watcher.wake()


class Watcher:
    """Looks at every printer, one after the other. Sleeps when there is none."""

    def __init__(self) -> None:
        self._stopped = False
        self._something = Event()
        self._due: dict[uuid.UUID, datetime] = {}
        self._thread = Thread(target=self._run, name="printers", daemon=True)
        _watchers.add(self)
        self._thread.start()

    def wake(self) -> None:
        """Look for printers again."""
        self._something.set()

    def stop(self) -> None:
        """Finish the look under way, and no other."""
        self._stopped = True
        _watchers.discard(self)
        self.wake()
        self._thread.join()
        with _one_by_one:
            for watched in _watched.values():
                watched.source.close()

    def _run(self) -> None:
        pause: float | None = 0
        while not self._stopped:
            self._something.wait(pause)
            self._something.clear()
            if self._stopped:
                return
            try:
                pause = self._round()
            except Exception as exc:
                logger.error("looking at printers failed", error=type(exc).__name__, exc_info=exc)
                pause = _AWAY

    def _round(self) -> float | None:
        """Look at the printers whose turn has come. Returns how long to wait."""
        with open_database() as db:
            printers = linked(db)
            for printer in printers:
                if self._stopped or self._due.get(printer.id, utc_now()) > utc_now():
                    continue
                look(db, printer)
                self._due[printer.id] = utc_now() + timedelta(seconds=_pause(live(printer)))
            waiting = [self._due[one.id] for one in printers if one.id in self._due]
        self._due = {one.id: self._due[one.id] for one in printers if one.id in self._due}
        if not waiting:
            return None
        return max(0.1, (min(waiting) - utc_now()).total_seconds())


def _pause(now: Live | None) -> int:
    if now is None or now.state is None:
        return _AWAY
    return (
        _WAITING
        if now.state.activity in {PrinterActivity.IDLE, PrinterActivity.STOPPED}
        else _WORKING
    )
