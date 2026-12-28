"""Builds the language catalog seed files (roadmap slice 12) from data
transcribed from the PRD on 2026-11-22:

- language list: https://prd.5footstep.de/Grundregelwerk/Fertigkeiten/Sprachenkunde
  ("Sprachen lernen"), plus Felin from the Katzenvolk entry;
- race "Sprachen:" lines: https://prd.5footstep.de/Grundregelwerk/Voelker and
  .../AusbauregelnIIIVoelker/UngewoehnlicheVoelker/{Orks,Aasimare,Katzenvolk};
- alternate racial traits and class abilities that add/offer/remove a
  language, matched by the existing catalog ids.

The data is small and hand-checked, so it lives here instead of being
scraped (the race pages are prose). Names follow the Sprachenkunde list
("Gnoll", not the "Gnollisch" some race texts use). Ids are uuid5 over
stable keys, so reruns produce identical files; a language added later via
the admin page lands directly in `base_languages.json` and is kept as-is
(this script only rewrites rows it owns, matched by id).

Run from `backend/`:
    python scripts/build_languages_seed.py
"""

import json
import uuid
from pathlib import Path

SEED_DIR = Path(__file__).resolve().parent.parent / "app" / "fixtures" / "seed"
NAMESPACE = uuid.UUID("0c6f7a5e-2d41-4b8f-9e3a-6c1d5b7f8a20")

GRW = "Grundregelwerk"
APR3 = "Ausbauregeln III: Völker"

# name -> (is_secret, source)
LANGUAGES: dict[str, tuple[bool, str]] = {
    "Abyssisch": (False, GRW),
    "Aklo": (False, GRW),
    "Aqual": (False, GRW),
    "Aural": (False, GRW),
    "Celestisch": (False, GRW),
    "Drakonisch": (False, GRW),
    "Druidisch": (True, GRW),
    "Elfisch": (False, GRW),
    "Finsterländisch": (False, GRW),
    "Gemeinsprache": (False, GRW),
    "Gnoll": (False, GRW),
    "Gnomisch": (False, GRW),
    "Goblinisch": (False, GRW),
    "Halblingisch": (False, GRW),
    "Ignal": (False, GRW),
    "Infernalisch": (False, GRW),
    "Orkisch": (False, GRW),
    "Riesisch": (False, GRW),
    "Sylvanisch": (False, GRW),
    "Terral": (False, GRW),
    "Zwergisch": (False, GRW),
    "Felin": (False, APR3),
}

RACE_IDS = {
    "Gnom": "4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b00",
    "Mensch": "c3bdea88-535d-41d7-8b0e-32be4ffb2166",
    "Halbling": "30f7fc31-3ea1-43a2-b161-f745e71ff563",
    "Halb-Ork": "88d38c58-be34-42e6-b4a5-08704bc97cb8",
    "Elf": "45790090-5c8f-494e-aefc-b1d3963c169f",
    "Ork": "3d007d77-60e2-4f01-b682-8a3a129a49da",
    "Katzenvolk": "b7af198e-2839-44d3-a7fd-b800759ede9c",
    "Aasimar": "c8c2eba3-43f6-4bf8-9dd6-0a531d6f66ec",
}

# race -> (standard languages, bonus-language options); Mensch picks from any
# non-secret language (`any_bonus_language` on base_races.json).
RACE_LANGUAGES: dict[str, tuple[list[str], list[str]]] = {
    "Mensch": (["Gemeinsprache"], []),
    "Gnom": (
        ["Gemeinsprache", "Gnomisch", "Sylvanisch"],
        ["Drakonisch", "Elfisch", "Goblinisch", "Orkisch", "Riesisch", "Zwergisch"],
    ),
    "Halbling": (["Gemeinsprache", "Halblingisch"], ["Elfisch", "Gnomisch", "Goblinisch", "Zwergisch"]),
    "Halb-Ork": (["Gemeinsprache", "Orkisch"], ["Drakonisch", "Riesisch", "Gnoll", "Goblinisch", "Abyssisch"]),
    "Elf": (
        ["Gemeinsprache", "Elfisch"],
        ["Celestisch", "Drakonisch", "Gnoll", "Gnomisch", "Goblinisch", "Orkisch", "Sylvanisch"],
    ),
    "Ork": (["Gemeinsprache", "Orkisch"], ["Finsterländisch", "Gnoll", "Goblinisch", "Riesisch", "Zwergisch"]),
    "Katzenvolk": (
        ["Felin", "Gemeinsprache"],
        ["Elfisch", "Gnoll", "Gnomisch", "Halblingisch", "Orkisch", "Sylvanisch"],
    ),
    "Aasimar": (
        ["Gemeinsprache", "Celestisch"],
        ["Drakonisch", "Elfisch", "Gnomisch", "Halblingisch", "Sylvanisch", "Zwergisch"],
    ),
}

# (racial trait id, name for readability, language, kind)
RACE_ABILITY_LANGUAGES = [
    ("8f8d29f6-5687-45f8-bca1-d2aa048e23c2", "Spross der Menschheit", "Celestisch", "removes"),
    ("9da791dd-edd6-4d84-ae97-2494b37acfe4", "Bestialisch", "Gemeinsprache", "removes"),
    ("9da791dd-edd6-4d84-ae97-2494b37acfe4", "Bestialisch", "Orkisch", "removes"),
    ("9c0cce52-eace-4235-b93d-8be13a2b9db9", "Wasserverbundenheit", "Aqual", "bonus_option"),
]

# (class ability id, name for readability, language, kind)
CLASS_ABILITY_LANGUAGES = [
    ("5f4bd5f8-77b6-5940-8723-529baeebcf55", "Bonussprachen (Druide)", "Druidisch", "standard"),
    ("5f4bd5f8-77b6-5940-8723-529baeebcf55", "Bonussprachen (Druide)", "Sylvanisch", "bonus_option"),
    ("53c718d4-6f53-530d-8004-aa86adbc1900", "Bonussprachen (Kleriker)", "Abyssisch", "bonus_option"),
    ("53c718d4-6f53-530d-8004-aa86adbc1900", "Bonussprachen (Kleriker)", "Celestisch", "bonus_option"),
    ("53c718d4-6f53-530d-8004-aa86adbc1900", "Bonussprachen (Kleriker)", "Infernalisch", "bonus_option"),
    ("109cdb91-fbbc-540f-a4b0-2da6a94b1cb7", "Verhaltenskodex (Sekundärklasse Druide)", "Druidisch", "standard"),
]


def _id(*parts: str) -> str:
    return str(uuid.uuid5(NAMESPACE, "|".join(parts)))


def _write(filename: str, rows: list[dict]) -> None:
    (SEED_DIR / filename).write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _merge_languages() -> dict[str, str]:
    """Rewrite the rows this script owns, keep admin-added ones; return name -> id."""
    path = SEED_DIR / "base_languages.json"
    existing = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    owned = [
        {"id": _id("language", name), "name": name, "is_secret": secret, "source": source}
        for name, (secret, source) in LANGUAGES.items()
    ]
    owned_ids = {row["id"] for row in owned}
    rows = owned + [row for row in existing if row["id"] not in owned_ids]
    _write("base_languages.json", rows)
    return {row["name"]: row["id"] for row in rows}


def main() -> None:
    language_ids = _merge_languages()

    race_rows = []
    for race, (standard, options) in RACE_LANGUAGES.items():
        for kind, names in (("standard", standard), ("bonus_option", options)):
            for name in names:
                race_rows.append(
                    {
                        "id": _id("race", RACE_IDS[race], name),
                        "race_id": RACE_IDS[race],
                        "language_id": language_ids[name],
                        "kind": kind,
                    }
                )
    _write("base_race_languages.json", race_rows)

    _write(
        "base_race_ability_languages.json",
        [
            {"id": _id("race_ability", ability_id, name), "ability_id": ability_id, "language_id": language_ids[name], "kind": kind}
            for ability_id, _label, name, kind in RACE_ABILITY_LANGUAGES
        ],
    )
    _write(
        "base_class_ability_languages.json",
        [
            {"id": _id("class_ability", ability_id, name), "ability_id": ability_id, "language_id": language_ids[name], "kind": kind}
            for ability_id, _label, name, kind in CLASS_ABILITY_LANGUAGES
        ],
    )

    races_path = SEED_DIR / "base_races.json"
    races = json.loads(races_path.read_text(encoding="utf-8"))
    for race in races:
        if race["id"] == RACE_IDS["Mensch"]:
            race["any_bonus_language"] = True
    _write("base_races.json", races)

    print(f"{len(language_ids)} languages, {len(race_rows)} race rows")


if __name__ == "__main__":
    main()
