"""An occurrence of an NPC or monster in a campaign ("Goblin 2", roadmap
slice 14), played as if it were a character of its own."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .db import get_db
from .models import CampaignCharacter, Character

# What an occurrence has for itself (columns and relationships of
# `CampaignCharacter`); everything else is the character's.
_OWN_STATE = frozenset(
    {
        "name",
        "damage_taken",
        "temporary_hit_points",
        "gear",
        "wands",
        "effects",
        "ability_usages",
        "ability_damage",
        "spell_preparations",
        "spell_slot_usages",
    }
)


class Occurrence:
    """Stands in for a `Character` wherever one is read or played (sheet
    calculation, HP, effects, gear, ...): hit points, gear, effects and daily
    usages are the occurrence's own, levels, feats, known spells etc. are the
    character's. `id` is the character's id, `occurrence_id` tells the two
    apart — code creating or querying state rows directly, not through the
    collections, has to pass it on (`Character.occurrence_id` is `None`)."""

    def __init__(self, link: CampaignCharacter) -> None:
        object.__setattr__(self, "link", link)

    @property
    def occurrence_id(self) -> UUID:
        return self.link.id

    def __getattr__(self, name: str) -> Any:
        return getattr(self.link if name in _OWN_STATE else self.link.character, name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name not in _OWN_STATE:
            raise AttributeError(f"'{name}' belongs to the character, an occurrence can't change it")
        setattr(self.link, name, value)


def get_occurrence(occurrence_id: UUID, db: Annotated[Session, Depends(get_db)]) -> Occurrence:
    link = db.get(CampaignCharacter, occurrence_id)
    if link is None or not link.is_occurrence:
        raise HTTPException(status_code=404, detail="Occurrence not found")
    return Occurrence(link)


def _played_character(request: Request, db: Annotated[Session, Depends(get_db)]) -> Character | Occurrence:
    """Whoever the path names: `/api/characters/{character_id}/...` or
    `/api/occurrences/{occurrence_id}/...`."""
    params = request.path_params
    try:
        played_id = UUID(params["occurrence_id"] if "occurrence_id" in params else params["character_id"])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid id") from exc
    if "occurrence_id" in params:
        return get_occurrence(played_id, db)
    character = db.get(Character, played_id)
    if character is None:
        raise HTTPException(status_code=404, detail="Character not found")
    return character


# Annotated as `Character`, which an `Occurrence` stands in for.
PlayedCharacter = Annotated[Character, Depends(_played_character)]


def refresh_played(db: Session, character: Character) -> None:
    """`db.refresh` for whatever `PlayedCharacter` delivered."""
    db.refresh(character.link if isinstance(character, Occurrence) else character)
