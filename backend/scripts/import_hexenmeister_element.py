"""Seed the element pick of the Hexenmeister's Elementare Blutlinie: "Auf der
1. Stufe muss der Hexenmeister eines der vier Elemente (Feuer, Erde, Wasser
oder Luft) auswählen [...]; diese Wahl ist endgültig."
(https://prd.5footstep.de/Grundregelwerk/Klassen/Hexenmeister)

Composition only — each choice grants a small marker ability ("Element:
Feuer") that `rules/classes/hexenmeister.py` reads to resolve the bloodline's
powers. No schema change: it's an ordinary one-time option group whose
choices carry `requires_choice_id`, so the wizards only show it once the
bloodline is picked (same as the Druide's Naturdomäne).

Two groups, not one: a choice can name only one prerequisite, and the
Urzeitliche Blutlinie (a variant of the Elementare one that keeps its
Elementarstrahl/-resistenz/-bewegung/-körper) needs the same pick. Both
grant the same four markers. The Sekundärklasse track grants them at 3rd
level, together with Elementarstrahl.

Run with the project venv active (writes the fixture JSON files only):
    cd backend && python scripts/import_hexenmeister_element.py
    python -m app.seed.class_option_seed
    python -m app.seed.class_ability_seed
    python -m app.seed.secondary_class_seed
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

SEED_DIR = Path(__file__).resolve().parent.parent / "app" / "fixtures" / "seed"
ID_NAMESPACE = uuid.UUID("0c1d6f0e-7f4e-4d0b-8a52-6c2f9b7e3d41")

HEXENMEISTER_ID = "ceb02ad1-268c-4a1c-a7c9-ea8a1cbbe67e"

# option group key -> the bloodline choice it depends on
GROUPS = {
    "bloodline_element": "3aeaec6d-0ab8-4222-ad99-5a61dd98ce47",  # Elementare Blutlinie
    "bloodline_element_primal": "0ff7a434-282c-5824-8ef5-bb834cb80e0b",  # Urzeitliche Blutlinie
}

# element -> (marker ability id, hand-frozen: `rules/classes/hexenmeister.py`'s
# constants; energy type; Elementarbewegung) — the bloodline's own table.
ELEMENTS = {
    "Luft": ("c2a0b1d4-52c7-4f0e-9a43-1f6f0f3f7a01", "Elektrizität", "Fliegen 18 m (gut)"),
    "Erde": ("c2a0b1d4-52c7-4f0e-9a43-1f6f0f3f7a02", "Säure", "Graben 9 m"),
    "Feuer": ("c2a0b1d4-52c7-4f0e-9a43-1f6f0f3f7a03", "Feuer", "+9 m Grundbewegungsrate"),
    "Wasser": ("c2a0b1d4-52c7-4f0e-9a43-1f6f0f3f7a04", "Kälte", "Schwimmen 18 m"),
}


def uid(*parts: str) -> str:
    return str(uuid.uuid5(ID_NAMESPACE, "|".join(parts)))


def upsert(filename: str, rows: list[dict]) -> None:
    path = SEED_DIR / filename
    own = {row["id"] for row in rows}
    kept = [row for row in json.loads(path.read_text(encoding="utf-8")) if row["id"] not in own]
    path.write_text(json.dumps(kept + rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    groups, choices, grants, secondary_grants = [], [], [], []
    for key, bloodline_choice_id in GROUPS.items():
        group_id = uid("group", key)
        groups.append(
            {
                "id": group_id,
                "base_class_id": HEXENMEISTER_ID,
                "key": key,
                "label": "Element der Blutlinie",
                "max_choices": 1,
                "is_secondary_class_initial_pick": True,
            }
        )
        for element, (ability_id, _energy, _movement) in ELEMENTS.items():
            choice_id = uid("choice", key, element)
            choices.append(
                {
                    "id": choice_id,
                    "group_id": group_id,
                    "name": element,
                    "min_level": None,
                    "requires_choice_id": bloodline_choice_id,
                    "race_id": None,
                }
            )
            grants.append(
                {
                    "id": uid("grant", key, element),
                    "base_class_id": HEXENMEISTER_ID,
                    "ability_id": ability_id,
                    "option_choice_id": choice_id,
                    "level": 1,
                }
            )
            secondary_grants.append(
                {
                    "id": uid("secondary-grant", key, element),
                    "secondary_base_class_id": HEXENMEISTER_ID,
                    "character_level": 3,
                    "ability_id": ability_id,
                    "effective_level_offset": 0,
                    "effective_level_divisor": 1,
                    "effective_level_minimum": None,
                    "option_group_key": key,
                    "option_choice_id": choice_id,
                }
            )
    abilities = [
        {
            "id": ability_id,
            "name": f"Element: {element}",
            "description": f"Das Element, von dem die Kräfte der Blutlinie abstammen. Energieart: {energy}. "
            f"Elementarbewegung (ab der 15. Stufe): {movement}. Diese Wahl ist endgültig.",
        }
        for element, (ability_id, energy, movement) in ELEMENTS.items()
    ]
    upsert("base_class_option_groups.json", groups)
    upsert("base_class_option_choices.json", choices)
    upsert("base_class_abilities.json", abilities)
    upsert("base_class_ability_grants.json", grants)
    upsert("base_secondary_class_ability_grants.json", secondary_grants)
    print(f"{len(groups)} groups, {len(choices)} choices, {len(abilities)} element abilities")


if __name__ == "__main__":
    main()
