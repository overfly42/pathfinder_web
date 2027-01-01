"""Campaigns and the game master's overview (roadmap slice 14)."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import combat
from ..campaigns import campaign_overview, opponent_choices, player_character_choices
from ..db import get_db
from ..models import Campaign, CampaignCharacter, Character, Encounter
from ..occurrences import new_occurrence, numbered_names
from ..schemas.campaign import (
    CampaignCharactersAdd,
    CampaignRead,
    CampaignWrite,
    EncounterUpdate,
    EncounterWrite,
    OpponentsAdd,
    OpponentsUpdate,
)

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
    """Also removes its memberships, opponents and encounters; the characters
    themselves stay."""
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
    combat.leave(db, membership)
    membership.ended_at = datetime.now(UTC)
    db.commit()


def _encounter(
    encounter_id: UUID, campaign: Annotated[Campaign, Depends(_campaign)], db: Annotated[Session, Depends(get_db)]
) -> Encounter:
    encounter = db.get(Encounter, encounter_id)
    if encounter is None or encounter.campaign_id != campaign.id:
        raise HTTPException(status_code=404, detail="Encounter not found")
    return encounter


def _opponents(db: Session, campaign: Campaign, *conditions) -> list[CampaignCharacter]:
    return list(
        db.scalars(
            select(CampaignCharacter).where(
                CampaignCharacter.campaign_id == campaign.id, CampaignCharacter.name.is_not(None), *conditions
            )
        )
    )


@router.post("/{campaign_id}/opponents", status_code=204)
def add_opponents(
    body: OpponentsAdd, campaign: Annotated[Campaign, Depends(_campaign)], db: Annotated[Session, Depends(get_db)]
) -> None:
    """All or none. They take over the state of their encounter."""
    encounter = _encounter(body.encounter_id, campaign, db) if body.encounter_id else None
    names = [opponent.name for opponent in _opponents(db, campaign)]
    for selection in body.opponents:
        character = db.get(Character, selection.character_id)
        if character is None:
            raise HTTPException(status_code=422, detail="Unknown character")
        if character.role == "player" or character.master_character_id is not None:
            raise HTTPException(status_code=422, detail=f"{character.name} ist kein NSC oder Monster")
        for name in numbered_names(character.name, names, selection.count):
            names.append(name)
            occurrence = new_occurrence(character, name)
            occurrence.campaign_id = campaign.id
            if encounter is not None:
                occurrence.encounter_id = encounter.id
                occurrence.state = encounter.state
            db.add(occurrence)
    db.commit()


@router.patch("/{campaign_id}/opponents", status_code=204)
def update_opponents(
    body: OpponentsUpdate, campaign: Annotated[Campaign, Depends(_campaign)], db: Annotated[Session, Depends(get_db)]
) -> None:
    """All or none. Put into another encounter they take over its state,
    unless the body sets one."""
    opponents = _opponents(db, campaign, CampaignCharacter.id.in_(body.opponent_ids))
    if len(opponents) != len(set(body.opponent_ids)):
        raise HTTPException(status_code=404, detail="Opponent not found")
    state = body.state
    if "encounter_id" in body.model_fields_set:
        encounter = _encounter(body.encounter_id, campaign, db) if body.encounter_id else None
        for opponent in opponents:
            if opponent.encounter_id != body.encounter_id:
                combat.leave(db, opponent)
            opponent.encounter_id = body.encounter_id
        if encounter is not None:
            state = state or encounter.state
    if state is not None:
        for opponent in opponents:
            opponent.state = state
    db.commit()


@router.delete("/{campaign_id}/opponents/{opponent_id}", status_code=204)
def remove_opponent(
    opponent_id: UUID, campaign: Annotated[Campaign, Depends(_campaign)], db: Annotated[Session, Depends(get_db)]
) -> None:
    """With its gear, effects etc.; the NPC or monster itself stays."""
    opponents = _opponents(db, campaign, CampaignCharacter.id == opponent_id)
    if not opponents:
        raise HTTPException(status_code=404, detail="Opponent not found")
    combat.leave(db, opponents[0])
    db.delete(opponents[0])
    db.commit()


@router.post("/{campaign_id}/encounters", status_code=201)
def create_encounter(
    body: EncounterWrite, campaign: Annotated[Campaign, Depends(_campaign)], db: Annotated[Session, Depends(get_db)]
) -> dict:
    encounter = Encounter(campaign_id=campaign.id, name=body.name)
    db.add(encounter)
    db.commit()
    return combat.encounter_payload(encounter)


@router.patch("/{campaign_id}/encounters/{encounter_id}")
def update_encounter(
    body: EncounterUpdate,
    encounter: Annotated[Encounter, Depends(_encounter)],
    campaign: Annotated[Campaign, Depends(_campaign)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    """A new state goes to all its opponents; each can be changed on its own
    afterwards. Leaving "active" ends a running fight."""
    if body.state is not None and body.state != encounter.state:
        running = body.state == "active" and db.scalar(
            select(Encounter.name).where(Encounter.campaign_id == campaign.id, Encounter.state == "active")
        )
        if running:
            raise HTTPException(status_code=409, detail=f"Es läuft schon ein Kampf: „{running}“. Beende ihn zuerst.")
        if encounter.state == "active":
            combat.lock(db, encounter)
            combat.stop(encounter)
        encounter.state = body.state
        for opponent in _opponents(db, campaign, CampaignCharacter.encounter_id == encounter.id):
            opponent.state = body.state
    if body.name is not None:
        encounter.name = body.name
    try:
        db.commit()
    except IntegrityError as exc:
        # The partial unique index: another one became active just now.
        db.rollback()
        raise HTTPException(status_code=409, detail="Es läuft schon ein Kampf") from exc
    return combat.encounter_payload(encounter)


@router.delete("/{campaign_id}/encounters/{encounter_id}", status_code=204)
def delete_encounter(
    encounter: Annotated[Encounter, Depends(_encounter)], db: Annotated[Session, Depends(get_db)]
) -> None:
    """Its opponents stay in the campaign, without an encounter."""
    db.delete(encounter)
    db.commit()
