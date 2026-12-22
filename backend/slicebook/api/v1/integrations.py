"""Integrations: switched on by administrators, used by everyone (docs/adr/0020)."""

from dataclasses import asdict

from fastapi import APIRouter

from slicebook.api.access import AdminDep, CallerDep, Db
from slicebook.core.errors import AppError, ErrorCode
from slicebook.integrations import catalogue
from slicebook.models import Role
from slicebook.schemas.integrations import (
    IntegrationState,
    IntegrationUpdate,
    IntegrationView,
    SettingField,
    SpoolView,
)
from slicebook.services import integrations, spools

router = APIRouter(tags=["integrations"])


def _describe(one: integrations.Overview) -> IntegrationView:
    return IntegrationView(
        id=one.manifest.id,
        capabilities=one.manifest.capabilities,
        outgoing=one.manifest.outgoing,
        enabled=one.enabled,
        fields=[SettingField.model_validate(field) for field in one.fields],
        state=IntegrationState.model_validate(one.state) if one.state else None,
        texts=catalogue.texts(one.manifest.id),
    )


def _one(db: Db, name: str) -> IntegrationView:
    for one in integrations.overview(db):
        if one.manifest.id == name:
            return _describe(one)
    raise AppError(ErrorCode.NOT_FOUND, "Unknown integration", 404)


@router.get("/integrations", operation_id="listIntegrations")
def list_integrations(db: Db, _caller: AdminDep) -> list[IntegrationView]:
    """Every integration, with its settings and its state."""
    return [_describe(one) for one in integrations.overview(db)]


@router.put("/integrations/{integration}", operation_id="updateIntegration")
def update_integration(
    db: Db, caller: AdminDep, integration: str, body: IntegrationUpdate
) -> IntegrationView:
    """Switch an integration on or off, at once. It is tried when it is switched on.

    One that does not work stays on: the state says why.
    """
    integrations.configure(db, caller.user, integration, enabled=body.enabled, values=body.settings)
    return check_integration(db, caller, integration)


@router.post("/integrations/{integration}/check", operation_id="checkIntegration")
def check_integration(db: Db, _caller: AdminDep, integration: str) -> IntegrationView:
    """Try an integration again, and finish what was waiting for it."""
    integrations.check(db, integration)
    spools.settle(db)
    return _one(db, integration)


@router.get("/spools", operation_id="listSpools")
def list_spools(db: Db, caller: CallerDep) -> list[SpoolView]:
    """The spools that a print can use, the last used first."""
    if caller.user.role == Role.VIEWER:
        raise AppError(ErrorCode.FORBIDDEN, "This account can only view projects", 403)
    found = spools.at_hand(db)
    source = spools.source_name(spools.source(db) or "")
    return [SpoolView(**asdict(spool), source=source) for spool in found]
