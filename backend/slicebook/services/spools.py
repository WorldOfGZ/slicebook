"""The spools of prints, and what the integration that knows them is told.

A spool is only counted for a print that someone wrote down (docs/adr/0012). A print keeps the name
and the price of its spools: they may be gone from the other side one day.

For each spool of a print, ``grams`` is what was used and ``counted`` what the other side was told.
They differ while it could not be reached: it is told again later. Before each call, the new number
is saved as told, and doubtful. If the answer never comes, nobody knows whether it was counted: it
stays doubtful, is shown as such, and is never sent twice.

Each spool also keeps the integration that knows it, its ``source``: the same number is another
spool elsewhere. While another integration is switched on, it stays as it is.
"""

import uuid
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from threading import Lock
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.integrations import catalogue
from slicebook.integrations.contract import (
    Capability,
    CostProvider,
    FilamentSource,
    IntegrationError,
    Problem,
    Spool,
    Work,
)
from slicebook.integrations.contract import Used as Filament
from slicebook.models import FileVersion, Print
from slicebook.services import changes, integrations

type Used = dict[str, Any]
# The integration, and the number that it gives to the spool.
type _Key = tuple[str, str]

_one_by_one = Lock()


@dataclass(frozen=True)
class Chosen:
    """A spool, and what a print took from it."""

    id: str
    grams: float


@dataclass(frozen=True)
class AtHand:
    """What the integration that knows the spools says of them."""

    source: str
    # Empty when it does not answer.
    spools: dict[str, Spool]


def at_hand(db: Session) -> list[Spool]:
    """The spools that can be chosen."""
    source = integrations.switched_on(db, FilamentSource)
    if source is None:
        raise AppError(ErrorCode.INTEGRATION_FAILED, "No integration knows the spools", 503)
    try:
        return integrations.ask(source, lambda one: one.spools())
    except IntegrationError as exc:
        raise AppError(ErrorCode.INTEGRATION_FAILED, "The spools cannot be read", 503) from exc


def source(db: Session) -> str | None:
    """The integration that knows the spools, when one is switched on."""
    found = integrations.switched_on(db, FilamentSource)
    return found[0] if found else None


def source_name(source: str) -> str | None:
    """The name of the integration that knows a spool, for people. None after an import."""
    manifest = catalogue.manifests().get(source)
    return manifest.name if manifest else None


def known(db: Session, chosen: Sequence[Chosen]) -> AtHand | None:
    """What is known of the chosen spools. Writing a print down does not wait for an answer."""
    found = integrations.switched_on(db, FilamentSource)
    if found is None:
        return None
    try:
        answer = integrations.ask(found, lambda one: one.spools()) if chosen else []
    except IntegrationError:
        answer = []
    return AtHand(found[0], {spool.id: spool for spool in answer})


def merge(old: Sequence[Used], chosen: Sequence[Chosen], known: AtHand) -> list[Used]:
    """The spools of a print, once changed. What was told about the others has to be taken back."""
    # One that came with an import, or from another integration, is unknown to this one: it can
    # neither be chosen nor taken back.
    merged: list[Used] = [used for used in old if used["source"] != known.source]
    before = {used["id"]: used for used in old if used["source"] == known.source}
    grams: dict[str, float] = {}
    for one in chosen:
        grams[one.id] = round(grams.get(one.id, 0) + one.grams, 2)
    for spool_id, weight in grams.items():
        used = before.get(spool_id) or _describe(known.source, spool_id, known.spools.get(spool_id))
        merged.append({**used, "grams": weight})
    merged += [
        {**used, "grams": 0}
        for spool_id, used in before.items()
        if spool_id not in grams and (used["counted"] or used["unsure"])
    ]
    return merged


def _describe(source: str, spool_id: str, spool: Spool | None) -> Used:
    return {
        "source": source,
        "id": spool_id,
        "name": spool.name if spool else f"#{spool_id}",
        "material": spool.material if spool else None,
        "color": spool.color if spool else None,
        "price_per_kg": spool.price_per_kg if spool else None,
        "grams": 0,
        "counted": 0,
        "unsure": False,
    }


def imported(about: dict[str, Any]) -> Used:
    """A spool that an export describes. It was counted already, where it was written."""
    return {**_describe("", "", None), **about, "counted": about["grams"]}


def cost(db: Session, entry: Print) -> dict[str, Any] | None:
    """What a print costs with the prices of today, kept with it: prices change, not the past."""
    provider = integrations.switched_on(db, CostProvider)
    if provider is None:
        return entry.cost
    filament = [
        Filament(used["grams"], used["price_per_kg"]) for used in entry.spools if used["grams"]
    ]
    rest = (entry.grams or 0) - sum(one.grams for one in filament)
    if rest > 0:
        filament.append(Filament(rest))
    try:
        work = Work(entry.seconds, filament, printed=True)
        found = integrations.ask(provider, lambda one: one.cost(work))
    except IntegrationError:
        return entry.cost
    return asdict(found) if found else None


type Estimate = Callable[[FileVersion], dict[str, Any] | None]


def estimator(db: Session) -> Estimate:
    """What a sliced file would cost to print, all its plates together."""
    provider = integrations.switched_on(db, CostProvider)

    def estimate(version: FileVersion) -> dict[str, Any] | None:
        work = _work(version)
        if provider is None or work is None:
            return None
        try:
            found = integrations.ask(provider, lambda one: one.cost(work))
        except IntegrationError:
            return None
        return asdict(found) if found else None

    return estimate


def trial(db: Session, name: str, values: dict[str, Any]) -> Estimate:
    """The same, with settings that someone is typing."""
    provider = integrations.tried(db, name, CostProvider, values)

    def estimate(version: FileVersion) -> dict[str, Any] | None:
        work = _work(version)
        found = provider.cost(work) if work else None
        return asdict(found) if found else None

    return estimate


def _work(version: FileVersion) -> Work | None:
    """What a sliced file asks of the printer. None when it does not say it."""
    plates = [
        plate
        for plate in (version.details or {}).get("plates", [])
        if plate["seconds"] or plate["grams"]
    ]
    seconds = sum(plate["seconds"] or 0 for plate in plates)
    grams = sum(plate["grams"] or 0 for plate in plates)
    if not plates:
        return None
    return Work(seconds, [Filament(grams)] if grams else [], plates=len(plates))


def costs_shown(db: Session) -> bool:
    """Whether costs are shown. Those of prints are kept while the integration is off."""
    return Capability.COST_PROVIDER in integrations.features(db)


def _late(used: Used, source: str) -> bool:
    return used["source"] == source and used["grams"] != used["counted"] and not used["unsure"]


def settle(db: Session) -> None:
    """Tell what was not told yet, for every print. Never raises: it will be done another time."""
    source = integrations.switched_on(db, FilamentSource)
    if source is None:
        return
    with _one_by_one:
        waiting = [
            (entry.project_id, entry.id, used["id"])
            for entry in db.scalars(select(Print).order_by(Print.id))
            for used in entry.spools
            if _late(used, source[0])
        ]
        for project_id, print_id, spool_id in waiting:
            try:
                _tell(db, source, project_id, print_id, spool_id)
            except IntegrationError as exc:
                if exc.problem in {Problem.UNREACHABLE, Problem.REFUSED}:
                    # The others would wait for nothing.
                    return
            except AppError:
                # Deleted in the meantime.
                continue


def _tell(
    db: Session,
    source: tuple[str, FilamentSource],
    project_id: uuid.UUID,
    print_id: uuid.UUID,
    spool_id: str,
) -> None:
    with changes.alone(db, project_id) as project:
        entry = changes.child(project.prints, print_id)
        used = next(
            (one for one in entry.spools if one["id"] == spool_id and _late(one, source[0])), None
        )
        if used is None:
            return
        told, grams = used["counted"], used["grams"]
        _save(db, entry, (source[0], spool_id), counted=grams, unsure=True)
    try:
        integrations.ask(source, lambda one: one.use(spool_id, grams - told))
    except IntegrationError as exc:
        if exc.done is False:
            _finish(db, project_id, print_id, (source[0], spool_id), counted=told)
        raise
    _finish(db, project_id, print_id, (source[0], spool_id), counted=grams)


def _finish(
    db: Session, project_id: uuid.UUID, print_id: uuid.UUID, spool: _Key, counted: float
) -> None:
    with changes.alone(db, project_id) as project:
        entry = changes.child(project.prints, print_id)
        _save(db, entry, spool, counted=counted, unsure=False)


def _save(db: Session, entry: Print, spool: _Key, **changed: object) -> None:
    spools = [
        {**used, **changed} if (used["source"], used["id"]) == spool else used
        for used in entry.spools
    ]
    # One that was taken off the print is forgotten once the other side knows.
    entry.spools = [used for used in spools if used["grams"] or used["counted"] or used["unsure"]]
    db.commit()
