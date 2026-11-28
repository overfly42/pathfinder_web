"""Form-spell table — roadmap slice 13. Transcribes the PRD texts of the form
spells (`app/fixtures/imported/zauber_prd_details.json`, "Bestiengestalt
I–III") into `base_form_spell_sizes.json` and `base_form_spell_transfers.json`.
Hand-transcribed, not parsed: the texts are short prose with a fixed shape
("Kleines Tier: … Größenbonus von +2 auf deine Geschicklichkeit und einen
natürlichen Rüstungsbonus von +1"), and each later spell "funktioniert wie
… außer", which is spelled out here so every spell lists its full set.

Not transcribed yet (thick pass): Bestiengestalt IV, Elementargestalt,
Pflanzengestalt. Bestiengestalt III's Trampeln and Spinnennetz have no
`BaseRaceAbility` row (no catalog creature has them yet) — added together
with the first creature that does.

The land speed isn't a transfer row: per the Gestaltwechsel rules the base
speed always becomes the form's (`rules/forms.py`).

Run with the project venv active:
    cd backend && python scripts/build_form_spells_seed.py
    python -m app.seed.creature_seed
"""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from import_creatures import ABILITY_IDS  # noqa: E402
from import_creatures import uid as creature_uid  # noqa: E402

SEED_DIR = Path(__file__).resolve().parent.parent / "app" / "fixtures" / "seed"
ID_NAMESPACE = uuid.UUID("9b2d4f6a-1c3e-4a5b-8d7f-2e4c6a8b0d1f")

BESTIENGESTALT_I = "677f1073-fab2-5fb9-a163-646db17ebb2d"
BESTIENGESTALT_II = "1b286d31-f46e-5996-8643-ce6cc7d403fd"
BESTIENGESTALT_III = "e08400c6-b9bc-5955-b1d0-6cc96c75646d"

WASSERSTOSS = creature_uid("ability", "Wasserstoß")
# The monster "(AF)" Wildheit row, not the Halb-Ork racial trait.
WILDHEIT = "13b7f118-400f-5a86-ac43-5bf3eef6d2c0"

TIER = "Tier"
MAGISCHE_BESTIE = "Magische Bestie"

_I_SIZES = [
    (TIER, "Klein", {"GE": 2}, 1),
    (TIER, "Mittelgroß", {"ST": 2}, 2),
]
_II_SIZES = _I_SIZES + [
    (TIER, "Sehr klein", {"GE": 4, "ST": -2}, 1),
    (TIER, "Groß", {"ST": 4, "GE": -2}, 4),
]
_III_SIZES = _II_SIZES + [
    (TIER, "Winzig", {"GE": 6, "ST": -4}, 1),
    (TIER, "Riesig", {"ST": 6, "GE": -4}, 6),
    (MAGISCHE_BESTIE, "Klein", {"GE": 4}, 2),
    (MAGISCHE_BESTIE, "Mittelgroß", {"ST": 4}, 4),
]

# (speed mode, max m, fly maneuverability) / (ability name or id, max m)
SPELLS: dict[str, dict] = {
    BESTIENGESTALT_I: {
        "sizes": _I_SIZES,
        "speeds": [("climb", 9, None), ("fly", 9, "durchschnittlich"), ("swim", 9, None)],
        "abilities": [("Dunkelsicht", 18), ("Dämmersicht", None), ("Geruchssinn", None)],
    },
    BESTIENGESTALT_II: {
        "sizes": _II_SIZES,
        "speeds": [("climb", 18, None), ("fly", 18, "gut"), ("swim", 18, None)],
        "abilities": [
            ("Dunkelsicht", 18),
            ("Dämmersicht", None),
            ("Geruchssinn", None),
            # "Verbessertes Ergreifen" in the spell text is the monster
            # ability "Ergreifen" (Grab).
            ("Ergreifen", None),
            ("Anspringen", None),
            ("Zu-Fall-bringen", None),
        ],
    },
    BESTIENGESTALT_III: {
        "sizes": _III_SIZES,
        "speeds": [("burrow", 9, None), ("climb", 27, None), ("fly", 27, "gut"), ("swim", 27, None)],
        "abilities": [
            ("Blindgespür", 9),
            ("Dunkelsicht", 18),
            ("Dämmersicht", None),
            ("Geruchssinn", None),
            ("Würgen", None),
            (WILDHEIT, None),
            ("Ergreifen", None),
            (WASSERSTOSS, None),
            ("Gift", None),
            ("Anspringen", None),
            ("Krallen", None),
            ("Zu-Fall-bringen", None),
        ],
    },
}


def uid(*parts: str) -> str:
    return str(uuid.uuid5(ID_NAMESPACE, "|".join(parts)))


def main() -> None:
    sizes: list[dict] = []
    transfers: list[dict] = []
    for spell_id, spell in SPELLS.items():
        for creature_type, size, modifiers, natural_armor in spell["sizes"]:
            sizes.append(
                {
                    "id": uid("size", spell_id, creature_type, size),
                    "spell_id": spell_id,
                    "creature_type": creature_type,
                    "size": size,
                    "ability_modifiers": modifiers,
                    "natural_armor": natural_armor,
                }
            )
        for mode, max_m, maneuverability in spell["speeds"]:
            transfers.append(
                {
                    "id": uid("speed", spell_id, mode),
                    "spell_id": spell_id,
                    "speed_mode": mode,
                    "ability_id": None,
                    "max_range_m": max_m,
                    "fly_maneuverability": maneuverability,
                }
            )
        for ability, max_m in spell["abilities"]:
            ability_id = ABILITY_IDS.get(ability, ability)
            transfers.append(
                {
                    "id": uid("ability", spell_id, ability_id),
                    "spell_id": spell_id,
                    "speed_mode": None,
                    "ability_id": ability_id,
                    "max_range_m": max_m,
                    "fly_maneuverability": None,
                }
            )
    for filename, rows in (("base_form_spell_sizes.json", sizes), ("base_form_spell_transfers.json", transfers)):
        (SEED_DIR / filename).write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(sizes)} size rows, {len(transfers)} transfer rows")


if __name__ == "__main__":
    main()
