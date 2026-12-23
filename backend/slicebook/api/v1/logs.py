"""The logs of the application (docs/adr/0024). The activity of people is in activity.py."""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query, status
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from slicebook.api.access import AdminDep, BrowserDep, Db
from slicebook.core.logging import Level
from slicebook.services import logs

router = APIRouter(prefix="/logs", tags=["instance"])

AtLeast = Annotated[Level, Query(description="Leave out the lines that are less serious")]


class LogEntry(BaseModel):
    """A line. In English, like the logs of the container: it is made to be shown to others."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    at: datetime
    level: Level
    source: str = Field(description="The part of the application that wrote it")
    event: str
    details: dict[str, str]
    trace: str | None = Field(description="Where an error went through the program")


class BrowserProblem(BaseModel):
    """What went wrong in the interface. What a message quotes is not kept, nor any address."""

    level: Literal["error", "warning"] = "error"
    name: Annotated[str, StringConstraints(pattern=r"^\w{1,60}$")] = Field(
        description="The kind of error, for example TypeError"
    )
    reason: str = Field(default="", max_length=2000)
    stack: str = Field(default="", max_length=20_000)
    page: Annotated[str, StringConstraints(pattern=r"^[\w/:.()*-]{0,100}$")] = Field(
        default="", description="The kind of page, for example /projects/:id"
    )


@router.get("", operation_id="listLogs")
def list_logs(
    _caller: AdminDep,
    level: AtLeast = Level.DEBUG,
    before: Annotated[
        str | None, Query(pattern=r"^\d{1,20}$", description="Last line already read")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
) -> list[LogEntry]:
    """The lines, most recent first. They are kept for 14 days at most."""
    return [LogEntry.model_validate(entry) for entry in logs.page(level, before, limit)]


@router.get("/report", operation_id="reportLogs", response_class=PlainTextResponse)
def report_logs(db: Db, _caller: AdminDep, level: AtLeast = Level.DEBUG) -> str:
    """The versions in use, then the last lines, as a text to give to someone who helps."""
    return logs.report(db, level)


@router.post("", operation_id="reportProblem", status_code=status.HTTP_204_NO_CONTENT)
def report_problem(caller: BrowserDep, body: BrowserProblem) -> None:
    """Write a problem of the interface in the logs. The interface does it by itself."""
    logs.told_by_a_browser(
        caller.user,
        level=body.level,
        name=body.name,
        reason=body.reason,
        stack=body.stack,
        page_of=body.page,
    )


@router.delete("", operation_id="clearLogs", status_code=status.HTTP_204_NO_CONTENT)
def clear_logs(db: Db, caller: AdminDep) -> None:
    """Forget every line. Those of the container stay."""
    logs.clear(db, caller.user)
