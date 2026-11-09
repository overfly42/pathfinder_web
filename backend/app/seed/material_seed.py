"""Populates `base_materials` from `backend/app/fixtures/seed/base_materials.json`
(`backend/scripts/import_materialien_prd.py`'s output) — one row per special
material, same convention as `weapon_ability_seed.py`.

Idempotent: each row is upserted by its own `id`, safe to re-run.

Run with the project venv active and the database up:
    cd backend && python -m app.seed.material_seed
"""

import json
from pathlib import Path
from uuid import UUID

from sqlalchemy.orm import Session

from ..models.item import BaseMaterial

SEED_DIR = Path(__file__).resolve().parent.parent / "fixtures" / "seed"


def seed_materials(db: Session) -> None:
    rows = json.loads((SEED_DIR / "base_materials.json").read_text(encoding="utf-8"))
    for row in rows:
        row_id = UUID(row["id"])
        instance = db.get(BaseMaterial, row_id)
        fields = {k: v for k, v in row.items() if k != "id"}
        if instance is None:
            db.add(BaseMaterial(id=row_id, **fields))
        else:
            for key, value in fields.items():
                setattr(instance, key, value)

    db.commit()


def main() -> None:
    from ..db import SessionLocal

    db = SessionLocal()
    try:
        seed_materials(db)
    finally:
        db.close()


if __name__ == "__main__":
    main()
