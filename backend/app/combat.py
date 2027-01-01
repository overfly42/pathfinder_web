"""A running encounter: who fights, in which order, whose turn it is
(roadmap slice 14, step 7). Hit points and effects stay with the characters
and occurrences themselves."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import CampaignCharacter, Character, CharacterCompanion, Encounter, EncounterCombatant
from .occurrences import Occurrence
from .read_once import preload_characters, read_once
from .routers.characters import advance_effects
from .sheet import build_character_sheet


def encounter_payload(encounter: Encounter) -> dict:
    """`round` 0 = the fight hasn't begun. `combatants` in turn order; `id`
    is the one of the membership (a player character) or occurrence."""
    order = turn_order(encounter)
    return {
        "id": str(encounter.id),
        "name": encounter.name,
        "state": encounter.state,
        "round": encounter.round,
        "combatants": [{"id": str(c.campaign_character_id), "initiative": c.initiative} for c in order],
        "currentId": next((str(c.campaign_character_id) for c in order if c.is_current), None),
    }


def turn_order(encounter: Encounter) -> list[EncounterCombatant]:
    return sorted(encounter.combatants, key=lambda combatant: combatant.position)


def lock(db: Session, encounter: Encounter) -> None:
    """Against two devices changing the turn order at once: waits for the
    other one and reads what it left."""
    db.refresh(encounter, with_for_update=True)


def reorder(order: list[EncounterCombatant]) -> None:
    for position, combatant in enumerate(order):
        combatant.position = position


def _played(link: CampaignCharacter) -> Character | Occurrence:
    return Occurrence(link) if link.is_occurrence else link.character


def _initiative_bonuses(db: Session, links: list[CampaignCharacter]) -> dict[UUID, int]:
    with read_once(db):
        preload_characters(db, [link.character_id for link in links])
        return {link.id: int(build_character_sheet(_played(link), db)["initiative"]) for link in links}


def join(db: Session, encounter: Encounter, initiatives: dict[CampaignCharacter, int]) -> None:
    """Sorts them into the turn order; on a tie the higher initiative bonus
    goes first. The first ones to join begin the fight."""
    bonuses = _initiative_bonuses(db, list(initiatives))
    order = turn_order(encounter)
    for link, initiative in initiatives.items():
        new = EncounterCombatant(link=link, initiative=initiative, initiative_bonus=bonuses[link.id], is_current=False)
        rank = (new.initiative, new.initiative_bonus)
        order.insert(
            next((i for i, c in enumerate(order) if (c.initiative, c.initiative_bonus) < rank), len(order)), new
        )
        encounter.combatants.append(new)
        if link.is_occurrence:
            link.encounter_id = encounter.id
            link.state = "active"
    reorder(order)
    if not any(combatant.is_current for combatant in order):
        order[0].is_current = True
    encounter.round = max(encounter.round, 1)


def leave(db: Session, link: CampaignCharacter) -> None:
    """Takes someone out of the turn order, if they are in one. A turn they
    had goes to the next one, or back to the last one of the round."""
    combatant = db.scalar(select(EncounterCombatant).where(EncounterCombatant.campaign_character_id == link.id))
    if combatant is None:
        return
    encounter = db.get(Encounter, combatant.encounter_id)
    lock(db, encounter)
    order = turn_order(encounter)
    combatant = next((c for c in order if c.campaign_character_id == link.id), None)
    if combatant is None:
        return
    index = order.index(combatant)
    order.remove(combatant)
    if combatant.is_current and order:
        order[min(index, len(order) - 1)].is_current = True
    encounter.combatants.remove(combatant)
    # A following `lock` would read the old state again.
    db.flush()


def stop(encounter: Encounter) -> None:
    """Forgets round and turn order; damage and effects stay."""
    encounter.round = 0
    encounter.combatants.clear()


def next_turn(db: Session, encounter: Encounter) -> list[UUID]:
    """Passes the turn on, skipping opponents that are done. After the last
    one a new round begins, and the effects of everyone in the fight and of
    the player characters' companions count down. Returns the ids of the
    effects that ended."""
    order = turn_order(encounter)
    able = [combatant.link.state != "done" or not combatant.link.is_occurrence for combatant in order]
    current = next((i for i, combatant in enumerate(order) if combatant.is_current), -1)
    following = next((i for i in range(current + 1, len(order)) if able[i]), None)
    ended: list[UUID] = []
    if following is None:
        encounter.round += 1
        ended = _advance_round(db, [combatant.link for combatant in order])
        following = able.index(True) if True in able else 0
    for index, combatant in enumerate(order):
        combatant.is_current = index == following
    return ended


def _advance_round(db: Session, links: list[CampaignCharacter]) -> list[UUID]:
    master_ids = [link.character_id for link in links if not link.is_occurrence]
    companions = db.scalars(
        select(Character)
        .join(CharacterCompanion, CharacterCompanion.companion_character_id == Character.id)
        .where(CharacterCompanion.master_character_id.in_(master_ids))
    )
    ended = []
    for played in [*(_played(link) for link in links), *companions]:
        before = [effect.id for effect in played.effects]
        left = {effect.id for effect in advance_effects(db, played, "round")}
        ended += [effect_id for effect_id in before if effect_id not in left]
    return ended
