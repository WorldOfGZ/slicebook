"""Application factory."""

import asyncio
import time
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager, suppress

from fastapi import FastAPI

from slicebook import __version__
from slicebook.api import handover, sending, share, v1
from slicebook.api.errors import install_error_handlers
from slicebook.api.web import install_frontends
from slicebook.core.config import get_settings
from slicebook.core.database import get_engine, open_database, upgrade_database
from slicebook.core.errors import AppError
from slicebook.core.http import (
    MAX_BODY,
    ClientMiddleware,
    RequestLogMiddleware,
    SecurityHeadersMiddleware,
)
from slicebook.core.logging import configure_logging, get_logger
from slicebook.services import (
    backups,
    checkup,
    instance,
    photos,
    setup,
    spools,
    updates,
    upkeep,
)
from slicebook.services.analysis import Reader
from slicebook.services.printers import Watcher
from slicebook.storage import library

logger = get_logger(__name__)

_MINUTE = 60
_HOUR = 60 * _MINUTE
_DAY = 24 * _HOUR


async def _to_the_end[T](work: Callable[[], T]) -> T:
    """Run it in a thread. A stop waits for it: the database must not close while it reads."""
    running = asyncio.create_task(asyncio.to_thread(work))
    try:
        await asyncio.wait({running})
    except asyncio.CancelledError:
        with suppress(Exception):
            await running
        raise
    return await running


def _clean_up() -> None:
    started = time.monotonic()
    with open_database() as db:
        upkeep.run(db)
    logger.debug("clean-up done", seconds=round(time.monotonic() - started, 1))


async def _clean_up_daily() -> None:
    while True:
        await asyncio.sleep(_DAY)
        try:
            await _to_the_end(_clean_up)
        except Exception as exc:
            logger.error("daily clean-up failed", error=type(exc).__name__, exc_info=exc)


def _look_for_updates() -> None:
    if updates.due():
        with open_database() as db:
            updates.look(db)


async def _look_for_updates_daily() -> None:
    while True:
        try:
            await _to_the_end(_look_for_updates)
        except Exception as exc:
            logger.error("looking for updates failed", error=type(exc).__name__, exc_info=exc)
        # Once a day, and every hour while there is no answer.
        await asyncio.sleep(_HOUR)


def _copy() -> None:
    with open_database() as db:
        backups.make_daily(db)


async def _copy_daily() -> None:
    while True:
        try:
            await _to_the_end(_copy)
        except Exception as exc:
            logger.error("no copy of the database", error=type(exc).__name__, exc_info=exc)
        # Once a day, and every hour while it fails: a server may sleep at night.
        await asyncio.sleep(_HOUR)


def _weigh_photos() -> None:
    with open_database() as db:
        photos.weigh(db)


async def _weigh_photos_daily() -> None:
    while True:
        pause = _DAY
        try:
            await _to_the_end(_weigh_photos)
        except AppError:
            # The library is away: the storage layer has logged it.
            pause = _HOUR
        except Exception as exc:
            logger.error("size of the photos", error=type(exc).__name__, exc_info=exc)
        await asyncio.sleep(pause)


def _settle_spools() -> bool:
    with open_database() as db:
        return spools.settle(db)


async def _settle_spools_daily() -> None:
    pause = _MINUTE
    while True:
        answered = False
        try:
            answered = await _to_the_end(_settle_spools)
        except Exception as exc:
            logger.error("spools of older prints", error=type(exc).__name__, exc_info=exc)
        # What knows them may start after this application: soon at first, then less and less often.
        await asyncio.sleep(_DAY if answered else pause)
        pause = _MINUTE if answered else min(2 * pause, _HOUR)


@contextmanager
def _said_if_it_fails() -> Iterator[None]:
    """The log then holds the reason, which people read after the next start."""
    try:
        yield
    except Exception as exc:
        logger.error("cannot start", error=type(exc).__name__, exc_info=exc)
        raise


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    with _said_if_it_fails():
        upgrade_database()
        library.forget_parcels()
        with open_database() as db:
            instance.apply(instance.read(db))
            upkeep.run(db)
            setup.announce(db)
    daily = [
        asyncio.create_task(_clean_up_daily()),
        asyncio.create_task(_look_for_updates_daily()),
        asyncio.create_task(_copy_daily()),
        asyncio.create_task(_settle_spools_daily()),
        asyncio.create_task(_weigh_photos_daily()),
    ]
    reader = Reader()
    watcher = Watcher()
    logger.info("started", version=__version__)
    yield
    for task in daily:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
    await asyncio.to_thread(reader.stop)
    await asyncio.to_thread(watcher.stop)
    await asyncio.to_thread(checkup.stop)
    get_engine().dispose()
    logger.info("stopped")


def create_app() -> FastAPI:
    """Build the application."""
    app = FastAPI(
        title="Slicebook",
        # The API version, not the application's: this description is readable by anyone.
        version="v1",
        lifespan=_lifespan,
        max_body_size=MAX_BODY,
        openapi_url="/api/v1/openapi.json",
        # The bundled documentation pages load their scripts from a CDN.
        docs_url=None,
        redoc_url=None,
    )
    install_error_handlers(app)
    app.include_router(v1.router)
    app.include_router(handover.router)
    app.include_router(sending.router)
    app.include_router(share.router)
    static_dir = get_settings().static_dir
    if static_dir.is_dir():
        install_frontends(app, static_dir)
    # Added last, so outermost: they also cover errors and static files.
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestLogMiddleware)
    app.add_middleware(ClientMiddleware)
    return app
