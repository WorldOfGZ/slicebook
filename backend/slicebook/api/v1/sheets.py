"""The sheet of a project: what is left to print and to buy, with boxes to tick."""

import uuid

from fastapi import APIRouter, status

from slicebook.api.access import Db, EditorDep, ViewerDep
from slicebook.models import ArticleShape
from slicebook.schemas.sheets import (
    Sheet,
    SheetArticle,
    SheetFilament,
    SheetHave,
    SheetPrint,
    SheetTick,
    SheetUpdate,
)
from slicebook.services import sheets

router = APIRouter(prefix="/projects/{project_id}/sheet", tags=["projects"])


@router.get("", operation_id="getSheet")
def get_sheet(db: Db, access: ViewerDep) -> Sheet:
    """What it takes to make so many objects, and what is there already."""
    found = sheets.of(db, access.project)
    return Sheet(
        objects=found.objects,
        prints=[
            SheetPrint(
                file_id=one.file.id,
                number=one.version.number,
                plate=one.plate,
                needed=one.needed,
                ticked=one.ticked,
                noted=one.noted,
            )
            for one in found.parts
        ],
        articles=[
            SheetArticle(
                hardware_id=one.line.id,
                shape=category.shape
                if (category := one.line.article.category)
                else ArticleShape.BOX,
                needed=one.needed,
                have=one.have,
            )
            for one in found.articles
        ],
        filaments=[
            SheetFilament(filament=name, grams=grams) for name, grams in found.filaments.items()
        ],
    )


@router.put("", operation_id="updateSheet")
def update_sheet(db: Db, access: EditorDep, body: SheetUpdate) -> Sheet:
    """Say how many objects it is for. What is printed and what one has stays."""
    sheets.count(db, access.project.id, body.objects)
    return get_sheet(db, access)


@router.put("/prints", operation_id="tickPrint")
def tick_print(db: Db, access: EditorDep, body: SheetTick) -> Sheet:
    """Tick the box of a print, or untick it.

    A print that is ticked and then written down in the journal counts once.
    """
    sheets.tick(db, access.project.id, body.file_id, body.plate, body.box, body.ticked)
    return get_sheet(db, access)


@router.put("/articles/{hardware_id}", operation_id="haveArticle")
def have_article(db: Db, access: EditorDep, hardware_id: uuid.UUID, body: SheetHave) -> Sheet:
    """Say how many of an article one has. There is no stock: this is for this project only."""
    sheets.have(db, access.project.id, hardware_id, body.have)
    return get_sheet(db, access)


@router.put("/filaments", operation_id="haveFilament")
def have_filament(db: Db, access: EditorDep, body: SheetFilament) -> Sheet:
    """Say how much one has of a filament that the spools lack."""
    sheets.have_filament(db, access.project.id, body.filament, body.grams)
    return get_sheet(db, access)


@router.delete("/ticks", operation_id="clearSheet", status_code=status.HTTP_204_NO_CONTENT)
def clear_sheet(db: Db, access: EditorDep) -> None:
    """Untick everything, to make other objects. The journal stays."""
    sheets.clear(db, access.project.id)
