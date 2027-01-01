"""Campaigns and the game master's overview (roadmap slice 14)."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..campaigns import campaign_overview, opponent_choices, player_character_choices
from ..db import get_db
from ..models import Campaign, CampaignCharacter, Character
from ..schemas.campaign import CampaignCharactersAdd, CampaignRead, CampaignWrite

router = APIRouter(prefix="/api/campaigns", tags=["campaigns"])


def _campaign(campaign_id: UUID, db: Annotated[Session, Depends(get_db)]) -> Campaign:
    campaign = db.get(Campaign, campaign_id)
    if campaign is None:
        raise HTTPException(status_code=404, detail="Campaign not found")
    return campaign


@router.get("", response_model=list[CampaignRead])
def list_campaigns(db: Annotated[Session, Depends(get_db)]) -> list[Campaign]:
    """Newest first, so `/sl` opens with the latest campaign."""
    return list(db.scalars(select(Campaign).order_by(Campaign.created_at.desc(), Campaign.name)))


@router.post("", response_model=CampaignRead, status_code=201)
def create_campaign(body: CampaignWrite, db: Annotated[Session, Depends(get_db)]) -> Campaign:
    campaign = Campaign(name=body.name)
    db.add(campaign)
    db.commit()
    db.refresh(campaign)
    return campaign


@router.get("/character-choices")
def list_character_choices(db: Annotated[Session, Depends(get_db)]) -> list[dict]:
    return player_character_choices(db)


@router.get("/opponent-choices")
def list_opponent_choices(db: Annotated[Session, Depends(get_db)]) -> list[dict]:
    return opponent_choices(db)


@router.patch("/{campaign_id}", response_model=CampaignRead)
def rename_campaign(
    body: CampaignWrite, campaign: Annotated[Campaign, Depends(_campaign)], db: Annotated[Session, Depends(get_db)]
) -> Campaign:
    campaign.name = body.name
    db.commit()
    db.refresh(campaign)
    return campaign


@router.delete("/{campaign_id}", status_code=204)
def delete_campaign(
    campaign: Annotated[Campaign, Depends(_campaign)], db: Annotated[Session, Depends(get_db)]
) -> None:
    """Also removes its memberships; the characters themselves stay."""
    db.delete(campaign)
    db.commit()


@router.get("/{campaign_id}/overview")
def get_campaign_overview(
    campaign: Annotated[Campaign, Depends(_campaign)], db: Annotated[Session, Depends(get_db)]
) -> dict:
    return campaign_overview(db, campaign)


@router.post("/{campaign_id}/characters", status_code=204)
def add_campaign_characters(
    body: CampaignCharactersAdd,
    campaign: Annotated[Campaign, Depends(_campaign)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    """All or none. A character can only take part in one campaign at a time."""
    for character_id in dict.fromkeys(body.character_ids):
        character = db.get(Character, character_id)
        if character is None:
            raise HTTPException(status_code=422, detail="Unknown character")
        if character.master_character_id is not None:
            raise HTTPException(status_code=422, detail=f"{character.name} ist ein Gefährte und kommt mit seinem Meister")
        if character.role != "player":
            raise HTTPException(status_code=422, detail=f"{character.name} ist kein Spielercharakter")
        other = db.scalar(
            select(Campaign.name)
            .join(CampaignCharacter, CampaignCharacter.campaign_id == Campaign.id)
            .where(
                CampaignCharacter.character_id == character_id,
                CampaignCharacter.ended_at.is_(None),
                CampaignCharacter.name.is_(None),
            )
        )
        if other is not None:
            raise HTTPException(status_code=409, detail=f"{character.name} nimmt bereits an „{other}“ teil")
        db.add(CampaignCharacter(campaign_id=campaign.id, character_id=character_id))
    try:
        db.commit()
    except IntegrityError as exc:
        # The partial unique index: someone was added elsewhere just now.
        db.rollback()
        raise HTTPException(status_code=409, detail="Ein Charakter nimmt bereits an einer Kampagne teil") from exc


@router.delete("/{campaign_id}/characters/{character_id}", status_code=204)
def end_campaign_membership(
    character_id: UUID,
    campaign: Annotated[Campaign, Depends(_campaign)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    """Ends the membership; the row stays as history."""
    membership = db.scalar(
        select(CampaignCharacter).where(
            CampaignCharacter.campaign_id == campaign.id,
            CampaignCharacter.character_id == character_id,
            CampaignCharacter.ended_at.is_(None),
            CampaignCharacter.name.is_(None),
        )
    )
    if membership is None:
        raise HTTPException(status_code=404, detail="Character doesn't take part in this campaign")
    membership.ended_at = datetime.now(UTC)
    db.commit()
