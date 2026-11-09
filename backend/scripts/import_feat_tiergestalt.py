"""Add the feats "Schnelle Tiergestalt" (prd page_id 5609) and "Sprechen in
Tiergestalt" (page_id 5601), both Ausbauregeln: Magie, to `base_feats.json`
with their prerequisite rows.

`build_feats_seed.py` left them out (not Grundregelwerk, prerequisite names
no seeded race/class at the time); the bulk PRD import already has them, so
their ids are reused from `imported/talente_prd_import.json`, same reasoning
as `import_feat_tierseele.py`.

Prerequisites:
- "Klassenmerkmal Tiergestalt" is one OR-group over every class ability that
  *is* Tiergestalt (Druide, Sekundärklasse Druide, Bären-/Löwenschamane,
  Wilder Jäger) — each class/archetype seeds its own row, so naming just one
  would lock out the others. Abilities that only modify it ("Tiergestalt:
  +1/3 natürlicher Rüstungsbonus", Mächtige Tiergestalt) are left out.
- "DRU 6+" (Sprechen in Tiergestalt) is one OR-group of two
  `BaseFeatRequiredClassLevel` rows, Druide 6 or Jäger 6: a Wilder Jäger's
  Tiergestalt counts his Jägerstufe as druid level, and for the wild-shape
  feats he counts as a druid (decision 2026-11-09, for Tick). Together with
  the Tiergestalt group this only lets a Wilder Jäger in, not a plain Jäger.
- "ZS 8+" (Schnelle Tiergestalt) has no prerequisite table (no caster-level
  requirement exists in the schema) and stays in `prerequisite_text` only.

Both feats change what the druid can do in wild shape (action to change,
speaking/casting with verbal components) — table-side choices with no sheet
number, so description-only.

Run with the project venv active (this only writes the fixture JSON files,
it doesn't touch the database — run the seed script afterward):
    cd backend && python scripts/import_feat_tiergestalt.py
    python -m app.seed.feat_seed
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

SEED_DIR = Path(__file__).resolve().parent.parent / "app" / "fixtures" / "seed"

ID_NAMESPACE = uuid.UUID("9d2e6b1f-4a8c-4f3e-b7d5-1c6a0e9f2b84")

SCHNELLE_TIERGESTALT_ID = "14fa6f89-e8ea-5038-af4b-384172798f45"
SPRECHEN_IN_TIERGESTALT_ID = "2aec7d24-7075-55fa-bb96-b0a1b21ca3b2"
DRUIDE_CLASS_ID = "2835c712-7129-41fe-a61e-8ef05de2e0cf"
JAEGER_CLASS_ID = "022e365e-1869-506f-8c77-88e85910b35f"

FEATS = [
    {
        "id": SCHNELLE_TIERGESTALT_ID,
        "name": "Schnelle Tiergestalt",
        "description": "Du opferst Macht, um schneller die Gestalt wechseln zu können. Du kannst deine "
        "Tiergestalt mit einer Bewegungsaktion oder einer Schnellen Aktion annehmen. Dir stehen allerdings nur "
        "die Tiergestalten eines zwei Stufen niedrigeren Druiden zu, wenn du eine Bewegungsaktion dafür "
        "aufwendest bzw. eines vier Stufen niedrigeren Druiden bei Einsatz einer Schnellen Aktion.",
        "type": "general",
        "prerequisite_text": "Klassenmerkmal Tiergestalt, ZS 8+.",
    },
    {
        "id": SPRECHEN_IN_TIERGESTALT_ID,
        "name": "Sprechen in Tiergestalt",
        "description": "Du sprichst mit der Zunge der Menschen und Tiere. Wenn du eine Tiergestalt annimmst, in "
        "der du nicht sprechen kannst (bspw. die eines Tieres), kannst du ganz normal in jeder dir bekannten "
        "Sprache sprechen. Dies erlaubt dir, Zauber mit verbalen Komponenten zu wirken, Befehlsworte zu sprechen "
        "und zauberwirkende sowie zauberauslösende Gegenstände zu nutzen. Dies gewährt dir jedoch nicht die "
        "Fähigkeit, Zauber zu wirken, die Gestik erfordern, solange du nicht auch das Talent In Tiergestalt "
        "zaubern besitzt, oder Zauber zu wirken, deren Materialkomponenten mit deiner Gestalt verschmolzen "
        "sind.\n\nWenn du Tiergestalt nutzt, um die Gestalt eines Tieres anzunehmen, kannst du Mit Tieren "
        "sprechen einsetzen, um mit Tieren der Art deiner angenommenen Gestalt zu kommunizieren. Dies ist eine "
        "Zauberähnliche Fähigkeit mit einer Zauberstufe in Höhe deiner Druidenstufe; du kannst sie täglich für "
        "eine Anzahl von Minuten in Höhe deiner Stufe als Druide einsetzen, diese Minuten müssen nicht "
        "aufeinander folgend sein, werden aber in Einheiten von jeweils einer Minute abgerechnet.",
        "type": "general",
        "prerequisite_text": "DRU 6+, Klassenmerkmal Tiergestalt.",
    },
]

TIERGESTALT_ABILITY_IDS = [
    "248a0b40-17ab-5124-a2bc-cf50e76692e1",  # Tiergestalt (Druide)
    "8487d896-d21d-51b6-a3e6-633f93e58ebb",  # Tiergestalt (Sekundärklasse Druide)
    "1efe331d-877b-5f40-b323-a73632e9fadf",  # Tiergestalt (Bärenschamane)
    "2d8f2af4-37e2-561a-b88e-acff4ed052be",  # Tiergestalt (Löwenschamane)
    "f46377fe-1b2a-5ba2-bc92-fa313845b92f",  # Tiergestalt (Wilder Jäger)
]


def uid(*parts: str) -> str:
    return str(uuid.uuid5(ID_NAMESPACE, "|".join(parts)))


def load(filename: str) -> list[dict]:
    return json.loads((SEED_DIR / filename).read_text(encoding="utf-8"))


def save(filename: str, rows: list[dict]) -> None:
    (SEED_DIR / filename).write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    feat_ids = {feat["id"] for feat in FEATS}

    feats = [f for f in load("base_feats.json") if f["id"] not in feat_ids]
    feats.extend(FEATS)
    save("base_feats.json", feats)

    req_abilities = [r for r in load("base_feat_required_class_abilities.json") if r["feat_id"] not in feat_ids]
    for feat_id in feat_ids:
        group_id = uid("group", feat_id, "tiergestalt")
        for ability_id in TIERGESTALT_ABILITY_IDS:
            req_abilities.append(
                {
                    "id": uid("req-class-ability", feat_id, ability_id),
                    "feat_id": feat_id,
                    "group_id": group_id,
                    "ability_id": ability_id,
                }
            )
    save("base_feat_required_class_abilities.json", req_abilities)

    req_levels = [r for r in load("base_feat_required_class_levels.json") if r["feat_id"] not in feat_ids]
    level_group_id = uid("group", SPRECHEN_IN_TIERGESTALT_ID, "druid-level")
    for class_id in (DRUIDE_CLASS_ID, JAEGER_CLASS_ID):
        req_levels.append(
            {
                "id": uid("req-class-level", SPRECHEN_IN_TIERGESTALT_ID, class_id),
                "feat_id": SPRECHEN_IN_TIERGESTALT_ID,
                "group_id": level_group_id,
                "base_class_id": class_id,
                "minimum_level": 6,
            }
        )
    save("base_feat_required_class_levels.json", req_levels)

    print("Added:", ", ".join(feat["name"] for feat in FEATS))


if __name__ == "__main__":
    main()
