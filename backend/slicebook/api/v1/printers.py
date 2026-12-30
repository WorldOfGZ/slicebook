"""Printers, which are only ever read, and the prints that they propose (docs/adr/0021, 0029)."""

import uuid
from typing import Any

from fastapi import APIRouter, status

from slicebook.api.access import AdminDep, CallerDep, Db, EditorDep, runs_instance
from slicebook.api.v1.files import picture_of_plate
from slicebook.core.errors import AppError, ErrorCode
from slicebook.integrations import catalogue
from slicebook.models import FileVersion, Printer, Project, Result, Role, User
from slicebook.schemas.integrations import SettingField
from slicebook.schemas.printers import (
    FittingFile,
    JobClaim,
    NamedPrinter,
    OfferedFilament,
    OfferView,
    PrinterCosts,
    PrinterJob,
    PrinterKind,
    PrinterMemory,
    PrinterSettings,
    PrinterSetup,
    PrinterUpdate,
    PrinterView,
    RememberedJob,
    TriedPrices,
)
from slicebook.schemas.projects import Cost, ObjectPicture, Source
from slicebook.services import costs, instance, integration_settings, printers, rights
from slicebook.services.integration_settings import Values
from slicebook.services.recognition import Match

router = APIRouter(tags=["printers"])
_DONE = status.HTTP_204_NO_CONTENT


def _drawn(version: FileVersion | None, plate: int | None) -> ObjectPicture | None:
    return picture_of_plate(version, plate) if version else None


def _job(db: Db, user: User, match: Match | None) -> PrinterJob | None:
    project = db.get(Project, match.project_id) if match else None
    if match is None or project is None or rights.role_in(project, user) is None:
        return None
    return PrinterJob(
        project_id=project.id,
        project=project.title,
        version=Source(file_id=match.file_id, number=match.number),
        file_name=match.file_name,
        plate=match.plate,
        sure=match.clue is None,
        clue=match.clue,
        object=_drawn(db.get(FileVersion, match.version_id), match.plate),
    )


@router.get("/printers", operation_id="listPrinters")
def list_printers(db: Db, caller: CallerDep) -> list[PrinterView]:
    """What the printers are doing, as they said it a moment ago.

    A job that comes from no project of the caller is not named, except to administrators when
    nobody knows it. Accounts that only view see no printer.
    """
    if caller.user.role == Role.VIEWER:
        return []
    names = runs_instance(caller)
    found = []
    for printer in printers.linked(db):
        live = printers.live(printer)
        state = live.state if live else None
        unknown = state.job if live and state and not live.match else None
        found.append(
            PrinterView(
                id=printer.id,
                name=printer.name,
                activity=state.activity if state else "away",
                progress=state.progress if state else None,
                left=state.left if state else None,
                job=_job(db, caller.user, live.match if live else None),
                unknown=unknown is not None,
                file=_name(unknown.file) if unknown and names else None,
            )
        )
    return found


def _name(path: str) -> str:
    """Without the folders of the printer."""
    return path.rpartition("/")[2]


@router.get("/printers/{printer_id}/fits", operation_id="listFittingFiles")
def list_fitting_files(db: Db, caller: CallerDep, printer_id: uuid.UUID) -> list[FittingFile]:
    """What a job that nobody recognises may come from, in the projects of the caller."""
    return [
        FittingFile(
            project_id=match.project_id,
            version=Source(file_id=match.file_id, number=match.number),
            plate=match.plate,
        )
        for match in printers.fits(db, caller.user, printer_id)
    ]


@router.put("/printers/{printer_id}/job", operation_id="claimPrinterJob", status_code=_DONE)
def claim_printer_job(db: Db, caller: CallerDep, printer_id: uuid.UUID, body: JobClaim) -> None:
    """Say where the job under way comes from. Nothing changes for the printer."""
    said = printers.Claim(body.project_id, body.version.file_id, body.version.number, body.plate)
    printers.claim(db, caller.user, printer_id, said)


@router.get("/projects/{project_id}/printer-jobs", operation_id="listPrinterJobs")
def list_printer_jobs(db: Db, access: EditorDep, caller: CallerDep) -> PrinterMemory:
    """The last jobs of the printers that nobody wrote down, to fill in a print of a project."""
    instance.check_journal(db)
    names = runs_instance(caller)
    found, away = printers.remembered(db, access.user, access.project.id, alone=access.alone)
    return PrinterMemory(
        jobs=[
            RememberedJob(
                printer=one.printer,
                printed_at=one.ended_at,
                result=Result.SUCCESS if one.done.worked else Result.FAILED,
                seconds=one.done.seconds,
                grams=printers.grams(one.done),
                # The offer knows what was in the printer. The printer itself forgot it.
                filament=[
                    OfferedFilament.model_validate(used)
                    for used in (one.offer.filament if one.offer else one.done.filament)
                ],
                file=_name(one.done.job.file) if names else None,
                version=Source(file_id=one.match.file_id, number=one.match.number)
                if one.match
                else None,
                plate=one.match.plate if one.match else None,
                offer=one.offer.id if one.offer else None,
            )
            for one in found
        ],
        away=away,
    )


def _prices(asked: costs.Asked | None, values: Values) -> PrinterCosts | None:
    if asked is None:
        return None
    known = asked.prices(values)
    return PrinterCosts(
        fields=[SettingField.model_validate(field) for field in known.fields],
        hour=Cost.model_validate(known.hour) if known.hour else None,
        own=known.own,
    )


def _settings(printer: Printer, asked: costs.Asked | None, files: int) -> PrinterSettings:
    live = printers.live(printer)
    return PrinterSettings(
        id=printer.id,
        name=printer.name,
        slicer_name=printer.slicer_name,
        files=files,
        costs=_prices(asked, printer.costs),
        kind=printer.integration,
        fields=[SettingField.model_validate(field) for field in printers.form(printer)],
        looked=live is not None,
        problem=live.problem if live else None,
    )


@router.get("/printers/setup", operation_id="getPrinterSetup")
def get_printer_setup(db: Db, _caller: AdminDep) -> PrinterSetup:
    """The printers with their settings, and the kinds that can be added."""
    asked = costs.asked(db)
    named = costs.named(db)
    return PrinterSetup(
        kinds=[
            PrinterKind(
                id=kind.id,
                fields=[
                    SettingField.model_validate(field)
                    for field in integration_settings.form(kind.id, {})
                ],
                texts=catalogue.texts(kind.id),
            )
            for kind in printers.kinds()
        ],
        printers=[
            _settings(printer, asked, _files(named, printer)) for printer in printers.configured(db)
        ],
        named=[NamedPrinter(name=name, files=files) for name, ours, files in named if ours is None]
        if asked
        else [],
        costs=_prices(asked, {}),
        cost_texts=asked.texts() if asked else {},
    )


def _files(named: list[tuple[str, Printer | None, int]], printer: Printer) -> int:
    return sum(files for _name, ours, files in named if ours and ours.id == printer.id)


def _saved(db: Db, printer: Printer) -> PrinterSettings:
    return _settings(printer, costs.asked(db), _files(costs.named(db), printer))


def _described(body: PrinterUpdate) -> printers.Described:
    return printers.Described(
        name=body.name,
        kind=body.kind,
        settings=body.settings,
        slicer_name=body.slicer_name,
        costs=dict(body.costs),
    )


@router.post("/printers", operation_id="addPrinter", status_code=status.HTTP_201_CREATED)
def add_printer(db: Db, caller: AdminDep, body: PrinterUpdate) -> PrinterSettings:
    """Add a printer. One that does not answer is added all the same, with the reason.

    Without a kind, nothing reads it: it is only there for its prices.
    """
    return _saved(db, printers.add(db, caller.user, _described(body)))


@router.post("/printers/hour", operation_id="tryPrinterCosts")
def try_printer_costs(db: Db, _caller: AdminDep, body: TriedPrices) -> Cost | None:
    """What an hour of a printer would cost with these prices. Nothing is saved."""
    asked = costs.asked(db)
    if asked is None:
        raise AppError(ErrorCode.NOT_FOUND, "No integration knows what printers cost", 404)
    hour = asked.prices(costs.checked(db, {}, dict(body.costs))).hour
    return Cost.model_validate(hour) if hour else None


@router.put("/printers/{printer_id}", operation_id="updatePrinter")
def update_printer(
    db: Db, caller: AdminDep, printer_id: uuid.UUID, body: PrinterUpdate
) -> PrinterSettings:
    """Change a printer."""
    return _saved(db, printers.change(db, caller.user, printer_id, _described(body)))


@router.delete("/printers/{printer_id}", operation_id="deletePrinter", status_code=_DONE)
def delete_printer(db: Db, caller: AdminDep, printer_id: uuid.UUID) -> None:
    """Forget a printer. Nothing changes for the printer, nor for the prints written down."""
    printers.remove(db, caller.user, printer_id)


@router.get("/offers", operation_id="listOffers")
def list_offers(db: Db, caller: CallerDep) -> list[OfferView]:
    """The prints of projects that ended lately, and that nobody wrote down yet."""
    found = []
    for offer, project in printers.offers(db, caller.user):
        version = db.get(FileVersion, offer.version_id)
        found.append(
            OfferView(
                id=offer.id,
                project_id=project.id,
                project=project.title,
                version=Source(file_id=version.file_id, number=version.number) if version else None,
                file_name=offer.file_name,
                number=offer.number,
                plate=offer.plate,
                sure=offer.clue is None,
                clue=offer.clue,
                printer=offer.printer,
                printed_at=offer.printed_at,
                dated=offer.dated,
                result=offer.result,
                seconds=offer.seconds,
                grams=offer.grams,
                filament=[OfferedFilament.model_validate(one) for one in offer.filament],
                stopped=offer.stopped,
                plates=len(_plates(version)),
                pieces=_pieces(version, offer.plate),
                object=_drawn(version, offer.plate),
            )
        )
    return found


def _plates(version: FileVersion | None) -> list[dict[str, Any]]:
    return ((version.details if version else None) or {}).get("plates", [])


def _pieces(version: FileVersion | None, number: int | None) -> int | None:
    plates = _plates(version)
    if number is None and len(plates) > 1:
        return None
    found = [plate for plate in plates if number in {None, plate["number"]}]
    return sum(len(plate.get("pieces", [])) for plate in found) or None


@router.delete("/offers/{offer_id}", operation_id="declineOffer", status_code=_DONE)
def decline_offer(db: Db, caller: CallerDep, offer_id: uuid.UUID) -> None:
    """Forget an offer. To accept it, write the print down with its identifier."""
    printers.decline(db, caller.user, offer_id)
