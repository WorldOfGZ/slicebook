"""Schemas shared by every resource."""

from typing import Literal

from pydantic import BaseModel, Field

from slicebook.core.errors import ErrorCode


class Health(BaseModel):
    """Service state. No version or detail: this route is open to anyone."""

    status: Literal["ok"] = "ok"


class FieldError(BaseModel):
    """One invalid field. The rejected value is never repeated back."""

    field: str = Field(description="Path of the field, for example body.title")
    reason: str = Field(description="Machine-readable reason, for example missing")


class ApiError(BaseModel):
    """Body of every error response."""

    code: ErrorCode
    message: str = Field(description="English message for developers; translate code for users")
    fields: list[FieldError] = []
