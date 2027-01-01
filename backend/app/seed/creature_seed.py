"""Populates the creature catalog and the form-spell table (roadmap slice 13):
`base_creatures`, `base_creature_abilities`, `base_form_spell_sizes` and
`base_form_spell_transfers` from `fixtures/seed/` (built by
`scripts/import_creatures.py` and `scripts/build_form_spells_seed.py`).
Needs race abilities and spells seeded first.

Idempotent: each row is upserted by its own `id`, safe to re-run.

Run with the project venv active and the database up:
    cd backend && python -m app.seed.creature_seed
"""

from uuid import UUID

from sqlalchemy.orm import Session

from ..models.creature import BaseCreature, BaseCreatureAbility, BaseFormSpellSize, BaseFormSpellTransfer
from .race_seed import _load, _upsert


def _ids(row: dict, *columns: str) -> dict:
    return {**row, **{c: UUID(row[c]) for c in columns if row.get(c) is not None}}


def seed_creatures(db: Session) -> None:
    for row in _load("base_creatures.json"):
        _upsert(db, BaseCreature, _ids(row, "race_id"))
    db.flush()
    for row in _load("base_creature_abilities.json"):
        _upsert(db, BaseCreatureAbility, _ids(row, "creature_id", "ability_id"))
    for row in _load("base_form_spell_sizes.json"):
        _upsert(db, BaseFormSpellSize, _ids(row, "spell_id"))
    for row in _load("base_form_spell_transfers.json"):
        _upsert(db, BaseFormSpellTransfer, _ids(row, "spell_id", "ability_id"))
    db.commit()


def main() -> None:
    from ..db import SessionLocal

    db = SessionLocal()
    try:
        seed_creatures(db)
    finally:
        db.close()


if __name__ == "__main__":
    main()
