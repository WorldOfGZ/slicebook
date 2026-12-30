"""Settings of the instance, for administrators."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from slicebook.api.access import AdminDep, Db, in_a_browser, just_confirmed
from slicebook.core.http import client_address
from slicebook.services import instance, sizes
from slicebook.services.instance import InstanceSettings

router = APIRouter(prefix="/settings", tags=["instance"])


class SettingsView(BaseModel):
    """The settings, and what helps to choose them."""

    settings: InstanceSettings
    seen_address: str | None = Field(
        description="Address the server sees for this request: a proxy's, if it is not trusted"
    )


class DiskUse(BaseModel):
    """What Slicebook takes somewhere, and what is left on that disk. In bytes."""

    used: int
    free: int | None = Field(description="Null when the disk does not answer")
    total: int | None = Field(description="What the disk holds in all")
    low: bool = Field(description="Whether it is nearly full")


class StorageView(BaseModel):
    """The two folders of Slicebook."""

    data: DiskUse = Field(description="`/data`: the database, its copies, pictures")
    library: DiskUse = Field(
        description="`/library`: files, photos and notes, also of what is in the trash"
    )
    same_disk: bool = Field(description="Whether they share the room that is left")


@router.get("", operation_id="getSettings")
def get_settings(db: Db, _caller: AdminDep) -> SettingsView:
    """The settings in force."""
    return SettingsView(settings=instance.read(db), seen_address=client_address.get())


@router.put("", operation_id="updateSettings")
def update_settings(db: Db, caller: AdminDep, body: InstanceSettings) -> InstanceSettings:
    """Replace the settings. They apply at once, without a restart.

    The public address and the trusted proxies take a browser and a password that was just typed.
    """
    before = instance.read(db)
    if (body.public_address, body.trusted_proxies) != (
        before.public_address,
        before.trusted_proxies,
    ):
        # Links for a new password start with the first one, and the second one says who counts
        # as whom: they would outlive a stolen token.
        just_confirmed(in_a_browser(caller))
    instance.write(db, caller.user, body)
    return body


@router.get("/storage", operation_id="getStorage")
def get_storage(db: Db, _caller: AdminDep) -> StorageView:
    """The room that Slicebook takes, and what is left on its disks."""
    data, library = sizes.of_data(), sizes.of_library(db)
    return StorageView(
        data=_describe(data),
        library=_describe(library),
        same_disk=bool(data.room and library.room and data.room.device == library.room.device),
    )


def _describe(found: sizes.Storage) -> DiskUse:
    room = found.room
    return DiskUse(
        used=found.used,
        free=room and room.free,
        total=room and room.total,
        low=bool(room and room.low),
    )
