"""Monsters as characters (roadmap slice 14 step 5). Fetches PRD
Monsterhandbuch pages, reads the whole statblock of each monster in `WANTED`
and writes `app/fixtures/seed/monsters.json`; it doesn't touch the database.

The statblock gives the printed values, the parts a sheet has no place for
and the ability scores. What a statblock only shows as a result — where the
skill ranks went, which catalog items the gear is — is entered in `WANTED`.
`app/seed/monster_seed.py` then creates the characters, and
`app/stat_blocks.py` compares their sheets with the printed values.

A monster with racial hit dice also needs its creature
(`import_creatures.py`, `PLAYED_AS_MONSTER`) and the creature type's pseudo
class in `base_classes.json` (`creature_type`).

Run with the project venv active:
    cd backend && python scripts/import_monsters.py
    python -m app.seed.monster_seed
"""

from __future__ import annotations

import json
import re
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from app.rules.context import CharacterContext  # noqa: E402
from app.rules.handlers import HANDLERS  # noqa: E402
from app.rules.modifiers import ModifierTarget  # noqa: E402
from import_companion_species import split_top_level  # noqa: E402
from import_companion_tricks import fetch_text  # noqa: E402
from import_creatures import BASE_URL, HEADER_RE, SEED_DIR, SOURCE_LABEL, _after, _line, statblocks, uid  # noqa: E402

# Statblock name -> what the page doesn't say. `race` and `class` are catalog
# names; `gear` maps an item name to (quantity, slot or None).
WANTED: dict[str, dict] = {
    "Goblin": {
        "page": "Goblin",
        "race": "Goblin",
        "class": "Krieger",
        "level": 1,
        "skill_ranks": {"Reiten": 1, "Schwimmen": 1},
        "gear": {
            "Lederrüstung": (1, "ruestung"),
            "Leichter Holzschild": (1, "schild"),
            "Kurzschwert": (1, "hauptwaffe"),
            "Kurzbogen": (1, None),
            "Pfeile (20)": (1, None),
        },
    },
    "Goblinhund": {
        "page": "Goblinhund",
        "race": "Goblinhund",
        "class": "Tier",
        "level": 1,
        "skill_ranks": {"Heimlichkeit": 1},
        "gear": {},
    },
}

ALIGNMENT_CODES = {
    "RG": "LG", "NG": "NG", "CG": "CG", "RN": "LN", "N": "N", "CN": "CN", "RB": "LE", "NB": "NE", "CB": "CE",
}
ABILITIES = ("ST", "GE", "KO", "IN", "WE", "CH")
SPECIAL_RE = re.compile(r"^(.+?) \((AF|ÜF|ZF)\) (.+)$")


def load(filename: str) -> list[dict]:
    return json.loads((SEED_DIR / filename).read_text(encoding="utf-8"))


def _number(pattern: str, line: str) -> int:
    return int(re.search(pattern, line).group(1).replace("–", "-"))


def _skill_values(line: str) -> dict[str, int]:
    """"Heimlichkeit +10, Reiten +10, Volksmodifikatoren Heimlichkeit +4, …"
    -> the totals only."""
    totals = line.split("Volksmodifikator")[0]
    return {name.strip(): int(value) for name, value in re.findall(r"([^,+\-]+?) ([+-]\d+)", totals)}


def _attacks(block: list[str]) -> list[tuple[str, str]]:
    """(name, "+2 (1W6+3)") per attack, critical range and riders left out."""
    result = []
    for prefix in ("Nahkampf", "Fernkampf"):
        for part, _sep in split_top_level(_after(_line(block, prefix), prefix), (", ",)):
            match = re.match(r"^(.+?) ([+-][\d/+-]*)\s*\((\d+W\d+(?:[+-]\d+)?)", part)
            if match is None:
                raise ValueError(f"unreadable attack {part!r}")
            name, bonus, damage = match.groups()
            result.append((name, f"{bonus} ({damage})"))
    return result


def printed_values(block: list[str], skill_ids: dict[str, str]) -> list[dict]:
    ini, ac, saves = _line(block, "INI"), _line(block, "RK "), _line(block, "REF")
    scores, bab = _line(block, "ST "), _line(block, "GAB")
    rows: list[tuple[str, str, int | str]] = [
        ("initiative", "Initiative", _number(r"INI ([+-]\d+)", ini)),
        ("ac", "RK", _number(r"RK (\d+)", ac)),
        ("touch", "Berührung", _number(r"Berührung (\d+)", ac)),
        ("flatFooted", "Auf dem falschen Fuß", _number(r"falschen Fuß (\d+)", ac)),
        ("hp", "TP", _number(r"TP (\d+)", _line(block, "TP "))),
        ("ref", "Reflex", _number(r"REF ([+-]\d+)", saves)),
        ("will", "Willen", _number(r"WIL ([+-]\d+)", saves)),
        ("fort", "Zähigkeit", _number(r"ZÄH ([+-]\d+)", saves)),
        ("speed", "Bewegungsrate", re.search(r"Bewegungsrate ([\d,]+ m)", _line(block, "Bewegungsrate")).group(1)),
        *((f"attack:{name}", name, value) for name, value in _attacks(block)),
        *((key, key, _number(rf"{key} (\d+)", scores)) for key in ABILITIES),
        ("bab", "GAB", _number(r"GAB ([+-]\d+)", bab)),
        ("cmb", "KMB", _number(r"KMB ([+-]\d+)", bab)),
        ("cmd", "KMV", _number(r"KMV (\d+)", bab)),
    ]
    skills = _skill_values(_after(_line(block, "Fertigkeiten"), "Fertigkeiten"))
    skills.setdefault("Wahrnehmung", _number(r"Wahrnehmung ([+-]\d+)", ini))
    rows += [(f"skill:{skill_ids[name]}", name, value) for name, value in skills.items()]
    return [{"key": key, "label": label, "value": value} for key, label, value in rows]


def block_text(block: list[str]) -> str:
    """The statblock without the prose after it: up to "Schätze", plus the
    special ability entries."""
    end = next(i for i, line in enumerate(block) if line.startswith("Schätze"))
    extra = [line for line in block[end + 1 :] if line == "BESONDERE FÄHIGKEITEN" or SPECIAL_RE.match(line)]
    # A stray Markdown marker on the page ("*Immunitäten** Krankheiten").
    return "\n".join(block[: end + 1] + extra).replace("*", "")


def _immunities(block: list[str]) -> list[str]:
    """The sheet has no immunities, so they are listed as text."""
    lines = [line.replace("*", "") for line in block]
    return [match.group(1) for match in (re.match(r"^Immunität(?:en)? (.+)$", line) for line in lines) if match]


def _race_score_mods(race_id: str) -> dict[str, int]:
    mods: dict[str, int] = {}
    for grant in load("race_ability_grants.json"):
        if grant["race_id"] != race_id or grant["is_alternate"]:
            continue
        handler = next((h for key, h in HANDLERS.items() if str(key) == grant["ability_id"]), None)
        for modifier in handler(CharacterContext()) if handler else []:
            if modifier.target == ModifierTarget.SCORE:
                mods[modifier.target_id] = mods.get(modifier.target_id, 0) + modifier.value
    return mods


def _hit_points_per_level(die: int, level: int) -> list[int]:
    """Average rolls, rounded down in total ("2W10" = 11): 5, 6, 5, …"""
    totals = [n * (die + 1) // 2 for n in range(level + 1)]
    return [after - before for before, after in zip(totals, totals[1:])]


def build(name: str, config: dict) -> dict:
    def only(filename: str, wanted: str) -> dict:
        rows = [row for row in load(filename) if row["name"] == wanted]
        if filename == "base_races.json":
            rows = [row for row in rows if row.get("companion_kind") in (None, "creature")]
        if len(rows) != 1:
            raise ValueError(f"{name}: {len(rows)} rows named {wanted!r} in {filename}")
        return rows[0]

    url = BASE_URL + urllib.parse.quote(config["page"])
    blocks = {HEADER_RE.match(block[0]).group("name"): block for block in statblocks(fetch_text(url))}
    block = blocks[name]
    skill_ids = {row["name"]: row["id"] for row in load("base_skills.json")}
    printed = printed_values(block, skill_ids)
    race, base_class = only("base_races.json", config["race"]), only("base_classes.json", config["class"])
    mods = _race_score_mods(race["id"])
    type_line = next(line for line in block if re.match(r"^(RG|NG|CG|RN|N|CN|RB|NB|CB) ", line))
    feats = [part for part, _sep in split_top_level(_after(_line(block, "Talente"), "Talente"), (", ",))]
    return {
        "id": uid("monster", name),
        "name": name,
        "race_id": race["id"],
        "base_class_id": base_class["id"],
        "alignment": ALIGNMENT_CODES[type_line.split(" ")[0]],
        "ability_scores": {row["key"]: row["value"] - mods.get(row["key"], 0) for row in printed if row["key"] in ABILITIES},
        "hit_points": _hit_points_per_level(base_class["hit_dice"], config["level"]),
        "skill_ranks": {skill_ids[skill]: ranks for skill, ranks in config["skill_ranks"].items()},
        "feat_ids": [only("base_feats.json", feat)["id"] for feat in feats],
        "gear": [
            {"item_id": only("base_items.json", item)["id"], "quantity": quantity, "equipped_slot": slot}
            for item, (quantity, slot) in config["gear"].items()
        ],
        "stat_block": {
            "challenge_rating": block[0].split(" HG ")[1],
            "experience": int(_line(block, "EP ").removeprefix("EP ").replace(".", "")),
            "environment": _after(_line(block, "Umgebung"), "Umgebung") or None,
            "organization": _after(_line(block, "Organisation"), "Organisation") or None,
            "treasure": _after(_line(block, "Schätze"), "Schätze") or None,
            "special_abilities": [
                *({"name": "Immunitäten", "text": text} for text in _immunities(block)),
                *(
                    {"name": f"{match.group(1)} ({match.group(2)})", "text": match.group(3)}
                    for match in filter(None, map(SPECIAL_RE.match, block))
                ),
            ],
            "printed": printed,
            "text": block_text(block),
            "source": SOURCE_LABEL,
            "prd_url": url,
        },
    }


def main() -> None:
    monsters = [build(name, config) for name, config in WANTED.items()]
    (SEED_DIR / "monsters.json").write_text(json.dumps(monsters, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(monsters)} monsters")


if __name__ == "__main__":
    main()
