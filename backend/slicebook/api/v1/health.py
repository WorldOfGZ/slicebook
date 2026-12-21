"""Health check, used by the container and by uptime monitors."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from slicebook.core.database import get_session
from slicebook.core.errors import AppError, ErrorCode
from slicebook.core.logging import get_logger
from slicebook.schemas.common import ApiError, Health

logger = get_logger(__name__)
router = APIRouter(tags=["system"])


@router.head("/health", include_in_schema=False)
@router.get("/health", operation_id="getHealth", responses={503: {"model": ApiError}})
def get_health(session: Annotated[Session, Depends(get_session)]) -> Health:
    """Tell whether the service and its database respond."""
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.error("database unreachable", error=type(exc).__name__)
        raise AppError(ErrorCode.UNAVAILABLE, "The database does not respond", 503) from exc
    return Health()
