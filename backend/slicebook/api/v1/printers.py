"""Printers, which are only ever read, and the prints that they propose (docs/adr/0021)."""

import uuid

from fastapi import APIRouter, status

from slicebook.api.access import AdminDep, CallerDep, Db
from slicebook.api.v1.files import describe_picture, picture_of
from slicebook.core.errors import AppError, ErrorCode
from slicebook.integrations import catalogue
from slicebook.models import FileVersion, Printer, Project, Role, User
from slicebook.schemas.integrations import SettingField
from slicebook.schemas.printers import (
    NamedPrinter,
    OfferedFilament,
    OfferView,
    PrinterCosts,
    PrinterJob,
    PrinterKind,
    PrinterSettings,
    PrinterSetup,
    PrinterUpdate,
    PrinterView,
    TriedPrices,
)
from slicebook.schemas.projects import Cost, ObjectPicture, Source
from slicebook.services import costs, integration_settings, printers, rights
from slicebook.services.integration_settings import Values
from slicebook.services.recognition import Match

router = APIRouter(tags=["printers"])
_DONE = status.HTTP_204_NO_CONTENT


def _drawn(version: FileVersion | None, plate: int | None) -> ObjectPicture | None:
    """The picture of the plate, or else of the object."""
    if version is None:
        return None
    for one in (version.details or {}).get("plates", []):
        if one["number"] == plate and one["picture"]:
            return describe_picture(version, plate)
    return picture_of(version)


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
        sure=match.sure,
        object=_drawn(db.get(FileVersion, match.version_id), match.plate),
    )


@router.get("/printers", operation_id="listPrinters")
def list_printers(db: Db, caller: CallerDep) -> list[PrinterView]:
    """What the printers are doing, as they said it a moment ago.

    A job that comes from no project of the caller is not named. Accounts that only view see no
    printer.
    """
    if caller.user.role == Role.VIEWER:
        return []
    found = []
    for printer in printers.linked(db):
        live = printers.live(printer)
        state = live.state if live else None
        found.append(
            PrinterView(
                id=printer.id,
                name=printer.name,
                activity=state.activity if state else "away",
                progress=state.progress if state else None,
                left=state.left if state else None,
                job=_job(db, caller.user, live.match if live else None),
            )
        )
    return found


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
                sure=offer.sure,
                printer=offer.printer,
                printed_at=offer.printed_at,
                result=offer.result,
                seconds=offer.seconds,
                grams=offer.grams,
                filament=[OfferedFilament.model_validate(one) for one in offer.filament],
                object=_drawn(version, offer.plate),
            )
        )
    return found


@router.delete("/offers/{offer_id}", operation_id="declineOffer", status_code=_DONE)
def decline_offer(db: Db, caller: CallerDep, offer_id: uuid.UUID) -> None:
    """Forget an offer. To accept it, write the print down with its identifier."""
    printers.decline(db, caller.user, offer_id)
