from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

CampaignName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class CampaignWrite(BaseModel):
    """Body for creating and renaming a campaign."""

    name: CampaignName


class CampaignRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str


class CampaignCharactersAdd(BaseModel):
    character_ids: list[UUID] = Field(min_length=1)
