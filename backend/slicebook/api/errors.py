"""Turn every failure into the same error body."""

import re
from collections.abc import Mapping

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from starlette.exceptions import HTTPException

from slicebook.core.errors import AppError, ErrorCode
from slicebook.core.http import SEND_PREFIX
from slicebook.core.logging import get_logger
from slicebook.schemas.common import ApiError, FieldError

logger = get_logger(__name__)

_HTTP_CODES = {
    404: ErrorCode.NOT_FOUND,
    405: ErrorCode.METHOD_NOT_ALLOWED,
    413: ErrorCode.TOO_LARGE,
}


def _response(
    status_code: int, error: ApiError, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code, content=error.model_dump(mode="json"), headers=headers
    )


# The name of a field, or its place in a list. A sender may invent others.
_PART = re.compile(r"^\w{1,40}$", re.ASCII)


def _tell_the_log(request: Request, **why: str) -> None:
    """Say why a request was refused, on the line that is written about it (core/http.py)."""
    request.state.why = why


async def _app_error(request: Request, exc: Exception) -> Response:
    assert isinstance(exc, AppError)  # noqa: S101 - registered for this type only
    _tell_the_log(request, code=exc.code.value)
    if request.url.path.startswith(SEND_PREFIX):
        # A slicer shows the whole answer to who pressed its button.
        return PlainTextResponse(exc.message, exc.status_code, exc.headers)
    return _response(exc.status_code, ApiError(code=exc.code, message=exc.message), exc.headers)


async def _http_error(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, HTTPException)  # noqa: S101 - registered for this type only
    code = _HTTP_CODES.get(exc.status_code, ErrorCode.INVALID_REQUEST)
    return _response(exc.status_code, ApiError(code=code, message=str(exc.detail)))


async def _validation_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)  # noqa: S101 - registered for this type only
    # FastAPI's default body repeats the rejected input, passwords included.
    fields = [
        FieldError(field=".".join(str(part) for part in error["loc"]), reason=error["type"])
        for error in exc.errors()
    ]
    told = [
        f"{one.field if all(map(_PART.match, one.field.split('.'))) else '?'}: {one.reason}"
        for one in fields[:5]
    ]
    _tell_the_log(request, code=ErrorCode.INVALID_REQUEST.value, fields=", ".join(told))
    error = ApiError(code=ErrorCode.INVALID_REQUEST, message="Invalid request", fields=fields)
    return _response(422, error)


async def _unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
    logger.error("unhandled error", error=type(exc).__name__, exc_info=exc)
    return _response(500, ApiError(code=ErrorCode.INTERNAL, message="Internal error"))


def install_error_handlers(app: FastAPI) -> None:
    """Register the handlers on ``app``."""
    app.add_exception_handler(AppError, _app_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(Exception, _unexpected_error)
