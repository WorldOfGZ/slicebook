"""The copies of the database, and what became of the files, for administrators."""

import uuid
from datetime import datetime

from fastapi import APIRouter, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from slicebook.api.access import AdminConfirmedDep, AdminDep, Db
from slicebook.core.errors import ErrorCode
from slicebook.metadata.said import Lost
from slicebook.services import backups, checkup, instance, losses
from slicebook.services.checkup import Trouble

router = APIRouter(tags=["instance"])


class BackupCopy(BaseModel):
    """A copy of the database and of its key."""

    model_config = ConfigDict(from_attributes=True)

    name: str
    made_at: datetime
    size: int


class Backups(BaseModel):
    """The copies that are on the server."""

    daily: bool = Field(description="Whether one is made every day (`daily_copy` in the settings)")
    copies: list[BackupCopy] = Field(
        description="The last one first. 7 are kept, for 30 days once `daily` is off"
    )
    problem: ErrorCode | None = Field(description="Why the last one could not be made")


class CheckProgress(BaseModel):
    """How far a check is."""

    model_config = ConfigDict(from_attributes=True)

    started_at: datetime
    files: int
    total_files: int
    size: int = Field(description="Bytes that were read")
    total_size: int


class DamagedFile(BaseModel):
    """A file of the library that is not as it was."""

    trouble: Trouble
    project_id: uuid.UUID
    project: str
    path: str = Field(description="In the folder of the library")
    file_id: uuid.UUID | None = Field(description="Nothing for a photo")
    number: int | None


class CheckResult(BaseModel):
    """The last check that went to its end."""

    ended_at: datetime
    files: int
    damaged: list[DamagedFile] = Field(description="Without what was deleted since")


class LibraryCheck(BaseModel):
    """The check of the library."""

    running: CheckProgress | None
    last: CheckResult | None
    problem: ErrorCode | None = Field(description="What stopped one before its end")


class Loss(BaseModel):
    """Something that a file said, and does not say any more."""

    model_config = ConfigDict(from_attributes=True)

    what: Lost = Field(
        description="`reading` when nothing was read this time: what it said before is still shown"
    )
    plate: int | None = Field(description="Nothing when it is about the whole file")


class PoorerFile(BaseModel):
    """A version that says less since it was read again. The file itself did not change."""

    model_config = ConfigDict(from_attributes=True)

    project_id: uuid.UUID
    project: str
    file_id: uuid.UUID
    file: str
    number: int
    lost: list[Loss]


class Losses(BaseModel):
    """What became of the files that an update had read again."""

    model_config = ConfigDict(from_attributes=True)

    pending: int = Field(description="How many versions are still to be read")
    files: list[PoorerFile] = Field(description="100 at most")
    more: int = Field(description="How many are left out of the list")


def _describe_backups(db: Db) -> Backups:
    return Backups(
        daily=instance.read(db).daily_copy,
        copies=[BackupCopy.model_validate(copy) for copy in backups.known()],
        problem=backups.problem(),
    )


def _describe_check(db: Db) -> LibraryCheck:
    running, last = checkup.current(), checkup.last(db)
    return LibraryCheck(
        running=CheckProgress.model_validate(running) if running else None,
        last=CheckResult(
            ended_at=last.ended_at,
            files=last.files,
            damaged=[
                DamagedFile(
                    trouble=one.trouble,
                    project_id=one.place.project_id,
                    project=one.place.project,
                    path="/".join(one.place.parts),
                    file_id=one.place.file_id,
                    number=one.place.number,
                )
                for one in checkup.damages(db, last.findings)
            ],
        )
        if last
        else None,
        problem=checkup.error(),
    )


@router.get("/backups", operation_id="listBackups")
def list_backups(db: Db, _caller: AdminDep) -> Backups:
    """The copies of the database that Slicebook makes. They do not hold the files."""
    return _describe_backups(db)


@router.post("/backups", operation_id="makeBackup", status_code=status.HTTP_201_CREATED)
def make_backup(db: Db, _caller: AdminDep) -> Backups:
    """Copy the database and its key now, in `data/backups/daily`."""
    backups.make()
    return _describe_backups(db)


@router.post("/backups/{name}/download", operation_id="downloadBackup", response_class=FileResponse)
def download_backup(db: Db, caller: AdminConfirmedDep, name: str) -> FileResponse:
    """One of these copies, with the key that reads it. The activity log says who took it.

    Not with a token: a script on the server reads the folder.
    """
    # Not a GET: another site could make the browser of an administrator ask for it.
    path = backups.hand_over(db, name, caller.user)
    return FileResponse(path, media_type="application/gzip", filename=path.name)


@router.get("/library/check", operation_id="getLibraryCheck")
def get_library_check(db: Db, _caller: AdminDep) -> LibraryCheck:
    """How far the check of the library is, and what the last one found."""
    return _describe_check(db)


@router.post("/library/check", operation_id="checkLibrary", status_code=status.HTTP_202_ACCEPTED)
def check_library(db: Db, _caller: AdminDep) -> LibraryCheck:
    """Read every file again and compare it with what was sent. It goes on in the background."""
    checkup.start()
    return _describe_check(db)


@router.delete("/library/check", operation_id="stopLibraryCheck")
def stop_library_check(db: Db, _caller: AdminDep) -> LibraryCheck:
    """Give up a check. The result of the one before stays."""
    checkup.stop()
    return _describe_check(db)


@router.get("/library/losses", operation_id="getLosses")
def get_losses(db: Db, _caller: AdminDep) -> Losses:
    """The files that say less than they did before an update had them read again."""
    return Losses.model_validate(losses.found(db))


@router.post("/library/losses", operation_id="readAgain", status_code=status.HTTP_202_ACCEPTED)
def read_again(db: Db, _caller: AdminDep) -> Losses:
    """Read these files once more. It goes on in the background."""
    losses.read_again(db)
    return Losses.model_validate(losses.found(db))


@router.delete("/library/losses", operation_id="forgetLosses")
def forget_losses(db: Db, _caller: AdminDep) -> Losses:
    """Empty the list. What the files say now is what the next reading is compared with."""
    losses.forget(db)
    return Losses.model_validate(losses.found(db))
