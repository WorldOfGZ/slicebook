"""Application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from slicebook import __version__
from slicebook.api import v1
from slicebook.api.errors import install_error_handlers
from slicebook.api.web import install_frontends
from slicebook.core.config import get_settings
from slicebook.core.database import get_engine, upgrade_database
from slicebook.core.http import RequestLogMiddleware, SecurityHeadersMiddleware
from slicebook.core.logging import configure_logging, get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    upgrade_database()
    logger.info("started", version=__version__)
    yield
    get_engine().dispose()
    logger.info("stopped")


def create_app() -> FastAPI:
    """Build the application."""
    app = FastAPI(
        title="Slicebook",
        # The API version, not the application's: this description is readable by anyone.
        version="v1",
        lifespan=_lifespan,
        openapi_url="/api/v1/openapi.json",
        # The bundled documentation pages load their scripts from a CDN.
        docs_url=None,
        redoc_url=None,
    )
    install_error_handlers(app)
    app.include_router(v1.router)
    static_dir = get_settings().static_dir
    if static_dir.is_dir():
        install_frontends(app, static_dir)
    # Added last, so outermost: they also cover errors and static files.
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestLogMiddleware)
    return app
