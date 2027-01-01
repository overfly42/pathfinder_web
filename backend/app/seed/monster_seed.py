"""Creates the monsters of `backend/app/fixtures/seed/monsters.json`
(`scripts/import_monsters.py`) as characters that belong to no user
(roadmap slice 14 step 5).

Unlike the catalog seeds this only ever *adds* a character: one that
already exists keeps its state and whatever the game master changed; just
its printed stat block is brought up to date, corrections untouched. A
deleted monster comes back with the next run.

Needs the catalog seeds to have run. Run with the project venv active:
    cd backend && python -m app.seed.monster_seed
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    Character,
    CharacterClass,
    CharacterFeat,
    CharacterGear,
    CharacterLevel,
    CharacterSkillRank,
    CharacterStatBlock,
)
from .race_seed import _load


def _create(db: Session, row: dict) -> None:
    class_id = UUID(row["base_class_id"])
    character = Character(
        id=UUID(row["id"]),
        name=row["name"],
        role="monster",
        race_id=UUID(row["race_id"]),
        alignment=row["alignment"],
        damage_taken=0,
        **{f"ability_score_{key.lower()}": score for key, score in row["ability_scores"].items()},
    )
    character.levels = [
        CharacterLevel(level=number, base_class_id=class_id, hit_points=hit_points)
        for number, hit_points in enumerate(row["hit_points"], start=1)
    ]
    last_level = character.levels[-1]
    last_level.skill_ranks = [
        CharacterSkillRank(skill_id=UUID(skill_id), ranks=ranks) for skill_id, ranks in row["skill_ranks"].items()
    ]
    last_level.feats = [CharacterFeat(feat_id=UUID(feat_id)) for feat_id in row["feat_ids"]]
    character.class_memberships = [CharacterClass(base_class_id=class_id, is_favored=False)]
    character.gear = [
        CharacterGear(item_id=UUID(gear["item_id"]), quantity=gear["quantity"], equipped_slot=gear["equipped_slot"])
        for gear in row["gear"]
    ]
    db.add(character)


def seed_monsters(db: Session) -> None:
    for row in _load("monsters.json"):
        character_id = UUID(row["id"])
        if db.get(Character, character_id) is None:
            _create(db, row)
            db.flush()
        block = db.scalar(select(CharacterStatBlock).where(CharacterStatBlock.character_id == character_id))
        if block is None:
            block = CharacterStatBlock(character_id=character_id, corrections={})
            db.add(block)
        for key, value in row["stat_block"].items():
            setattr(block, key, value)
    db.commit()


def main() -> None:
    from ..db import SessionLocal

    db = SessionLocal()
    try:
        seed_monsters(db)
    finally:
        db.close()


if __name__ == "__main__":
    main()
