"""New versions of Slicebook, asked of GitHub once a day, if an administrator wants it.

Nothing is sent but the question: neither the version in use nor anything of this instance
(docs/adr/0023). The answer is only kept in memory.
"""

from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from threading import Lock
from typing import Annotated

from pydantic import BaseModel, StringConstraints, ValidationError
from sqlalchemy.orm import Session

from slicebook import __version__
from slicebook.core.config import get_settings
from slicebook.core.logging import get_logger
from slicebook.integrations.contract import IntegrationError, Problem
from slicebook.integrations.outgoing import Outgoing
from slicebook.models import User
from slicebook.models.base import utc_now
from slicebook.services import instance, releases
from slicebook.services.releases import Release

logger = get_logger(__name__)

SITE = "https://github.com/WorldOfGZ/slicebook"
# An instance that is far behind still gets an answer of a reasonable size.
_MOST = 30
_NOTES = 10


@dataclass(frozen=True)
class Found:
    """The last version that was published, and what changed since the one in use."""

    version: str
    day: date
    releases: list[Release] = field(default_factory=list)

    @property
    def page(self) -> str:
        """Where people read about it."""
        return f"{SITE}/releases/tag/v{self.version}"


@dataclass(frozen=True)
class State:
    """How the last question went."""

    at: datetime | None = None
    found: Found | None = None
    problem: Problem | None = None


class _Latest(BaseModel):
    tag_name: Annotated[str, StringConstraints(pattern=r"^v\d+\.\d+\.\d+$")]
    published_at: datetime


class _Memory:
    state = State()


_memory = _Memory()
_one_by_one = Lock()


def state() -> State:
    """What is known, without asking anyone."""
    return _memory.state


def available() -> Found | None:
    """A version newer than the one in use."""
    found = _memory.state.found
    return found if found and _newer(found.version) else None


def forget() -> None:
    """Know nothing any more."""
    _memory.state = State()


def choose(db: Session, actor: User, *, enabled: bool) -> None:
    """Whether to ask. The first answer comes at once."""
    settings = instance.read(db)
    instance.write(db, actor, settings.model_copy(update={"check_updates": enabled}))
    if enabled:
        look(db)
    else:
        # Not before the end of a question that was already on its way.
        with _one_by_one:
            forget()


def mark_read(db: Session, user: User, version: str) -> None:
    """Say no more of what a version changed. A device that is late takes nothing back."""
    if user.news_read is None or releases.number(version) > releases.number(user.news_read):
        user.news_read = version
        db.commit()


def due() -> bool:
    """Whether it is time to ask again."""
    last = _memory.state
    # A little less than a day, so that a question asked every hour does not slip.
    wait = timedelta(minutes=50) if last.problem else timedelta(hours=23, minutes=30)
    return last.at is None or utc_now() - last.at > wait


def look(db: Session) -> None:
    """Ask, if someone wants it."""
    with _one_by_one:
        if not instance.read(db).check_updates:
            return
        try:
            _memory.state = State(at=utc_now(), found=_ask())
        except IntegrationError as exc:
            # What was known is still true.
            _memory.state = replace(_memory.state, at=utc_now(), problem=exc.problem)
            logger.warning("no answer about new versions", problem=exc.problem.value)


def _newer(version: str) -> bool:
    return releases.number(version) > releases.number(__version__)


def _ask() -> Found:
    answer = _github("application/vnd.github+json").get("/releases/latest")
    try:
        latest = _Latest.model_validate(answer)
    except ValidationError as exc:
        raise IntegrationError(Problem.UNEXPECTED) from exc
    version, day = latest.tag_name.removeprefix("v"), latest.published_at.date()
    if not _newer(version):
        return Found(version, day)
    try:
        text = _github("application/vnd.github.raw+json").text(
            "/contents/CHANGELOG.md", {"ref": latest.tag_name}
        )
    except IntegrationError:
        # Knowing that it exists is what matters: its page says the rest.
        return Found(version, day)
    read = releases.read(text, version, day, _files(version))
    return Found(version, day, [one for one in read if _newer(one.version)][:_MOST])


def _github(accept: str) -> Outgoing:
    return Outgoing(get_settings().releases_url.rstrip("/"), headers={"Accept": accept})


def _files(version: str) -> str:
    return f"{SITE}/blob/v{version}"


def notes() -> list[Release]:
    """What the version in use changed, and those before it. The image brings its changelog."""
    try:
        text = _changelog().read_text(encoding="utf-8")
    except OSError:
        return []
    return releases.read(text, __version__, site=_files(__version__))[:_NOTES]


def _changelog() -> Path:
    # Next to the package in the image, at the root of the repository otherwise.
    beside = Path(__file__).resolve().parents[2] / "CHANGELOG.md"
    return beside if beside.is_file() else beside.parents[1] / "CHANGELOG.md"
