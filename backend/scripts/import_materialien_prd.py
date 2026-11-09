"""Imports the "Besondere Materialien" (Ausrüstungskompendium, Waffen und
Rüstungen) into `../app/fixtures/seed/base_materials.json`, the catalog
behind `BaseMaterial` (roadmap.md, slice 4 "Besondere Materialien").

From the page: each material's full rule text (`description`) and its price
table rows verbatim (`price_modifiers`, display only — the app doesn't track
gold). Curated by hand from the same text (`CURATED` below), since the page
states it only in prose: which item kinds a material can be made into
(`applies_to`), its narrower PRD restriction (`restriction_note`,
informative, never enforced) and whether it always counts as masterwork.
What a material *does* is code, `app/rules/materials.py`.

The primitive materials (Bronze, Gold, Knochen, Obsidian, Stein) are left
out by decision (2026-11-09): only relevant in campaigns without steel.

Ids are `uuid5` off the material's name, so reruns keep them stable.

Usage:
    python import_materialien_prd.py
"""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

from import_companion_tricks import fetch_text

URL = "https://prd.5footstep.de/Ausr%C3%BCstungskompendium/Waffen-und-R%C3%BCstungen/Besondere-Materialien"
SEED_PATH = Path(__file__).resolve().parent.parent / "app" / "fixtures" / "seed" / "base_materials.json"
NAMESPACE = uuid.UUID("5b8e2f4a-6c1d-4e9b-a7f3-0d2c8e6b4a19")

ARMOR = ["armor_light", "armor_medium", "armor_heavy"]
LEATHER = "Nur Leder-, Fell- oder beschlagene Lederrüstungen."
METAL = "Nur Gegenstände mit Metallteilen."
WOOD = "Nur Gegenstände ganz oder größtenteils aus Holz."

# name -> (applies_to, restriction_note, counts_as_masterwork). Item kinds:
# armor_light/armor_medium/armor_heavy (by `BaseItem.armor_weight_class`),
# shield, weapon, ammunition (`rules/materials.py`'s `item_kind`).
CURATED: dict[str, tuple[list[str], str | None, bool]] = {
    "Aalhaut": (["armor_light", "armor_medium"], LEATHER, True),
    "Adamant": ([*ARMOR, "weapon", "ammunition"], METAL + " Pfeile ja, Kampfstäbe nein.", True),
    "Alchemistensilber": (
        ["weapon", "ammunition"],
        "Nur Stahlwaffen; nicht mit Adamant, Kaltem Eisen oder Mithral.",
        False,
    ),
    "Blutkristall": (["weapon", "ammunition"], "Nur Stich- oder Hiebwaffen ganz oder teilweise aus Metall.", False),
    "Drachenhaut": ([*ARMOR, "shield"], None, True),
    "Eisgeschmiedeter Stahl": ([*ARMOR, "weapon", "ammunition"], None, True),
    "Elysische Bronze": ([*ARMOR, "weapon", "ammunition"], None, False),
    "Engelhaut": (["armor_light", "armor_medium"], LEATHER, True),
    "Feuergeschmiedeter Stahl": ([*ARMOR, "weapon", "ammunition"], None, True),
    "Greifenmähne": (["armor_light"], "Robe, Mantel, Kleidung oder normaler bzw. gesteppter Waffenrock.", False),
    "Grünholz": (["weapon", "shield", "ammunition"], WOOD, True),
    "Kaltes Eisen": (["weapon", "ammunition"], METAL + " Pfeile ja, Kampfstäbe nein.", False),
    "Lebendstahl": ([*ARMOR, "shield", "weapon", "ammunition"], "Kaum Vorteile für Gegenstände nicht hauptsächlich aus Metall.", False),
    "Mithral": ([*ARMOR, "shield", "weapon"], "Nur Gegenstände hauptsächlich aus Metall.", True),
    "Peitschenholz": (["weapon"], "Nur Waffen aus Holz oder mit hölzernem Griff (z. B. Äxte, Speere).", False),
    "Schwarzblattstoff": (
        ["armor_light", "armor_medium"],
        "Nur Leder-, Fell- oder Hautrüstungen; keine Schilde oder Metallrüstungen.",
        True,
    ),
    "Schwarzholz": (["weapon", "shield", "ammunition"], WOOD, True),
    "Trauerwurz": (["weapon"], "Nur Waffen aus Holz oder Nahkampfwaffen mit hölzernem Griff.", False),
    "Viridium": (["weapon", "ammunition"], None, False),
}

# A price table row split over two lines on the page ("Einhand-, Zweihand- oder |",
# "Doppelwaffe |", "+90 GM |"): label lines are joined until a price line.
PRICE_RE = re.compile(r"^[+−-]?\d|^\+")


def parse(lines: list[str]) -> dict[str, dict]:
    start = lines.index("Aalhaut", lines.index("Inhalt") + 20)
    end = lines.index("Primitive Materialien", start)
    body = lines[start:end]
    materials: dict[str, dict] = {}
    current: dict | None = None
    label: list[str] = []
    for line in body:
        if line in CURATED:
            current = materials[line] = {"paragraphs": [], "prices": []}
            label = []
            continue
        assert current is not None
        if not line.endswith("|"):
            current["paragraphs"].append(line)
            continue
        cell = line.rstrip("| ").strip()
        if cell.startswith("Gegenstand ") or cell == "Preismodifikator":
            continue
        if PRICE_RE.match(cell):
            current["prices"].append({"item": " ".join(label), "price": cell})
            label = []
        else:
            label.append(cell)
    return materials


def main() -> None:
    parsed = parse(fetch_text(URL).split("\n"))
    missing = set(CURATED) - set(parsed)
    if missing:
        raise SystemExit(f"Not found on the page: {sorted(missing)}")
    rows = []
    for name, (applies_to, restriction_note, counts_as_masterwork) in CURATED.items():
        rows.append(
            {
                "id": str(uuid.uuid5(NAMESPACE, name)),
                "name": name,
                "applies_to": applies_to,
                "restriction_note": restriction_note,
                "counts_as_masterwork": counts_as_masterwork,
                "price_modifiers": parsed[name]["prices"],
                "description": "\n\n".join(parsed[name]["paragraphs"]),
            }
        )
    SEED_PATH.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(rows)} materials to {SEED_PATH}")


if __name__ == "__main__":
    main()
