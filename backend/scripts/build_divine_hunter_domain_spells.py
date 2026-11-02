"""The Göttlicher Jäger's domain spells as `BaseClassSpellGrant` rows
(https://prd.5footstep.de/Ausbauregeln-VI-Klassen/Archetypen/Jäger, Domäne:
"fügt der Jäger die Domänenzauber seiner Domäne der Liste der ihm bekannten
Zauber hinzu; mit der 3. Stufe ... des 1. Grades, mit der 6. Stufe den des 2.
Grades, ..., mit der 18. Stufe den des 6. Grades").

One grant per `divine_hunter_domain` choice and domain grade 1–6, at Jäger
level 3 × grade, with `grade` set: the spell is known at its domain grade,
and most domain spells aren't on the Jäger's list at all. No fetch — both
sources are fixtures already:
- a domain's spells: the "domain_spells" text in
  `fixtures/imported/kleriker_domains_prd_import.json`
  (`import_kleriker.py`);
- a subdomain's: its main domain's, with the "Ersatzdomänenzauber:" line of
  its "Verliehene Fähigkeiten (Unterdomäne der X)" row swapped in
  (`import_kleriker_unterdomaenen.py`; run that one first).

A grade naming several spells (Unterdomäne der Reinheit: "Schutz vor Bösem,
Schutz vor Chaos, ...") grants each. A spell missing from `base_spells.json`
is printed and skipped; its name stays in the domain's text.

The Kleriker's and the Druide's domain spells are a different mechanism (a
bonus prepared slot per grade, roadmap "Domänenzauber (Kleriker)") — not
touched here.

Run with the project venv active (writes fixtures only; seed afterwards):
    cd backend && python scripts/build_divine_hunter_domain_spells.py
    python -m app.seed.spell_seed
"""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent.parent / "app" / "fixtures"
SEED_DIR = FIXTURES / "seed"
DOMAINS_IMPORT = FIXTURES / "imported" / "kleriker_domains_prd_import.json"

ID_NAMESPACE = uuid.UUID("c4e1a7d2-9b3f-4f68-8e05-7a2d6b1c9f43")
JAEGER_ID = "022e365e-1869-506f-8c77-88e85910b35f"
GROUP_KEY = "divine_hunter_domain"
OVERVIEW_PREFIX = "Verliehene Fähigkeiten"
MAX_GRADE = 6
LEVELS_PER_GRADE = 3

# Domain-text spell name -> `base_spells.json` name.
NAME_FIXES = {
    "Blind- oder Taubheit kurieren": "Blind oder Taubheit kurieren",
    "Blind- oder Taubheit verursachen": "Blind oder Taubheit verursachen",
    "Ghulgriff": "Ghulhand",
    "Schwächere-Verwirrung": "Schwächere Verwirrung",
}


def uid(*parts: str) -> str:
    return str(uuid.uuid5(ID_NAMESPACE, "|".join(parts)))


def load(filename: str) -> list[dict]:
    return json.loads((SEED_DIR / filename).read_text(encoding="utf-8"))


def parse_domain_spells(text: str) -> dict[int, list[str]]:
    """"1 – Lange Schritte, 2 – Gegenstand aufspüren,7 – ..." -> grade ->
    spell names. Strips "*" (other rulebooks) and "(nur ...)"-style notes."""
    parts = re.split(r"(?:^|,)\s*(\d)\s*[–-]\s*", text.strip().rstrip("."))
    spells: dict[int, list[str]] = {}
    for grade, names in zip(parts[1::2], parts[2::2]):
        cleaned = [re.sub(r"\s*\([^)]*\)", "", name).strip().rstrip("*.").strip() for name in names.split(",")]
        spells[int(grade)] = [NAME_FIXES.get(name, name) for name in cleaned if name]
    return spells


def main() -> None:
    domain_spells = {d["name"]: parse_domain_spells(d["domain_spells"]) for d in json.loads(DOMAINS_IMPORT.read_text(encoding="utf-8"))}
    spell_ids: dict[str, str] = {}
    for spell in load("base_spells.json"):
        spell_ids.setdefault(spell["name"], spell["id"])

    group_id = next(g["id"] for g in load("base_class_option_groups.json") if g["key"] == GROUP_KEY)
    choices = [c for c in load("base_class_option_choices.json") if c["group_id"] == group_id]
    abilities = {a["id"]: a for a in load("base_class_abilities.json")}
    ability_grants = load("base_class_ability_grants.json")

    def subdomain_spells(choice_id: str) -> dict[int, list[str]]:
        overview = next(
            abilities[g["ability_id"]]
            for g in ability_grants
            if g["option_choice_id"] == choice_id and abilities[g["ability_id"]]["name"].startswith(f"{OVERVIEW_PREFIX} (Unterdomäne")
        )
        line = next(line for line in overview["description"].split("\n") if line.startswith("Ersatzdomänenzauber:"))
        return parse_domain_spells(line.split(":", 1)[1])

    own_choice_ids = {c["id"] for c in choices}
    grants = [g for g in load("base_class_spell_grants.json") if g["option_choice_id"] not in own_choice_ids]
    missing: set[str] = set()
    added = 0
    for choice in choices:
        if choice["name"].startswith("Unterdomäne"):
            # exclusion_keys = [main domain choice name, subdomain name]
            spells = {**domain_spells[choice["exclusion_keys"][0]], **subdomain_spells(choice["id"])}
        else:
            spells = domain_spells[choice["name"]]
        for grade in range(1, MAX_GRADE + 1):
            for name in spells[grade]:
                spell_id = spell_ids.get(name)
                if spell_id is None:
                    missing.add(name)
                    continue
                grants.append(
                    {
                        "id": uid(choice["id"], str(grade), spell_id),
                        "base_class_id": JAEGER_ID,
                        "option_choice_id": choice["id"],
                        "spell_id": spell_id,
                        "level": LEVELS_PER_GRADE * grade,
                        "grade": grade,
                    }
                )
                added += 1

    (SEED_DIR / "base_class_spell_grants.json").write_text(
        json.dumps(grants, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"{len(choices)} domain choices, {added} grants")
    for name in sorted(missing):
        print("not in base_spells.json:", name)


if __name__ == "__main__":
    main()
