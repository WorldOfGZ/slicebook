"""Printers: what they are doing, and what they propose to write down (docs/adr/0021).

What a printer is doing stays in memory, for the time it is shown. A job that comes from a project
becomes an offer when it ends. Of any other job, nothing is kept: neither its name nor its date.
"""

import uuid
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from threading import Event, Lock, Thread

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from slicebook.core.database import open_database
from slicebook.core.errors import AppError, ErrorCode
from slicebook.core.logging import get_logger
from slicebook.integrations import catalogue
from slicebook.integrations.contract import (
    Capability,
    Finished,
    IntegrationError,
    Job,
    Manifest,
    PrinterActivity,
    PrinterSource,
    PrinterState,
    Problem,
)
from slicebook.models import AuditAction, Offer, Printer, Project, Result, User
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
        printer.settings = integration_settings.validated(kind, old, described.settings)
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
    _watched.pop(printer_id, None)


def _find(db: Session, printer_id: uuid.UUID) -> Printer:
    printer = db.get(Printer, printer_id)
    if printer is None:
        raise AppError(ErrorCode.NOT_FOUND, "Unknown printer", 404)
    return printer


def _saved(db: Session, actor: User, printer: Printer) -> Printer:
    audit.record(db, AuditAction.INTEGRATION_CHANGED, actor, detail="printer: on")
    db.commit()
    _watched.pop(printer.id, None)
    if printer.integration:
        # At once, so that the form says whether it works.
        look(db, printer)
        wake()
    return printer


# Looking


def live(printer: Printer) -> Live | None:
    """What a printer was doing a moment ago. Nothing before the first look."""
    watched = _watched.get(printer.id)
    return watched.live if watched else None


def look(db: Session, printer: Printer) -> None:
    """See what a printer is doing, and whether something ended. Never raises."""
    with _one_by_one:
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
        watched = _watched[printer.id] = _Watched(dict(printer.settings), source)
    state = watched.source.state()
    before = watched.live
    if before.problem:
        logger.info("a printer answers again", integration=printer.integration)
    match = before.match
    if state.job != watched.job or before.state is None:
        job = state.job
        match = None
        if job is not None:
            match = recognition.recognise(db, job, lambda: watched.source.digest(job))
        watched.job = job
        watched.look_back = _LOOKS_BACK
    watched.live = Live(state=state, match=match)
    if before.state is None or before.state.activity != state.activity:
        watched.look_back = _LOOKS_BACK
    if watched.look_back:
        watched.look_back -= 1
        _collect(db, printer, watched.source)


def _collect(db: Session, printer: Printer, source: PrinterSource) -> None:
    """Propose to write down what ended since the last time."""
    if printer.last_job is None:
        printer.last_job = source.last_job()
        db.commit()
        return
    for done in source.finished(printer.last_job):
        if instance.read(db).print_journal and done.ended_at > utc_now() - OFFERED:
            _propose(db, printer, source, done)
        # With the offer, in one step: it is never made twice.
        printer.last_job = done.id
        db.commit()


def _propose(db: Session, printer: Printer, source: PrinterSource, done: Finished) -> None:
    match = recognition.recognise(db, done.job, lambda: source.digest(done.job))
    if match is None:
        return
    known = asdict(match)
    del known["file_id"]
    db.add(
        Offer(
            **known,
            printer=printer.name,
            printed_at=done.ended_at,
            result=Result.SUCCESS if done.worked else Result.FAILED,
            seconds=done.seconds,
            grams=round(sum(one.grams for one in done.filament), 2) or None,
            filament=[asdict(one) for one in done.filament],
        )
    )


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
    offer = db.get(Offer, offer_id)
    project = db.get(Project, offer.project_id) if offer else None
    if project is None or not rights.can_edit(project, user):
        raise AppError(ErrorCode.NOT_FOUND, "Unknown offer", 404)
    db.delete(offer)
    db.commit()


def accepted(db: Session, project_id: uuid.UUID, offer_id: uuid.UUID) -> None:
    """The print is written down: the offer goes with the same change."""
    db.execute(delete(Offer).where(Offer.id == offer_id, Offer.project_id == project_id))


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
