"""Integrations: switched on by administrators, used by everyone (docs/adr/0020)."""

from dataclasses import asdict

from fastapi import APIRouter

from slicebook.api.access import AdminDep, CallerDep, Db
from slicebook.api.v1.prints import describe_recent
from slicebook.core.errors import AppError, ErrorCode
from slicebook.integrations import catalogue
from slicebook.integrations.contract import Suggestion
from slicebook.models import FileRole, Role, User
from slicebook.schemas.integrations import (
    IntegrationState,
    IntegrationUpdate,
    IntegrationView,
    MaterialView,
    SettingField,
    SpoolView,
    Suggested,
    TriedSettings,
)
from slicebook.schemas.projects import RecentFile
from slicebook.services import costs, integrations, materials, prints, spools

router = APIRouter(tags=["integrations"])


def _suggestions(db: Db, user: User, one: integrations.Overview) -> dict[Suggestion, Suggested]:
    asked = {field.suggestion for field in one.fields}
    if Suggestion.FAILED_PRINTS in asked and (known := prints.failed(db, user)):
        return {Suggestion.FAILED_PRINTS: Suggested(value=known.share, count=known.prints)}
    return {}


def _describe(db: Db, user: User, one: integrations.Overview) -> IntegrationView:
    return IntegrationView(
        id=one.manifest.id,
        capabilities=one.manifest.capabilities,
        outgoing=one.manifest.outgoing,
        enabled=one.enabled,
        fields=[SettingField.model_validate(field) for field in one.fields],
        state=IntegrationState.model_validate(one.state) if one.state else None,
        texts=catalogue.texts(one.manifest.id),
        suggestions=_suggestions(db, user, one),
    )


def _one(db: Db, user: User, name: str) -> IntegrationView:
    for one in integrations.overview(db):
        if one.manifest.id == name:
            return _describe(db, user, one)
    raise AppError(ErrorCode.NOT_FOUND, "Unknown integration", 404)


@router.get("/integrations", operation_id="listIntegrations")
def list_integrations(db: Db, caller: AdminDep) -> list[IntegrationView]:
    """Every integration, with its settings and its state."""
    return [_describe(db, caller.user, one) for one in integrations.overview(db)]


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
def check_integration(db: Db, caller: AdminDep, integration: str) -> IntegrationView:
    """Try an integration again, and finish what was waiting for it."""
    integrations.check(db, integration)
    spools.settle(db)
    return _one(db, caller.user, integration)


@router.post("/integrations/{integration}/example", operation_id="tryCosts")
def try_costs(db: Db, caller: AdminDep, integration: str, body: TriedSettings) -> RecentFile | None:
    """What settings would make of the last sliced file. Nothing is saved.

    For an integration that says what a print costs. Null when no file gives its time or weight.
    """
    estimate = costs.trial(db, integration, body.settings)
    files = describe_recent(db, caller.user, estimate, 50, FileRole.SLICED)
    return next((one for one in files if one.cost), None)


@router.get("/materials", operation_id="listMaterials")
def list_materials(db: Db, _caller: AdminDep) -> list[MaterialView]:
    """The materials of the sliced files, the most used first, to give them a price."""
    return [MaterialView.model_validate(one) for one in materials.used(db)]


@router.get("/spools", operation_id="listSpools")
def list_spools(db: Db, caller: CallerDep) -> list[SpoolView]:
    """The spools that a print can use, the last used first."""
    if caller.user.role == Role.VIEWER:
        raise AppError(ErrorCode.FORBIDDEN, "This account can only view projects", 403)
    found = spools.at_hand(db)
    source = spools.source_name(spools.source(db) or "")
    return [SpoolView(**asdict(spool), source=source) for spool in found]
