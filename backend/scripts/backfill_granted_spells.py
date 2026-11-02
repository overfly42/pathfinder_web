"""Adds the `BaseClassSpellGrant` spells an existing character should already
know but doesn't — `create_character`/`level_up_character` only insert a
grant at the level it's reached, so a grant added to the catalog later (the
Göttlicher Jäger's domain spells, `build_divine_hunter_domain_spells.py`)
never reaches a character past that level.

Walks each character's levels in order and inserts every missing grant on
the `CharacterLevel` where its class level was reached, the same row
`level_up_character` would have put it on (`granted_option_choice_spells`,
which also skips a spell already known). Only inserts, never deletes or
changes a row; idempotent, safe to re-run.

Run with the project venv active, after `./backup_db.sh` and seeding:
    cd backend && python scripts/backfill_granted_spells.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.models import Character  # noqa: E402
from app.rules.spells import granted_option_choice_spells  # noqa: E402


def backfill_granted_spells(db: Session) -> list[tuple[str, str]]:
    """Returns (character name, spell id) per inserted spell."""
    added: list[tuple[str, str]] = []
    for character in db.scalars(select(Character)).all():
        choice_ids_by_root_id: dict = {}
        for option in character.class_options:
            if option.choice_id is not None:
                choice_ids_by_root_id.setdefault(option.base_class_id, set()).add(option.choice_id)
        known = {(entry.base_class_id, entry.spell_id) for level in character.levels for entry in level.spells}
        class_level_by_root_id: dict = {}
        for level in sorted(character.levels, key=lambda row: row.level):
            root_id = level.base_class_id
            class_level = class_level_by_root_id[root_id] = class_level_by_root_id.get(root_id, 0) + 1
            granted = granted_option_choice_spells(
                db, root_id, class_level, choice_ids_by_root_id.get(root_id, set()), known, min_level=class_level
            )
            for spell in granted:
                level.spells.append(spell)
                known.add((root_id, spell.spell_id))
                added.append((character.name, str(spell.spell_id)))
    db.commit()
    return added


def main() -> None:
    from app.db import SessionLocal

    db = SessionLocal()
    try:
        added = backfill_granted_spells(db)
    finally:
        db.close()
    for name, spell_id in added:
        print(f"{name}: {spell_id}")
    print(f"{len(added)} spells added")


if __name__ == "__main__":
    main()
