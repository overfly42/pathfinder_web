"""Creature catalog — roadmap slice 13 (Kreaturen-Katalog & Verwandlung).
Fetches PRD Monsterhandbuch pages, parses the statblocks named in `WANTED`
and writes the seed fixtures; it doesn't touch the database.

A new creature is a new `WANTED` entry (page + statblock name), not a new
script shape. Thin pass (2026-11-28): the animals Tick (Wilder Jäger 9,
up to Bestiengestalt III) actually takes at the table.

Writes:
- `base_creatures.json` — one row per statblock (type, size, speeds,
  natural attacks, natural armor, ability scores, source).
- `base_creature_abilities.json` — senses, special attacks/defenses and
  movement abilities as `BaseRaceAbility` links (the rows the companion
  species already use, matched by `ABILITY_IDS`), with `range_m`
  (Blindgespür 9 m, Wasserstoß 60 m) and `detail` (Gift's parameters,
  Krallen's attacks).
- New `BaseRaceAbility` rows into `base_race_abilities.json` for abilities
  no companion species had yet (Wasserstoß, Tintenwolke, Scharfe Sinne),
  with the statblock's own "(AF)" text.

Run with the project venv active:
    cd backend && python scripts/import_creatures.py
    python -m app.seed.race_seed && python -m app.seed.creature_seed
"""

from __future__ import annotations

import json
import re
import sys
import urllib.parse
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from import_companion_species import split_top_level  # noqa: E402
from import_companion_tricks import fetch_text  # noqa: E402

SEED_DIR = Path(__file__).resolve().parent.parent / "app" / "fixtures" / "seed"
ID_NAMESPACE = uuid.UUID("3e8b1c4d-6f2a-4b9e-8d7c-5a1f0e2d3c4b")
BASE_URL = "https://prd.5footstep.de/Monsterhandbuch/"
SOURCE_LABEL = "Monsterhandbuch"

# page -> statblock names to take from it.
WANTED: dict[str, list[str]] = {
    "Adler": ["Adler"],
    "Hai": ["Hai"],
    "Oktopus": ["Oktopus", "Riesenoktopus"],
    "Bär": ["Grizzlybär", "Schreckensbär"],
    "Katze": ["Gepard", "Leopard"],
    "Vertraute": ["Katze"],
    "Goblinhund": ["Goblinhund"],
}
# Statblocks that are also played as monsters: they get a `base_races` row
# (`companion_kind` "creature"), which their `Character` uses as its race.
# The characters themselves come from `import_monsters.py`.
PLAYED_AS_MONSTER = {"Goblinhund"}

SIZES = {
    "mini": "Mini",
    "winzig": "Winzig",
    "sehr klein": "Sehr klein",
    "klein": "Klein",
    "mittelgroß": "Mittelgroß",
    "groß": "Groß",
    "riesig": "Riesig",
    "gigantisch": "Gigantisch",
    "kolossal": "Kolossal",
}
CREATURE_TYPES = {"tier": "Tier", "magische bestie": "Magische Bestie"}
SPEED_KEYS = {"Klettern": "climb", "Kletterm": "climb", "Schwimmen": "swim", "Fliegen": "fly", "Graben": "burrow"}

# Natural attack -> (damage type, secondary by nature), Monsterhandbuch
# table "Natürliche Angriffe nach Größe". "Krallen" as an attack name is the
# bird's talons (primary), not the special attack Krallen (rake).
ATTACK_KINDS: dict[str, tuple[str, bool]] = {
    "Biss": ("H/S/W", False),
    "Klaue": ("H/W", False),
    "Klauen": ("H/W", False),
    "Krallen": ("H", False),
    "Tentakel": ("W", True),
}

# Ability name in a statblock -> `base_race_abilities.json` id. Geruchssinn
# is the companion species' "(AF)" row, not the Katzenvolk racial trait.
ABILITY_IDS: dict[str, str] = {
    "Dämmersicht": "753a04ab-cabf-4bcc-9377-f5da1d737ac5",
    "Dunkelsicht": "6670c6fd-ac89-468b-8072-3f6c68d43a35",
    "Geruchssinn": "f5a4bb9b-3c0f-50e5-984d-10e627305523",
    "Blindgespür": "09feaa92-55ea-5410-9dec-ecad49836e39",
    "Anspringen": "e50e52dd-25dc-58e5-90c5-c4a93ff6aa31",
    "Ergreifen": "889478d8-5cd9-531d-a35e-a9b44cbdf0e0",
    "Krallen": "f3418ac2-3ea2-5265-8aa7-789e9422b0d6",
    "Gift": "f60dc1fc-f907-5cfd-ab7f-0be396776e17",
    "Würgen": "a804e755-4a6b-51dd-a3b7-0ebd47365942",
    "Zu-Fall-bringen": "1d5251e7-0541-5819-9741-d44249732ce5",
    "Sprinten": "21b5e06b-3e3f-5296-92c0-25d58aedfeb6",
}
# Abilities no companion species had: new `BaseRaceAbility` rows, text from
# the statblock's "BESONDERE FÄHIGKEITEN" entry.
NEW_ABILITIES = ("Wasserstoß", "Tintenwolke", "Scharfe Sinne", "Allergische Reaktion")
# Statblock entries deliberately not linked (not part of any form spell's
# list, no catalog row): Verschlingen, Entrinnen of magical beasts.
IGNORED_ABILITIES = {"Entrinnen", "Verschlingen"}

HEADER_RE = re.compile(r"^(?P<name>.+?)(?: \((?P<alias>[^)]+)\))? HG [\d/]+$")
TYPE_RE = re.compile(r"^[NLC][GNB]? (?P<size>.+?) (?P<type>Tier|magische Bestie)(?: \(.+\))?$", re.IGNORECASE)
ATTACK_RE = re.compile(r"^(?:(\d+) )?(\S+) [+-]\d+\s*\((.*)\)$")
DICE_RE = re.compile(r"^(\d+[Ww]\d+)(?:[+\-–]\d+)?(?:/[\d–-]+)?(?: plus (.+))?$")


def uid(*parts: str) -> str:
    return str(uuid.uuid5(ID_NAMESPACE, "|".join(parts)))


def load(filename: str) -> list[dict]:
    return json.loads((SEED_DIR / filename).read_text(encoding="utf-8"))


def save(filename: str, rows: list[dict]) -> None:
    (SEED_DIR / filename).write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def meters(text: str) -> float | int:
    value = float(text.replace(",", "."))
    return int(value) if value.is_integer() else value


def statblocks(text: str) -> list[list[str]]:
    lines = text.split("\n")
    starts = [i for i, line in enumerate(lines) if HEADER_RE.match(line)]
    return [lines[start : starts[n + 1] if n + 1 < len(starts) else len(lines)] for n, start in enumerate(starts)]


def _line(block: list[str], prefix: str) -> str:
    return next((line for line in block if line.startswith(prefix)), "")


def _after(line: str, prefix: str) -> str:
    return line.removeprefix(prefix).strip()


def _size_word(word: str) -> str:
    """"Großes"/"Große"/"Sehr kleines" -> the size category."""
    return SIZES[re.sub(r"(es|e)$", "", word.lower())]


def parse_block(block: list[str]) -> dict:
    header = HEADER_RE.match(block[0])
    name = header.group("name")
    type_match = next(m for m in (TYPE_RE.match(line) for line in block) if m)
    abilities: dict[str, tuple[float | int | None, str | None]] = {}

    senses = _line(block, "INI").split("Sinne", 1)[1].split(";")[0]
    for part, _sep in split_top_level(senses.strip(), (", ",)):
        match = re.match(r"^(.+?)(?: ([\d,]+) m)?$", part)
        abilities[match.group(1)] = (meters(match.group(2)) if match.group(2) else None, None)

    speeds: dict[str, float | int] = {}
    fly_maneuverability = None
    movement, _, extra = _after(_line(block, "Bewegungsrate"), "Bewegungsrate").partition(";")
    for part in re.split(r",\s+(?=\D)", movement.strip()):
        match = re.match(r"^(?:(\S+) )?([\d,]+) m(?: \((\w+)\))?$", part.strip())
        mode, value, maneuverability = match.groups()
        if mode in NEW_ABILITIES or mode in ABILITY_IDS:  # Wasserstoß 60 m
            abilities[mode] = (meters(value), None)
            continue
        key = SPEED_KEYS[mode] if mode else "land"
        speeds[key] = meters(value)
        if key == "fly":
            fly_maneuverability = maneuverability
    for part in filter(None, (p.strip() for p in extra.split(","))):
        abilities[part] = (None, None)

    attacks = []
    for part, _sep in split_top_level(_after(_line(block, "Nahkampf"), "Nahkampf"), (", ",)):
        count, attack_name, inner = ATTACK_RE.match(part).groups()
        dice_match = DICE_RE.match(inner.strip())
        rider = dice_match.group(2) if dice_match else inner.strip()
        damage_type, secondary = ATTACK_KINDS[attack_name]
        attacks.append(
            {
                "name": attack_name,
                "count": int(count or 1),
                "dice": dice_match.group(1).upper() if dice_match else None,
                "damage_type": damage_type if dice_match else None,
                "secondary": secondary,
                "note": rider,
                "alternative": False,
            }
        )
        if rider:
            # "plus allergische Reaktion" — the ability is capitalized.
            abilities.setdefault(rider[0].upper() + rider[1:], (None, None))

    for prefix in ("Besondere Angriffe", "Verteidigungsfähigkeiten"):
        for part, _sep in split_top_level(_after(_line(block, prefix), prefix), (", ",)):
            match = re.match(r"^(.+?)\s*(?:\((.*)\))?$", part)
            if match:
                abilities[match.group(1)] = (None, match.group(2))

    for line in block:
        poison = re.match(r"^Gift \(AF\) (.+)$", line)
        if poison:
            abilities["Gift"] = (None, poison.group(1))

    armor = re.search(r"\+(\d+) natürlich", _line(block, "RK "))
    return {
        "name": name,
        "creature_type": CREATURE_TYPES[type_match.group("type").lower()],
        "size": _size_word(type_match.group("size")),
        "speeds": speeds,
        "fly_maneuverability": fly_maneuverability,
        "natural_attacks": attacks,
        "natural_armor": int(armor.group(1)) if armor else 0,
        "ability_scores": {k: int(v) for k, v in re.findall(r"(ST|GE|KO|IN|WE|CH) (\d+)", _line(block, "ST "))},
        "abilities": {k: v for k, v in abilities.items() if k not in IGNORED_ABILITIES},
    }


def ability_texts(text: str) -> dict[str, str]:
    """"<Name> (AF) <text>" entries, first occurrence per name (case-
    insensitive: the PRD has "tinte nwolke")."""
    texts: dict[str, str] = {}
    for line in text.split("\n"):
        match = re.match(r"^(.+?) \(AF\) (.+)$", line)
        if match:
            key = re.sub(r"\s+", "", match.group(1)).lower()
            texts.setdefault(key, f"(AF) {match.group(2)}")
    return texts


def main() -> None:
    race_abilities = load("base_race_abilities.json")
    ability_ids = dict(ABILITY_IDS)
    for name in NEW_ABILITIES:
        ability_ids[name] = uid("ability", name)

    creatures: list[dict] = []
    links: list[dict] = []
    new_ability_texts: dict[str, str] = {}
    for page, names in WANTED.items():
        url = BASE_URL + urllib.parse.quote(page)
        text = fetch_text(url)
        texts = ability_texts(text)
        blocks = {HEADER_RE.match(block[0]).group("name"): block for block in statblocks(text)}
        parsed = {name: parse_block(blocks[name]) for name in names}
        for name in names:
            block = parsed[name]
            creature_id = uid("creature", name)
            creatures.append(
                {
                    "id": creature_id,
                    **{k: v for k, v in block.items() if k != "abilities"},
                    "source": SOURCE_LABEL,
                    "prd_url": url,
                    **({"race_id": uid("race", name)} if name in PLAYED_AS_MONSTER else {}),
                }
            )
            for ability, (range_m, detail) in block["abilities"].items():
                if ability not in ability_ids:
                    raise ValueError(f"{name}: unmapped ability {ability!r}")
                if ability in NEW_ABILITIES:
                    new_ability_texts.setdefault(ability, texts[re.sub(r"\s+", "", ability).lower()])
                links.append(
                    {
                        "id": uid("creature-ability", name, ability),
                        "creature_id": creature_id,
                        "ability_id": ability_ids[ability],
                        "range_m": range_m,
                        "detail": detail,
                    }
                )

    monster_races = [
        {
            "id": uid("race", creature["name"]),
            "code": f"creature-{creature['name'].lower()}",
            "name": creature["name"],
            "short_description": f"{creature['creature_type']} ({SOURCE_LABEL})",
            "companion_kind": "creature",
            "creature_type": creature["creature_type"],
            "source": SOURCE_LABEL,
        }
        for creature in creatures
        if creature["name"] in PLAYED_AS_MONSTER
    ]
    monster_race_ids = {race["id"] for race in monster_races}
    races = [race for race in load("base_races.json") if race["id"] not in monster_race_ids]

    existing = {row["id"] for row in race_abilities}
    for name, description in new_ability_texts.items():
        row = {"id": ability_ids[name], "name": name, "description": description}
        if row["id"] in existing:
            race_abilities = [row if r["id"] == row["id"] else r for r in race_abilities]
        else:
            race_abilities.append(row)

    save("base_race_abilities.json", race_abilities)
    save("base_races.json", races + monster_races)
    save("base_creatures.json", creatures)
    save("base_creature_abilities.json", links)
    print(f"{len(creatures)} creatures, {len(links)} ability links, {len(new_ability_texts)} new abilities")


if __name__ == "__main__":
    main()
