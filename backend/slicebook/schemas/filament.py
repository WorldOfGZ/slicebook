"""What a filament looks like."""

from pydantic import BaseModel, ConfigDict, Field

from slicebook.integrations.contract import Finish


class FilamentLook(BaseModel):
    """What one colour does not say of a filament."""

    model_config = ConfigDict(from_attributes=True)

    colors: list[str] = Field(
        description="Every one as #rrggbb, when there are several. Empty otherwise"
    )
    side_by_side: bool = Field(
        description="Whether the colours run next to each other in the filament. Otherwise, one "
        "comes after the other"
    )
    finishes: list[Finish]
