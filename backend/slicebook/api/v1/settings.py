"""Settings of the instance, for administrators."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from slicebook.api.access import AdminDep, Db
from slicebook.core.http import client_address
from slicebook.services import instance
from slicebook.services.instance import InstanceSettings

router = APIRouter(prefix="/settings", tags=["instance"])


class SettingsView(BaseModel):
    """The settings, and what helps to choose them."""

    settings: InstanceSettings
    seen_address: str | None = Field(
        description="Address the server sees for this request: a proxy's, if it is not trusted"
    )


@router.get("", operation_id="getSettings")
def get_settings(db: Db, _caller: AdminDep) -> SettingsView:
    """The settings in force."""
    return SettingsView(settings=instance.read(db), seen_address=client_address.get())


@router.put("", operation_id="updateSettings")
def update_settings(db: Db, caller: AdminDep, body: InstanceSettings) -> InstanceSettings:
    """Replace the settings. They apply at once, without a restart."""
    instance.write(db, caller.user, body)
    return body
