from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

CampaignName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


OpponentState = Literal["prepared", "active", "done"]


class CampaignWrite(BaseModel):
    """Body for creating and renaming a campaign."""

    name: CampaignName


class CampaignRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str


class CampaignCharactersAdd(BaseModel):
    character_ids: list[UUID] = Field(min_length=1)


class OpponentSelection(BaseModel):
    character_id: UUID
    count: int = Field(ge=1, le=20)


class OpponentsAdd(BaseModel):
    opponents: list[OpponentSelection] = Field(min_length=1)
    encounter_id: UUID | None = None


class OpponentsUpdate(BaseModel):
    """What is left out stays as it is; `encounter_id` null = no fight."""

    opponent_ids: list[UUID] = Field(min_length=1)
    state: OpponentState | None = None
    encounter_id: UUID | None = None


class EncounterWrite(BaseModel):
    name: CampaignName


class EncounterUpdate(BaseModel):
    """What is left out stays as it is."""

    name: CampaignName | None = None
    state: OpponentState | None = None


class CombatantAdd(BaseModel):
    id: UUID
    initiative: int = Field(ge=-50, le=100)


class CombatantsAdd(BaseModel):
    """`id`: of a player character's membership or an opponent's occurrence."""

    combatants: list[CombatantAdd] = Field(min_length=1)


class CombatantsOrder(BaseModel):
    combatant_ids: list[UUID]


class NextTurn(BaseModel):
    """The turn that ends."""

    round: int
    current_id: UUID
