"""The turn order of a running encounter (`app/combat.py`). Every endpoint
answers with the encounter as in the campaign's overview."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import combat
from ..db import get_db
from ..models import Campaign, CampaignCharacter, Encounter
from ..schemas.campaign import CombatantsAdd, CombatantsOrder, NextTurn
from .campaigns import _campaign, _encounter

router = APIRouter(prefix="/api/campaigns/{campaign_id}/encounters/{encounter_id}", tags=["campaigns"])


def _active_encounter(
    encounter: Annotated[Encounter, Depends(_encounter)], db: Annotated[Session, Depends(get_db)]
) -> Encounter:
    combat.lock(db, encounter)
    if encounter.state != "active":
        raise HTTPException(status_code=409, detail=f"„{encounter.name}“ ist nicht aktiv")
    return encounter


ActiveEncounter = Annotated[Encounter, Depends(_active_encounter)]


@router.post("/combatants")
def add_combatants(
    body: CombatantsAdd,
    encounter: ActiveEncounter,
    campaign: Annotated[Campaign, Depends(_campaign)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    """All or none. The first ones begin the fight, later ones join it.
    Opponents become active and belong to this encounter from now on."""
    initiative_by_id = {combatant.id: combatant.initiative for combatant in body.combatants}
    links = db.scalars(
        select(CampaignCharacter).where(
            CampaignCharacter.campaign_id == campaign.id,
            CampaignCharacter.id.in_(initiative_by_id),
            CampaignCharacter.ended_at.is_(None),
        )
    ).all()
    if len(links) != len(body.combatants):
        raise HTTPException(status_code=404, detail="Combatant not found")
    fighting = {combatant.campaign_character_id for combatant in encounter.combatants}
    if fighting & set(initiative_by_id):
        raise HTTPException(status_code=409, detail="Jemand davon kämpft schon mit")
    combat.join(db, encounter, {link: initiative_by_id[link.id] for link in links})
    db.commit()
    return combat.encounter_payload(encounter)


@router.delete("/combatants/{combatant_id}")
def remove_combatant(
    combatant_id: UUID, encounter: ActiveEncounter, db: Annotated[Session, Depends(get_db)]
) -> dict:
    """An opponent stays assigned to the encounter."""
    combatant = next((c for c in encounter.combatants if c.campaign_character_id == combatant_id), None)
    if combatant is None:
        raise HTTPException(status_code=404, detail="Combatant not found")
    combat.leave(db, combatant.link)
    db.commit()
    return combat.encounter_payload(encounter)


@router.put("/order")
def set_order(body: CombatantsOrder, encounter: ActiveEncounter, db: Annotated[Session, Depends(get_db)]) -> dict:
    by_id = {combatant.campaign_character_id: combatant for combatant in encounter.combatants}
    if sorted(by_id) != sorted(body.combatant_ids):
        raise HTTPException(status_code=409, detail="Die Teilnehmer haben sich inzwischen geändert")
    combat.reorder([by_id[combatant_id] for combatant_id in body.combatant_ids])
    db.commit()
    return combat.encounter_payload(encounter)


@router.post("/next-turn")
def next_turn(body: NextTurn, encounter: ActiveEncounter, db: Annotated[Session, Depends(get_db)]) -> dict:
    """`body` is the turn that ends: a second tap or another device must not
    count a round twice, since effects can't be counted back up."""
    current = next((c.campaign_character_id for c in encounter.combatants if c.is_current), None)
    if current is None or (encounter.round, current) != (body.round, body.current_id):
        raise HTTPException(status_code=409, detail="Der Zug wurde schon weitergegeben")
    ended = combat.next_turn(db, encounter)
    db.commit()
    return {**combat.encounter_payload(encounter), "endedEffectIds": [str(effect_id) for effect_id in ended]}
