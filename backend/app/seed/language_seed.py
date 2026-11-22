"""Populates the language catalog (roadmap slice 12): `base_languages`,
`base_race_languages`, `base_race_ability_languages` and
`base_class_ability_languages` from `fixtures/seed/` (built by
`scripts/build_languages_seed.py`; admin-added languages are written to
`base_languages.json` directly). Needs races, race abilities and class
abilities seeded first.

Idempotent: each row is upserted by its own `id`, safe to re-run.

Run with the project venv active and the database up:
    cd backend && python -m app.seed.language_seed
"""

from uuid import UUID

from sqlalchemy.orm import Session

from ..models.language import BaseClassAbilityLanguage, BaseLanguage, BaseRaceAbilityLanguage, BaseRaceLanguage
from .race_seed import _load, _upsert

_LINK_TABLES = (
    ("base_race_languages.json", BaseRaceLanguage, "race_id"),
    ("base_race_ability_languages.json", BaseRaceAbilityLanguage, "ability_id"),
    ("base_class_ability_languages.json", BaseClassAbilityLanguage, "ability_id"),
)


def seed_languages(db: Session) -> None:
    for row in _load("base_languages.json"):
        _upsert(db, BaseLanguage, row)
    db.flush()

    for filename, model, owner_column in _LINK_TABLES:
        for row in _load(filename):
            _upsert(
                db,
                model,
                {**row, owner_column: UUID(row[owner_column]), "language_id": UUID(row["language_id"])},
            )
    db.commit()


def main() -> None:
    from ..db import SessionLocal

    db = SessionLocal()
    try:
        seed_languages(db)
    finally:
        db.close()


if __name__ == "__main__":
    main()
