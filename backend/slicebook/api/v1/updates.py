"""What changed in Slicebook, and new versions, for administrators (docs/adr/0023)."""

from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, status
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from slicebook import __version__
from slicebook.api.access import AdminBrowserDep, AdminDep, Db
from slicebook.integrations.contract import Problem
from slicebook.services import instance, updates

router = APIRouter(prefix="/updates", tags=["instance"])


class ReleaseView(BaseModel):
    """What a version changed. Each entry is a line of Markdown, in English."""

    model_config = ConfigDict(from_attributes=True)

    version: str
    date: date | None
    features: list[str]
    fixes: list[str]
    breaking: list[str] = Field(description="What has to be done before updating")


class UpdatesView(BaseModel):
    """The version in use, and those that follow it."""

    enabled: bool | None = Field(description="Whether GitHub is asked. Null until someone says")
    checked_at: datetime | None
    problem: Problem | None = Field(description="Why the last question had no answer")
    installed: str
    available: str | None = Field(description="The last version, when it is newer")
    page: str | None = Field(description="Where people read about it")
    releases: list[ReleaseView] = Field(description="Since the version in use, the last one first")
    notes: list[ReleaseView] = Field(description="The version in use, and those before it")


class UpdatesChoice(BaseModel):
    """Whether to ask GitHub once a day."""

    enabled: bool


class VersionRead(BaseModel):
    """A version whose changes were shown."""

    version: Annotated[str, StringConstraints(pattern=r"^\d+\.\d+\.\d+", max_length=40)]


@router.get("", operation_id="getUpdates")
def get_updates(db: Db, _caller: AdminDep) -> UpdatesView:
    """What is known. Asks nothing to anyone."""
    state, found = updates.state(), updates.available()
    return UpdatesView(
        enabled=instance.read(db).check_updates,
        checked_at=state.at,
        problem=state.problem,
        installed=__version__,
        available=found.version if found else None,
        page=found.page if found else None,
        releases=[ReleaseView.model_validate(one) for one in found.releases] if found else [],
        notes=[ReleaseView.model_validate(one) for one in updates.notes()],
    )


@router.put("", operation_id="chooseUpdates")
def choose_updates(db: Db, caller: AdminDep, body: UpdatesChoice) -> UpdatesView:
    """Ask GitHub now and then once a day, or never."""
    updates.choose(db, caller.user, enabled=body.enabled)
    return get_updates(db, caller)


@router.post("/read", operation_id="markUpdatesRead", status_code=status.HTTP_204_NO_CONTENT)
def mark_updates_read(db: Db, caller: AdminBrowserDep, body: VersionRead) -> None:
    """Say that the caller read what this version changed, whichever device they use next."""
    updates.mark_read(db, caller.user, body.version)
