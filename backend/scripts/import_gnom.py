"""Import the Gnom race, including its alternate racial traits and
favored-class-bonus options, from
https://prd.5footstep.de/Ausbauregeln-III-V%C3%B6lker/Grundv%C3%B6lker/Gnome
into the seed JSON files. Same scope and shape as `import_aasimar.py`: the
page's racial archetypes, equipment, feats, magic items and spells are out.

Klein/Verminderte Bewegungsrate/Dämmersicht/Geschärfte Sinne/Dunkelsicht and
the ability-score rows are the shared catalog rows other races already grant.
The numbers computed for the new ones are in `rules/race_abilities.py`
(skill bonuses), `rules/languages.py` (Sprachbegabt's extra languages) and
`rules/classes/hexenmeister.py` (Pyromane's +1 level for the fire bloodline).
What isn't computed is listed in `todos.md`; most of it needs a stored
sub-pick (Eifrig's/Akademiker's/Forscher's skill, Landverbunden's terrain)
or a once-a-day spell-like ability.

The page's typos in "ersetzt ..." ("Illusionsresistent") are resolved to the
trait's name. Favored class bonus: Alchemist, Inquisitor, Paktmagier, Ritter
and Schütze have no seeded `BaseClass` row — skipped.

Run with the project venv active (writes the fixture JSON files only):
    cd backend && python scripts/import_gnom.py
    python scripts/build_languages_seed.py
    python -m app.seed.race_seed
    python -m app.seed.class_option_seed
    python -m app.seed.class_ability_seed
    python -m app.seed.language_seed
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent.parent / "app" / "fixtures"
SEED_DIR = FIXTURES / "seed"

# Grant/replacement/choice row ids only — the race id and every
# `BaseRaceAbility` id below are hand-frozen; the ones with a handler match
# `rules/race_abilities.py`'s own constants.
ID_NAMESPACE = uuid.UUID("7b0a4c52-91de-4c77-8a3b-52f1d6e0c9b4")

GNOM_RACE_ID = "4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b00"

# ---- reused catalog rows (already seeded for other races) ----
ABILITY_KO_PLUS2 = "9a2bf962-3eee-41d6-acef-972fc4b65ec0"
ABILITY_CH_PLUS2 = "1dfff0e2-95a6-4635-a76e-639a2dab82af"
ABILITY_ST_MINUS2 = "8ccc99e8-00c5-4245-8fb0-73d7fcd5bbdb"
ABILITY_KLEIN = "fa596c0c-5e34-48f7-ac77-c2d979d53738"
ABILITY_VERMINDERTE_BEWEGUNGSRATE = "9a5db666-54d4-4112-b750-dbb1abf1265d"
ABILITY_DAEMMERSICHT = "753a04ab-cabf-4bcc-9377-f5da1d737ac5"
ABILITY_GESCHAERFTE_SINNE = "ed23acb8-348e-49b3-86f8-c7aaf7cdfdc1"
ABILITY_DUNKELSICHT = "6670c6fd-ac89-468b-8072-3f6c68d43a35"

# ---- new catalog rows (standard traits, then alternates) ----
ABILITY_EIFRIG = "4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b01"
ABILITY_GNOMENMAGIE = "4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b02"
ABILITY_HASS = "4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b03"
ABILITY_ILLUSIONSRESISTENZ = "4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b04"
ABILITY_VERTEIDIGUNGSSCHULUNG = "4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b05"
ABILITY_WAFFENVERTRAUTHEIT = "4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b06"
ABILITY_AKADEMIKER = "4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b07"
ABILITY_FORSCHER = "4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b08"
ABILITY_GIFTGESCHICK = "4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b09"
ABILITY_GRAUENSMAGIE = "4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b0a"
ABILITY_LANDVERBUNDEN = "4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b0b"
ABILITY_MAGISCHER_LINGUIST = "4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b0c"
ABILITY_MEISTERBASTLER = "4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b0d"
ABILITY_NATURHUETER = "4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b0e"
ABILITY_PYROMANE = "4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b0f"
ABILITY_SPRACHBEGABT = "4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b10"
ABILITY_UNERSCHUETTERLICHER_GLAUBE = "4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b11"

NEW_ABILITIES: list[tuple[str, str, str]] = [
    (
        ABILITY_EIFRIG,
        "Eifrig",
        "Erhält einen Volksbonus von +2 auf eine Handwerks- oder Berufsfertigkeit seiner Wahl.",
    ),
    (
        ABILITY_GNOMENMAGIE,
        "Gnomenmagie",
        "Erhöht den SG aller Rettungswürfe gegen von ihm gewirkte Illusionszauber um +1. Mit einem "
        "Charismawert von 11 oder höher erhält er außerdem die folgenden zauberähnlichen Fähigkeiten: 1/Tag"
        " – Geisterhaftes Geräusch, Mit Tieren sprechen, Tanzende Lichter, Zaubertrick. Die Zauberstufe "
        "entspricht der Charakterstufe des Gnoms, der SG ist 10 + Zaubergrad + CH-Modifikator.",
    ),
    (
        ABILITY_HASS,
        "Hass (Gnome)",
        "Erhält einen Bonus von +1 auf Angriffswürfe gegen humanoide Kreaturen, die den Unterarten Reptil "
        "oder Goblinoider angehören.",
    ),
    (
        ABILITY_ILLUSIONSRESISTENZ,
        "Illusionsresistenz",
        "Erhält einen Volksbonus von +2 auf Rettungswürfe gegen Illusionseffekte.",
    ),
    (
        ABILITY_VERTEIDIGUNGSSCHULUNG,
        "Verteidigungsschulung",
        "Erhält gegen Angriffe von Monstern der Kreaturenart Riese einen Ausweichbonus von +4 auf die RK.",
    ),
    (
        ABILITY_WAFFENVERTRAUTHEIT,
        "Waffenvertrautheit (Gnome)",
        "Behandelt jede Waffe, die als „gnomisch“ bezeichnet wird, als Kriegswaffe.",
    ),
    (
        ABILITY_AKADEMIKER,
        "Akademiker",
        "Erhält einen Bonus von +2 auf eine Wissensfertigkeit seiner Wahl. Dieses Volksmerkmal ersetzt "
        "Eifrig.",
    ),
    (
        ABILITY_FORSCHER,
        "Forscher",
        "Erhält einen Volksbonus von +2 auf Fertigkeitswürfe für Klettern und eine Wissensfertigkeit seiner"
        " Wahl. Dieses Volksmerkmal ersetzt Hass und Eifrig.",
    ),
    (
        ABILITY_GIFTGESCHICK,
        "Giftgeschick",
        "Erhält einen Volksbonus von +2 auf Zähigkeitswürfe gegen Gifte und einen Bonus von +2 auf "
        "Fertigkeitswürfe für Handwerk (Alchemie) zum Herstellen von Giften. Der Bonus auf Zähigkeitswürfe "
        "steigt auf +4, sollte der Gnom sich ungewollt beim Umgang mit Giften selbst vergiften. Dieses "
        "Volksmerkmal ersetzt Eifrig und Illusionsresistenz.",
    ),
    (
        ABILITY_GRAUENSMAGIE,
        "Grauensmagie",
        "Addiert +1 auf den SG der Rettungswürfe gegen alle von ihm gewirkten nekromantischen Zauber. Mit "
        "einem Weisheitswert von 11 oder mehr erhält er zudem die folgenden zauberähnlichen Fähigkeiten: "
        "1/Tag – Ausbluten, Erschöpfende Berührung, Gift entdecken und Eiskalte Hand. Die Zauberstufe "
        "entspricht der Charakterstufe des Gnoms, der SG ist 10 + Zaubergrad + WE-Modifikator. Dieses "
        "Volksmerkmal ersetzt Gnomenmagie.",
    ),
    (
        ABILITY_LANDVERBUNDEN,
        "Landverbunden",
        "Wählt bei der Erschaffung ein Gelände von der Liste der Bevorzugten Gelände des Waldläufers und "
        "erhält einen Ausweichbonus von +2 auf die RK, wenn er sich in dieser Art von Gelände aufhält. Die "
        "Wahl kann später nicht mehr geändert werden. Dieses Volksmerkmal ersetzt Hass und "
        "Verteidigungsschulung.",
    ),
    (
        ABILITY_MAGISCHER_LINGUIST,
        "Magischer Linguist",
        "Der SG für die von ihm gewirkten Zauber mit dem Merkmal Sprachabhängig sowie für Zauber, die "
        "Glyphen, Symbole oder andere magische Schriften erzeugen, ist um 1 höher; zudem erhält er einen "
        "Bonus von +2 auf alle Rettungswürfe gegen derartige Zauber. Mit einem Charismawert von 11 oder "
        "höher erhält er die folgenden zauberähnlichen Fähigkeiten: 1/Tag – Arkanes Siegel, Botschaft, "
        "Magie lesen, Sprachen verstehen. Die Zauberstufe entspricht der Charakterstufe des Gnoms. Dieses "
        "Volksmerkmal ersetzt Gnomenmagie und Illusionsresistenz.",
    ),
    (
        ABILITY_MEISTERBASTLER,
        "Meisterbastler",
        "Erhält einen Bonus von +1 auf Fertigkeitswürfe für Mechanismus ausschalten und Wissen (Baukunst). "
        "Gilt zudem als geübt im Umgang mit allen Waffen, die er selbst hergestellt hat. Dieses "
        "Volksmerkmal ersetzt Hass und Verteidigungsschulung.",
    ),
    (
        ABILITY_NATURHUETER,
        "Naturhüter",
        "Erhält gegen Aberrationen, Schlicke und Ungeziefer einen Ausweichbonus von +2 auf die RK und einen"
        " Bonus von +1 auf Angriffswürfe. Dieses Volksmerkmal ersetzt Hass und Verteidigungsschulung.",
    ),
    (
        ABILITY_PYROMANE,
        "Pyromane",
        "Wird beim Wirken von Zaubern der Kategorie Feuer, bei der Verwendung der Fähigkeiten der "
        "Elementaren Blutlinie des Feuers und der Flammenmysterien des Mystikers sowie beim Bestimmen des "
        "Schadens von Alchemistenbomben, die Feuerschaden verursachen, so behandelt, als wäre seine "
        "Zauberstufe um +1 höher. Dies gibt keinen früheren Zugriff auf stufenbasierende Kräfte. Mit einem "
        "Charismawert von 11 oder höher erhält er die folgenden zauberähnlichen Fähigkeiten: 1/Tag – "
        "Aufblitzen, Flammen erzeugen, Tanzende Lichter, Zaubertrick. Die Zauberstufe entspricht der "
        "Charakterstufe des Gnoms, der SG wird durch das Charisma bestimmt. Dieses Volksmerkmal ersetzt "
        "Gnomenmagie und Illusionsresistenz.",
    ),
    (
        ABILITY_SPRACHBEGABT,
        "Sprachbegabt",
        "Erhält einen Bonus von +1 auf alle Fertigkeitswürfe für Bluffen und Diplomatie und kann mit jedem "
        "Rang in Sprachenkunde eine zusätzliche Sprache erlernen. Dieses Volksmerkmal ersetzt Hass und "
        "Verteidigungsschulung.",
    ),
    (
        ABILITY_UNERSCHUETTERLICHER_GLAUBE,
        "Unerschütterlicher Glaube",
        "Erhält einen Volksbonus von +2 auf alle Rettungswürfe gegen Symbol der Furcht und "
        "Verzweiflungseffekte. Einmal pro Tag kann er bei einer gewürfelten 1 auf einem W20 den Wurf "
        "wiederholen und das neue Ergebnis benutzen. Dieses Volksmerkmal ersetzt Hass und "
        "Verteidigungsschulung.",
    ),
]

# (ability_id, is_alternate)
BASE_GRANTS: list[tuple[str, bool]] = [
    (ABILITY_KO_PLUS2, False),
    (ABILITY_CH_PLUS2, False),
    (ABILITY_ST_MINUS2, False),
    (ABILITY_KLEIN, False),
    (ABILITY_VERMINDERTE_BEWEGUNGSRATE, False),
    (ABILITY_DAEMMERSICHT, False),
    (ABILITY_EIFRIG, False),
    (ABILITY_GESCHAERFTE_SINNE, False),
    (ABILITY_GNOMENMAGIE, False),
    (ABILITY_HASS, False),
    (ABILITY_ILLUSIONSRESISTENZ, False),
    (ABILITY_VERTEIDIGUNGSSCHULUNG, False),
    (ABILITY_WAFFENVERTRAUTHEIT, False),
    (ABILITY_AKADEMIKER, True),
    (ABILITY_DUNKELSICHT, True),
    (ABILITY_FORSCHER, True),
    (ABILITY_GIFTGESCHICK, True),
    (ABILITY_GRAUENSMAGIE, True),
    (ABILITY_LANDVERBUNDEN, True),
    (ABILITY_MAGISCHER_LINGUIST, True),
    (ABILITY_MEISTERBASTLER, True),
    (ABILITY_NATURHUETER, True),
    (ABILITY_PYROMANE, True),
    (ABILITY_SPRACHBEGABT, True),
    (ABILITY_UNERSCHUETTERLICHER_GLAUBE, True),
]

# (alternate ability_id, replaced ability_id)
REPLACEMENTS: list[tuple[str, str]] = [
    (ABILITY_AKADEMIKER, ABILITY_EIFRIG),
    (ABILITY_DUNKELSICHT, ABILITY_DAEMMERSICHT),
    (ABILITY_DUNKELSICHT, ABILITY_GESCHAERFTE_SINNE),
    (ABILITY_FORSCHER, ABILITY_HASS),
    (ABILITY_FORSCHER, ABILITY_EIFRIG),
    (ABILITY_GIFTGESCHICK, ABILITY_EIFRIG),
    (ABILITY_GIFTGESCHICK, ABILITY_ILLUSIONSRESISTENZ),
    (ABILITY_GRAUENSMAGIE, ABILITY_GNOMENMAGIE),
    (ABILITY_LANDVERBUNDEN, ABILITY_HASS),
    (ABILITY_LANDVERBUNDEN, ABILITY_VERTEIDIGUNGSSCHULUNG),
    (ABILITY_MAGISCHER_LINGUIST, ABILITY_GNOMENMAGIE),
    (ABILITY_MAGISCHER_LINGUIST, ABILITY_ILLUSIONSRESISTENZ),
    (ABILITY_MEISTERBASTLER, ABILITY_HASS),
    (ABILITY_MEISTERBASTLER, ABILITY_VERTEIDIGUNGSSCHULUNG),
    (ABILITY_NATURHUETER, ABILITY_HASS),
    (ABILITY_NATURHUETER, ABILITY_VERTEIDIGUNGSSCHULUNG),
    (ABILITY_PYROMANE, ABILITY_GNOMENMAGIE),
    (ABILITY_PYROMANE, ABILITY_ILLUSIONSRESISTENZ),
    (ABILITY_SPRACHBEGABT, ABILITY_HASS),
    (ABILITY_SPRACHBEGABT, ABILITY_VERTEIDIGUNGSSCHULUNG),
    (ABILITY_UNERSCHUETTERLICHER_GLAUBE, ABILITY_HASS),
    (ABILITY_UNERSCHUETTERLICHER_GLAUBE, ABILITY_VERTEIDIGUNGSSCHULUNG),
]

# (class_name, description) — verbatim PRD text.
FAVORED_CLASS_BONUS_ENTRIES: list[tuple[str, str]] = [
    (
        "Barbar",
        "Addiere einen Bonus von +1/2 zu Fallengespür.",
    ),
    (
        "Barde",
        "Addiere +1 zu der Anzahl der täglichen Runden an Bardenauftritt.",
    ),
    (
        "Druide",
        "Erhalte Resistenz 1 gegen Elektrizität, Feuer, Kälte oder Säure. Mehrmaliges Wählen dieser Option "
        "erhöht die Resistenz gegen eine dieser Energiearten jeweils um +1 bis zu einem Maximum von 10 "
        "je Energieart.",
    ),
    (
        "Hexe",
        "Die Hexe erhält 1/6 einer neuen Hexerei.",
    ),
    (
        "Hexenmeister",
        "Wähle eine Blutlinienkraft der 1. Stufe, welche CH-Modifikator +3 Mal am Tag anwendbar ist. "
        "Addiere +1/2 auf die Anzahl täglicher Anwendungen.",
    ),
    (
        "Kämpfer",
        "Addiere +1 auf die KMV gegen Entreissen und Schmutziger Trick.",
    ),
    (
        "Kampfmagus",
        "Addiere eine der folgenden besonderen Waffeneigenschaften auf die Liste der Eigenschaften, "
        "mit denen der Kampfmagus seine Waffe unter Nutzung seiner Arkanen Reserve versehen kann: "
        "Geisterhafte Berührung, Gnade, Mächtiger Doppelschlag, Rückschlag, Schutz (Pathfinder "
        "Grundregelwerk); Bedrohlich, Leitend, Säure, Säureexplosion, Verbündet (Pathfinder "
        "Expertenregeln). Eine einmal gewählte Eigenschaft kann kein zweites Mal gewählt werden.",
    ),
    (
        "Kleriker",
        "Addiere +1/2 auf die fokussierte Energie, wenn der Kleriker Kreaturen der Art Feenwesen, Pflanze "
        "oder Tier heilt.",
    ),
    (
        "Magier",
        "Wähle eine Fähigkeit der 1. Stufe deiner arkanen Zauberschule, welche IN-Modifikator +3 "
        "Mal am Tag anwendbar ist. Addiere +1/2 auf die Anzahl täglicher Anwendungen.",
    ),
    (
        "Mönch",
        "Addiere +1 auf den Bonus auf Fertigkeitswürfe für Akrobatik nach Aufwenden von 1 Punkt "
        "des Ki-Vorrats. Ein Mönch muss mindestens die 5. Stufe erreicht haben, um diesen Vorteil auswählen"
        " zu können.",
    ),
    (
        "Mystiker",
        "In Bezug auf die Auswirkungen der Fähigkeit Verfluchen wird der Mystiker so behandelt, als besäße "
        "er eine halbe zusätzliche Klassenstufe als Mystiker.",
    ),
    (
        "Paladin",
        "Addiere +1/2 TP auf das Klassenmerkmal Handauflegen (egal ob es zum Heilen oder Schädigen genutzt "
        "wird).",
    ),
    (
        "Schurke",
        "Gnomische Schurken erhalten gegen Glyphen, Symbole und andere magische Schriften einen Bonus "
        "von +1/2 auf Fertigkeitswürfe für Magischen Gegenstand benutzen und Mechanismus ausschalten, "
        "sobald sie in dieser Klasse aufsteigen.",
    ),
    (
        "Waldläufer",
        "Der Tiergefährte des Waldläufers erhält SR 1/ Magie. Jedes Mal, wenn der Charakter diese Option "
        "wählt, steigt die SR um ½, bis zu einem Maximum von SR 10/Magie. Wechselt der Gnom seinen "
        "Tiergefährten, erhält der neue Tiergefährte diese Schadensreduzierung.",
    ),
]

# The Elf's/Katzenvolk's Hexenmeister option is word for word the same bonus.
SHARED_FCB_ABILITIES = {"Hexenmeister": "e661fba8-b882-5221-95f4-7d0c799f78b2"}


def uid(*parts: str) -> str:
    return str(uuid.uuid5(ID_NAMESPACE, "|".join(parts)))


def load(filename: str) -> list[dict]:
    return json.loads((SEED_DIR / filename).read_text(encoding="utf-8"))


def save(filename: str, rows: list[dict]) -> None:
    deduped: dict[str, dict] = {}
    for row in rows:
        deduped[row["id"]] = row
    (SEED_DIR / filename).write_text(
        json.dumps(list(deduped.values()), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main() -> None:
    # ---- base_races.json ----
    races = load("base_races.json")
    races = [r for r in races if r["id"] != GNOM_RACE_ID]
    races.append(
        {
            "id": GNOM_RACE_ID,
            "code": "gnom",
            "name": "Gnom",
            "short_description": "+2 KON, +2 CHA, −2 STÄ; Klein; Dämmersicht; Eifrig; Geschärfte Sinne; Gnomenmagie; "
            "Illusionsresistenz; Verteidigungsschulung.",
            "source": "Ausbauregeln III: Völker",
        }
    )
    save("base_races.json", races)

    # ---- base_race_abilities.json ----
    abilities = load("base_race_abilities.json")
    new_ability_ids = {aid for aid, _name, _desc in NEW_ABILITIES}
    abilities = [a for a in abilities if a["id"] not in new_ability_ids]
    for aid, name, desc in NEW_ABILITIES:
        abilities.append({"id": aid, "name": name, "description": desc})
    save("base_race_abilities.json", abilities)

    # ---- race_ability_grants.json ----
    grants = load("race_ability_grants.json")
    grants = [g for g in grants if g["race_id"] != GNOM_RACE_ID]
    for ability_id, is_alternate in BASE_GRANTS:
        grants.append(
            {
                "id": uid("gnom-grant", ability_id),
                "race_id": GNOM_RACE_ID,
                "ability_id": ability_id,
                "is_alternate": is_alternate,
            }
        )
    save("race_ability_grants.json", grants)

    # ---- race_ability_replacements.json ----
    replacements = load("race_ability_replacements.json")
    replacements = [r for r in replacements if r["base_race_id"] != GNOM_RACE_ID]
    for ability_id, replaces_id in REPLACEMENTS:
        replacements.append(
            {
                "id": uid("gnom-replacement", ability_id, replaces_id),
                "base_race_id": GNOM_RACE_ID,
                "ability_id": ability_id,
                "replaces_ability_id": replaces_id,
            }
        )
    save("race_ability_replacements.json", replacements)

    # ---- favored class bonus: same shape as `import_ork.py` ----
    classes = load("base_classes.json")
    class_id_by_name = {c["name"]: c["id"] for c in classes}
    for name, _description in FAVORED_CLASS_BONUS_ENTRIES:
        assert name in class_id_by_name, f"no seeded BaseClass named {name!r}"

    groups = load("base_class_option_groups.json")
    choices = load("base_class_option_choices.json")
    fcb_abilities = load("base_class_abilities.json")
    fcb_grants = load("base_class_ability_grants.json")

    # Reuse a class's existing `favored_class_bonus` group (another race may
    # already have created it) — unique on `(base_class_id, key)`.
    existing_group_id_by_class = {
        g["base_class_id"]: g["id"] for g in groups if g["key"] == "favored_class_bonus"
    }

    own_grant_ids = {uid("gnom-fcb-grant", class_id_by_name[name]) for name, _ in FAVORED_CLASS_BONUS_ENTRIES}
    fcb_grants = [g for g in fcb_grants if g["id"] not in own_grant_ids]
    own_choice_ids = {uid("gnom-fcb-choice", class_id_by_name[name]) for name, _ in FAVORED_CLASS_BONUS_ENTRIES}
    choices = [c for c in choices if c["id"] not in own_choice_ids]

    for class_name, description in FAVORED_CLASS_BONUS_ENTRIES:
        class_id = class_id_by_name[class_name]
        group_id = existing_group_id_by_class.get(class_id)
        if group_id is None:
            group_id = uid("gnom-fcb-group", class_id)
            groups.append(
                {
                    "id": group_id,
                    "base_class_id": class_id,
                    "key": "favored_class_bonus",
                    "label": "Bevorzugte Klasse",
                    "max_choices": 20,
                }
            )
            existing_group_id_by_class[class_id] = group_id

        choice_id = uid("gnom-fcb-choice", class_id)
        choices.append(
            {
                "id": choice_id,
                "group_id": group_id,
                "name": f"Gnom ({class_name})",
                "min_level": None,
                "requires_choice_id": None,
                "race_id": GNOM_RACE_ID,
            }
        )

        ability_id = SHARED_FCB_ABILITIES.get(class_name)
        if ability_id is None:
            ability_id = uid("gnom-fcb-ability", class_name)
            fcb_abilities = [a for a in fcb_abilities if a["id"] != ability_id]
            fcb_abilities.append({"id": ability_id, "name": f"Gnom ({class_name})", "description": description})

        fcb_grants.append(
            {
                "id": uid("gnom-fcb-grant", class_id),
                "base_class_id": class_id,
                "ability_id": ability_id,
                "option_choice_id": choice_id,
                "level": 1,
            }
        )

    save("base_class_option_groups.json", groups)
    save("base_class_option_choices.json", choices)
    save("base_class_abilities.json", fcb_abilities)
    save("base_class_ability_grants.json", fcb_grants)

    print("Gnom race id:", GNOM_RACE_ID)
    print("Race abilities imported:", len(NEW_ABILITIES))
    print("Race ability grants:", len(BASE_GRANTS))
    print("Race ability replacements:", len(REPLACEMENTS))
    print("Favored-class-bonus entries imported:", len(FAVORED_CLASS_BONUS_ENTRIES))
    print("Done.")


if __name__ == "__main__":
    main()
