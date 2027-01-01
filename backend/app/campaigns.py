"""Campaigns and the game master's overview (roadmap slice 14). All values
come from `sheet.py`'s `build_character_sheet`; nothing is computed here."""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from .combat import encounter_payload
from .models import BaseRace, Campaign, CampaignCharacter, Character, CharacterCompanion, User
from .occurrences import Occurrence
from .read_once import play_state_options, preload_characters, read_once
from .rules.companions import WAHRNEHMUNG_SKILL_ID
from .sheet import build_character_sheet

# Taken over from the sheet unchanged.
_SHEET_KEYS = (
    "id",
    "name",
    "race",
    "level",
    "hp",
    "armorClass",
    "armorClassTouch",
    "armorClassFlatFooted",
    "initiative",
    "saves",
    "senses",
    "activeEffects",
)
# The game master also plays these.
_OPPONENT_KEYS = (*_SHEET_KEYS, "speed", "weaponAttacks")


def _class_label(character: Character) -> str:
    return " / ".join(f"{entry['class_name']} {entry['level']}" for entry in character.classes)


def _overview_entry(db: Session, character: Character, keys: tuple[str, ...] = _SHEET_KEYS) -> dict:
    sheet = build_character_sheet(character, db)
    return {
        **{key: sheet[key] for key in keys},
        "perception": next(
            (skill["value"] for skill in sheet["skills"] if skill["key"] == str(WAHRNEHMUNG_SKILL_ID)), None
        ),
    }


def _name_order(name: str) -> list[tuple[int, int | str]]:
    """Sorts "Goblin 2" before "Goblin 10"."""
    return [(0, int(part)) if part.isdigit() else (1, part) for part in re.split(r"(\d+)", name.casefold()) if part]


def _opponents(db: Session, links: list[CampaignCharacter]) -> list[dict]:
    preload_characters(db, [link.character_id for link in links])
    db.scalars(
        select(CampaignCharacter)
        .where(CampaignCharacter.id.in_([link.id for link in links]))
        .options(*play_state_options(CampaignCharacter))
    ).all()
    return [
        {
            **_overview_entry(db, Occurrence(link), _OPPONENT_KEYS),
            "id": str(link.id),
            "characterId": str(link.character_id),
            "role": link.character.role,
            "classLabel": _class_label(link.character),
            "state": link.state,
            "encounterId": str(link.encounter_id) if link.encounter_id else None,
        }
        for link in sorted(links, key=lambda link: _name_order(link.name))
    ]


def campaign_overview(db: Session, campaign: Campaign) -> dict:
    """The campaign's current characters with their companions, the names of
    those who no longer take part, its opponents and its encounters."""
    with read_once(db):
        return _campaign_overview(db, campaign)


def _campaign_overview(db: Session, campaign: Campaign) -> dict:
    memberships = [m for m in campaign.memberships if not m.is_occurrence]
    membership_ids = {m.character_id: m.id for m in memberships if m.ended_at is None}
    current = [m.character for m in memberships if m.ended_at is None]
    current_ids = {character.id for character in current}
    former = {m.character_id: m.character.name for m in memberships if m.character_id not in current_ids}

    companions: dict = {}
    for master_id, companion in db.execute(
        select(CharacterCompanion.master_character_id, Character)
        .join(Character, Character.id == CharacterCompanion.companion_character_id)
        .where(CharacterCompanion.master_character_id.in_(current_ids))
        .order_by(Character.name)
    ).all():
        companions.setdefault(master_id, []).append(companion)
    preload_characters(db, [*current_ids, *(c.id for group in companions.values() for c in group)])

    return {
        "id": str(campaign.id),
        "name": campaign.name,
        "characters": [
            {
                **_overview_entry(db, character),
                "membershipId": str(membership_ids[character.id]),
                "classLabel": _class_label(character),
                "companions": [_overview_entry(db, companion) for companion in companions.get(character.id, [])],
            }
            for character in sorted(current, key=lambda character: character.name.casefold())
        ],
        "opponents": _opponents(db, [m for m in campaign.memberships if m.is_occurrence]),
        "encounters": [encounter_payload(encounter) for encounter in campaign.encounters],
        "formerCharacters": [
            {"id": str(character_id), "name": name}
            for character_id, name in sorted(former.items(), key=lambda entry: entry[1].casefold())
        ],
    }


def player_character_choices(db: Session) -> list[dict]:
    """Every player character, with the campaign it currently takes part in
    (`None` = free to join). Companions come along with their master."""
    campaign_by_character_id = {
        character_id: {"id": str(campaign_id), "name": name}
        for character_id, campaign_id, name in db.execute(
            select(CampaignCharacter.character_id, Campaign.id, Campaign.name)
            .join(Campaign, Campaign.id == CampaignCharacter.campaign_id)
            .where(CampaignCharacter.ended_at.is_(None), CampaignCharacter.name.is_(None))
        ).all()
    }
    return [
        {
            "id": str(character.id),
            "name": character.name,
            "race": race_name,
            "classLabel": _class_label(character),
            "userName": user_name,
            "campaign": campaign_by_character_id.get(character.id),
        }
        for character, user_name, race_name in db.execute(
            select(Character, User.name, BaseRace.name)
            .join(User, User.id == Character.user_id)
            .join(BaseRace, BaseRace.id == Character.race_id)
            .where(Character.master_character_id.is_(None))
            .order_by(Character.name)
        ).all()
    ]


def opponent_choices(db: Session) -> list[dict]:
    """Every NPC and monster, companions left out."""
    return [
        {
            "id": str(character.id),
            "name": character.name,
            "role": character.role,
            "race": race_name,
            "classLabel": _class_label(character),
        }
        for character, race_name in db.execute(
            select(Character, BaseRace.name)
            .join(BaseRace, BaseRace.id == Character.race_id)
            .where(Character.role != "player", Character.master_character_id.is_(None))
            .order_by(Character.name)
        ).all()
    ]
