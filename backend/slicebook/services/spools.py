"""The spools of prints, as the integration that knows them describes them.

Nothing is ever written there (docs/adr/0028). A print keeps the name and the price of its spools:
they may be gone from the other side one day.

Each spool also keeps the integration that knows it, its ``source``: the same number is another
spool elsewhere. While another integration is switched on, it stays as it is.
"""

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.integrations import catalogue
from slicebook.integrations.contract import FilamentSource, IntegrationError, Spool, number_of
from slicebook.models import Print
from slicebook.services import integrations

type Used = dict[str, Any]


@dataclass(frozen=True)
class Chosen:
    """A spool, and what a print took from it."""

    id: str
    grams: float


@dataclass(frozen=True)
class AtHand:
    """What the integration that knows the spools says of them."""

    source: str
    # By identifier, and by number for programs that only know this one. Empty without an answer.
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
    numbers = {number_of(spool.id): spool for spool in answer}
    return AtHand(found[0], numbers | {spool.id: spool for spool in answer})


def merge(old: Sequence[Used], chosen: Sequence[Chosen], known: AtHand) -> list[Used]:
    """The spools of a print, once changed."""
    # One that came with an import, or from another integration, is unknown to this one: it can
    # neither be chosen nor taken off.
    merged: list[Used] = [used for used in old if used["source"] != known.source]
    before = {used["id"]: used for used in old if used["source"] == known.source}
    grams: dict[str, float] = {}
    for one in chosen:
        grams[one.id] = round(grams.get(one.id, 0) + one.grams, 2)
    for spool_id, weight in grams.items():
        # One that is there already keeps its name and its price of that day.
        used = before.get(spool_id) or _describe(known.source, spool_id, known.spools.get(spool_id))
        merged.append({**used, "grams": weight})
    return merged


def _describe(source: str, spool_id: str, spool: Spool | None) -> Used:
    return {
        "source": source,
        "id": spool.id if spool else spool_id,
        "name": spool.name if spool else f"#{number_of(spool_id)}",
        "material": spool.material if spool else None,
        "color": spool.color if spool else None,
        "look": _look(spool) if spool else None,
        "price_per_kg": spool.price_per_kg if spool else None,
        "grams": 0,
    }


def _look(spool: Spool) -> dict[str, Any] | None:
    return asdict(spool.look) if spool.look else None


def settle(db: Session) -> bool:
    """Complete the spools of older prints, with what is known of them now.

    Prints only had the number of a spool before 0.3. A spool that was added after someone last
    touched the print is another one. Before 0.4, they only had one colour of it. One that is not
    there, or not any more, stays as it is. False while nothing that knows the spools answers.
    """
    source = integrations.switched_on(db, FilamentSource)
    if source is None:
        return False

    def alone(used: Used) -> bool:
        return used["source"] == source[0] and number_of(used["id"]) == used["id"]

    def plain(used: Used) -> bool:
        return used["source"] == source[0] and "look" not in used

    older = [
        entry
        for entry in db.scalars(select(Print))
        if any(alone(used) or plain(used) for used in entry.spools)
    ]
    if not older:
        return True
    try:
        answer = integrations.ask(source, lambda one: one.spools())
    except IntegrationError:
        return False
    there = {number_of(spool.id): spool for spool in answer}
    looks = {spool.id: _look(spool) for spool in answer}
    for entry in older:
        ids = {
            number: spool.id
            for number, spool in there.items()
            if spool.added_at is None or spool.added_at <= entry.updated_at
        }
        found = [
            {**used, "id": ids.get(used["id"], used["id"])} if alone(used) else used
            for used in entry.spools
        ]
        found = [
            {**used, "look": looks[used["id"]]} if plain(used) and used["id"] in looks else used
            for used in found
        ]
        # Nobody touched it: its date stays, for the spools that are still to be told apart. What
        # someone wrote while the answer was on its way stays too.
        db.execute(
            update(Print)
            .where(Print.id == entry.id, Print.updated_at == entry.updated_at)
            .values(spools=found, updated_at=entry.updated_at)
            .execution_options(synchronize_session=False)
        )
    db.commit()
    return True


def imported(about: dict[str, Any]) -> Used:
    """A spool that an export describes."""
    return {**_describe("", "", None), **about}
