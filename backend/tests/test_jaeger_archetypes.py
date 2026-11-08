"""The five Jäger archetypes (`scripts/import_jaeger_archetypes.py`,
`rules/classes/jaeger.py`), plus the archetype-aware bonus feat slots and
alignment they needed (`rules/feat_slots.py`, `rules/alignment.py`)."""

from collections import Counter
from types import SimpleNamespace
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.rules.classes.jaeger import (
    GOETTLICHER_JAEGER_KLASSENFERTIGKEITEN_ID,
    WISSEN_GEWOELBEKUNDE_SKILL_ID,
    WISSEN_RELIGION_SKILL_ID,
)
from app.rules.context import CharacterContext
from app.rules.feat_slots import class_bonus_feat_slot_count
from app.rules.handlers import granted_class_skill_ids

from test_characters import _character_payload, _create_user, _human_race_id, _to_skill_rank_selections

WILDER_STIER = "16b68d67-1f10-5f8c-948c-3aa9428b6231"
KAEFER = "39a039a0-1219-5e7f-b72f-500011a84a04"
UNGEZIEFERASPEKT = "ab2648ba-67a1-5317-bae7-b170589818bc"


def _create(client: TestClient, db_session: Session, archetype: str | None, level: int, **overrides):
    selection = {"class_name": "Jäger", "level": level, "options": overrides.pop("options", {})}
    if archetype:
        selection["archetypes"] = [archetype]
    payload = _character_payload(
        _create_user(client), _human_race_id(client, db_session), db_session, classes=[selection], flex_ability="CH"
    )
    payload.update(overrides)
    return client.post("/api/characters", json=payload)


def _sheet(client: TestClient, db_session: Session, archetype: str | None, level: int, **overrides) -> dict:
    response = _create(client, db_session, archetype, level, **overrides)
    assert response.status_code == 201, response.text
    return client.get(f"/api/characters/{response.json()['id']}").json()


def _features(sheet: dict) -> dict[str, dict]:
    return {f["name"]: f for f in sheet["classFeatures"]}


def _activate(client: TestClient, sheet: dict, ability_id: str, *options: str) -> dict:
    response = client.post(
        f"/api/characters/{sheet['id']}/effects",
        json={"source_type": "class_ability", "source_id": ability_id, "option_ids": list(options)},
    )
    assert response.status_code == 201, response.text
    return client.get(f"/api/characters/{sheet['id']}").json()


def _companion_tracks(sheet: dict) -> list[dict]:
    return [t for t in sheet["companionLevels"] if t["track"] == "animal_companion"]


def _slots(db_session: Session, class_name: str, level: int, archetype: str | None = None) -> int:
    selection = SimpleNamespace(class_name=class_name, level=level, archetypes=[archetype] if archetype else [])
    return class_bonus_feat_slot_count(db_session, [selection])


def test_archetype_feat_slot_deltas(client: TestClient, db_session: Session) -> None:
    _character_payload(_create_user(client), _human_race_id(client, db_session), db_session)
    jaeger = next(c for c in client.get("/api/classes").json() if c["name"] == "Jäger")

    assert jaeger["archetypeBonusFeatLevels"] == {"Göttlicher Jäger": [2], "Wilder Jäger": [2, 3]}
    assert _slots(db_session, "Jäger", 9) == 4
    assert _slots(db_session, "Jäger", 9, "Wilder Jäger") == 2
    assert _slots(db_session, "Jäger", 9, "Göttlicher Jäger") == 1
    # An archetype's own slots count too (they didn't before): the
    # Bärenschamane's Bonustalent at 9th.
    assert _slots(db_session, "Druide", 9, "Bärenschamane") == 1
    druide = next(c for c in client.get("/api/classes").json() if c["name"] == "Druide")
    assert druide["archetypeBonusFeatLevels"]["Bärenschamane"] == [9, 13, 17]


def test_bruder_des_urzeitgefaehrten(client: TestClient, db_session: Session) -> None:
    sheet = _sheet(client, db_session, "Bruder des Urzeitgefährten", 8)
    features = _features(sheet)

    assert {"Urzeitliche Verwandlung", "Urzeitlicher Kraftschub"} <= set(features)
    assert not {"Tieraspekt", "Tieraspekt (Tiergefährte)", "Zweiter Tieraspekt"} & set(features)
    assert features["Urzeitliche Verwandlung"]["summary"] == "8 Minuten/Tag; 4 Evolutionspunkte"
    assert len(_companion_tracks(sheet)) == 1


def test_bruder_des_ungeziefergefaehrten(client: TestClient, db_session: Session) -> None:
    sheet = _sheet(client, db_session, "Bruder des Ungeziefergefährten", 5)
    features = _features(sheet)

    assert {"Ungeziefergefährte", "Ungezieferempathie", "Ungezieferaspekt", "Schwärme durchqueren"} <= set(features)
    assert not {
        "Tiergefährte (Jäger)", "Tierempathie", "Tieraspekt", "Tieraspekt (Tiergefährte)", "Unterholz durchqueren"
    } & set(features)
    # No vermin species in the catalog yet: no companion slot.
    assert _companion_tracks(sheet) == []
    assert features["Ungezieferempathie"]["summary"] == "1W20 + 5 (nur Ungeziefer)"

    entry = next(a for a in sheet["activatableClassAbilities"] if a["key"] == UNGEZIEFERASPEKT)
    assert (len(entry["options"]), entry["optionLimit"]) == (15, 1)
    natural = [e for e in _activate(client, sheet, UNGEZIEFERASPEKT, KAEFER)["armorClassBreakdown"] if "Käfer" in e["label"]]
    assert [e["value"] for e in natural] == [2]


def test_goettlicher_jaeger_alignment_skill_and_domain(client: TestClient, db_session: Session) -> None:
    assert _create(client, db_session, None, 3, alignment="LG").status_code == 422
    sheet = _sheet(
        client, db_session, "Göttlicher Jäger", 3, alignment="LG", options={"divine_hunter_domain": ["Domäne des Krieges"]}
    )
    features = _features(sheet)

    assert {"Domäne (Göttlicher Jäger)", "Außerweltlicher Gefährte", "Verliehene Fähigkeiten (Domäne des Krieges)"} <= set(features)
    assert not {"Gemeinschaftstalente", "Jägertaktiken"} & set(features)
    assert features["Klassenfertigkeiten (Göttlicher Jäger)"].get("partialNote") is None
    context = CharacterContext(granted_ability_ids=Counter({GOETTLICHER_JAEGER_KLASSENFERTIGKEITEN_ID: 1}))
    assert WISSEN_RELIGION_SKILL_ID in granted_class_skill_ids(context)


def _class_skill_bonus(sheet: dict, label: str) -> int:
    skill = next(s for s in sheet["skills"] if s["label"] == label)
    return sum(e["value"] for e in skill.get("breakdown", []) if e["label"] == "Klassenfertigkeit")


def test_goettlicher_jaeger_trades_gewoelbekunde_for_religion(client: TestClient, db_session: Session) -> None:
    # "erhält Wissen (Religion) als Klassenfertigkeit, streicht aber dafür
    # Wissen (Gewölbekunde) von der Liste seiner Klassenfertigkeiten".
    ranks = {str(WISSEN_GEWOELBEKUNDE_SKILL_ID): 1, str(WISSEN_RELIGION_SKILL_ID): 1}

    def sheet_for(archetype: str | None) -> dict:
        return _sheet(
            client,
            db_session,
            archetype,
            1,
            alignment="NG",
            skill_ranks=_to_skill_rank_selections(client, db_session, ranks),
        )

    plain = sheet_for(None)
    assert (_class_skill_bonus(plain, "Wissen (Gewölbekunde)"), _class_skill_bonus(plain, "Wissen (Religion)")) == (3, 0)
    divine = sheet_for("Göttlicher Jäger")
    assert (_class_skill_bonus(divine, "Wissen (Gewölbekunde)"), _class_skill_bonus(divine, "Wissen (Religion)")) == (0, 3)


def test_domain_needs_the_archetype_and_3rd_level(client: TestClient, db_session: Session) -> None:
    options = {"divine_hunter_domain": ["Domäne des Krieges"]}
    assert _create(client, db_session, None, 3, options=options).status_code == 422
    assert _create(client, db_session, "Göttlicher Jäger", 2, options=options).status_code == 422


def test_domain_powers_come_two_levels_later(client: TestClient, db_session: Session) -> None:
    options = {"divine_hunter_domain": ["Domäne der Tiere"]}
    at_5 = _features(_sheet(client, db_session, "Göttlicher Jäger", 5, options=options))
    assert "Tiergefährte (Göttlicher Jäger, Domäne der Tiere)" not in at_5
    at_6 = _features(_sheet(client, db_session, "Göttlicher Jäger", 6, options=options))
    # Kleriker 4 = Jäger 6: the substitute, not a second companion.
    assert "Tiergefährte (Göttlicher Jäger, Domäne der Tiere)" in at_6
    assert "Tiergefährte" not in at_6


def test_rudelfuehrer_keeps_one_companion_at_full_level(client: TestClient, db_session: Session) -> None:
    sheet = _sheet(client, db_session, "Rudelführer", 4)
    features = _features(sheet)

    assert {"Rudelbindung", "Rudelaspekt", "Tieraspekt", "Tieraspekt (Tiergefährte)"} <= set(features)
    assert "Tiergefährte (Jäger)" not in features
    (track,) = _companion_tracks(sheet)
    assert track["level"] == 4


def test_wilder_jaeger(client: TestClient, db_session: Session) -> None:
    sheet = _sheet(client, db_session, "Wilder Jäger", 8)
    features = _features(sheet)

    assert {
        "Tiergefährtenlos", "Wilder Aspekt", "Wilder Aspekt: Stier", "Tiergestalt (Wilder Jäger)", "Rudel herbeizaubern",
    } <= set(features)
    assert not {
        "Tiergefährte (Jäger)", "Tieraspekt", "Tieraspekt (Tiergefährte)", "Jägertaktiken", "Bonustricks",
        "Verbesserte Empathische Verbindung",
    } & set(features)
    assert _companion_tracks(sheet) == []
    assert features["Tiergestalt (Wilder Jäger)"]["summary"] == "3/Tag, Dauer 8 Std.; wie Bestiengestalt III (nur Tiere)"

    base = next(a for a in sheet["abilities"] if a["key"] == "ST")["score"]
    active = _activate(client, sheet, WILDER_STIER)
    assert next(a for a in active["abilities"] if a["key"] == "ST")["score"] == base + 4
    # No pool behind the Wilder Aspekt.
    assert not any(a.get("name") == "Tieraspekt" for a in active["actions"])


def test_archetype_ids_are_registered(client: TestClient, db_session: Session) -> None:
    _character_payload(_create_user(client), _human_race_id(client, db_session), db_session)
    jaeger = next(c for c in client.get("/api/classes").json() if c["name"] == "Jäger")
    assert jaeger["archetypeAllowedAlignments"] == {
        "Göttlicher Jäger": ["LG", "NG", "CG", "LN", "N", "CN", "LE", "NE", "CE"]
    }
    assert UUID(jaeger["id"])


def test_domain_is_picked_at_the_level_up_to_3rd(client: TestClient, db_session: Session) -> None:
    sheet = _sheet(client, db_session, "Göttlicher Jäger", 2, alignment="LG")
    jaeger_id = next(c["id"] for c in client.get("/api/classes").json() if c["name"] == "Jäger")

    response = client.post(
        f"/api/characters/{sheet['id']}/level-up",
        json={
            "target": {"mode": "existing", "base_class_id": jaeger_id},
            "hit_points": 5,
            "favored_class_bonus": "hp",
            "existing_level_options": {"divine_hunter_domain": ["Domäne des Krieges"]},
        },
    )
    assert response.status_code == 201, response.text
    sheet = client.get(f"/api/characters/{sheet['id']}").json()
    assert "Verliehene Fähigkeiten (Domäne des Krieges)" in _features(sheet)


RASCHER_RUECKZUG = "515faec1-bdb2-5877-ae79-78c2a053db1c"
GEGENSTAND_AUFSPUEREN = "fdc22533-da0f-53ec-b6bf-2c9b7527c586"
FLIEGEN = "9d9e5756-1788-5f98-9503-d64f83816611"
LANGE_SCHRITTE = "cb1d75a7-6c6c-51cc-9811-df5630fa5442"
ERFORSCHUNG = {"divine_hunter_domain": ["Unterdomäne der Erforschung"]}


def _known_grades(sheet: dict) -> dict[str, int]:
    return {spell["key"]: spell["grade"] for grade in sheet["spellsKnown"] for spell in grade["spells"]}


def test_domain_spells_are_known_at_their_domain_grade(client: TestClient, db_session: Session) -> None:
    known = _known_grades(_sheet(client, db_session, "Göttlicher Jäger", 7, options=ERFORSCHUNG))
    # Grade 1 from 3rd, grade 2 from 6th; the subdomain swaps Lange Schritte
    # for Rascher Rückzug. Gegenstand aufspüren is Kleriker grade 3, but the
    # domain's grade 2 counts.
    assert known[RASCHER_RUECKZUG] == 1
    assert known[GEGENSTAND_AUFSPUEREN] == 2
    assert FLIEGEN not in known and LANGE_SCHRITTE not in known

    granted = client.get("/api/granted-spells-by-choice").json()["Jäger"]["Unterdomäne der Erforschung"]
    assert [(s["name"], s["grade"], s["level"]) for s in granted][:3] == [
        ("Rascher Rückzug", 1, 3),
        ("Gegenstand aufspüren", 2, 6),
        ("Fliegen", 3, 9),
    ]


def test_domain_spell_is_cast_from_its_domain_grade(client: TestClient, db_session: Session) -> None:
    sheet = _sheet(client, db_session, "Göttlicher Jäger", 7, options=ERFORSCHUNG)
    jaeger_id = next(c["id"] for c in client.get("/api/classes").json() if c["name"] == "Jäger")

    def slots(sheet: dict, grade: int) -> int:
        return next(g for g in sheet["spellbook"] if g["grade"] == grade)["slotsAvailable"]

    before = slots(sheet, 2)
    response = client.post(f"/api/characters/{sheet['id']}/spells/{GEGENSTAND_AUFSPUEREN}/cast", json={"base_class_id": jaeger_id})
    assert response.status_code == 200, response.text
    assert slots(client.get(f"/api/characters/{sheet['id']}").json(), 2) == before - 1


def test_level_up_to_9th_adds_the_grade_3_domain_spell(client: TestClient, db_session: Session) -> None:
    sheet = _sheet(client, db_session, "Göttlicher Jäger", 8, options=ERFORSCHUNG)
    jaeger_id = next(c["id"] for c in client.get("/api/classes").json() if c["name"] == "Jäger")

    response = client.post(
        f"/api/characters/{sheet['id']}/level-up",
        json={"target": {"mode": "existing", "base_class_id": jaeger_id}, "hit_points": 5, "favored_class_bonus": "hp"},
    )
    assert response.status_code == 201, response.text
    assert _known_grades(client.get(f"/api/characters/{sheet['id']}").json())[FLIEGEN] == 3


def test_backfill_adds_domain_spells_to_existing_characters(client: TestClient, db_session: Session) -> None:
    from app.models import Character
    from scripts.backfill_granted_spells import backfill_granted_spells

    sheet = _sheet(client, db_session, "Göttlicher Jäger", 7, options=ERFORSCHUNG)
    character = db_session.get(Character, UUID(sheet["id"]))
    for level in character.levels:
        level.spells[:] = [s for s in level.spells if str(s.spell_id) not in (RASCHER_RUECKZUG, GEGENSTAND_AUFSPUEREN)]
    db_session.commit()
    assert RASCHER_RUECKZUG not in _known_grades(client.get(f"/api/characters/{sheet['id']}").json())

    added = {spell_id for name, spell_id in backfill_granted_spells(db_session) if name == character.name}
    assert added == {RASCHER_RUECKZUG, GEGENSTAND_AUFSPUEREN}
    by_level = {str(s.spell_id): level.level for level in character.levels for s in level.spells}
    assert (by_level[RASCHER_RUECKZUG], by_level[GEGENSTAND_AUFSPUEREN]) == (3, 6)
    assert backfill_granted_spells(db_session) == []


def test_travel_domain_adds_3_m_speed_from_3rd(client: TestClient, db_session: Session) -> None:
    assert _sheet(client, db_session, "Göttlicher Jäger", 2)["speed"] == "9 m"
    sheet = _sheet(client, db_session, "Göttlicher Jäger", 3, options=ERFORSCHUNG)
    assert sheet["speed"] == "12 m"
    assert _sheet(client, db_session, "Göttlicher Jäger", 3, options={"divine_hunter_domain": ["Domäne der Reisen"]})["speed"] == "12 m"


ROENTGENBLICK = "324d26c9-d81c-579e-9f64-070cc6a12607"


def test_roentgenblick_uses_wis_and_effective_cleric_level(client: TestClient, db_session: Session) -> None:
    """Unterdomäne der Erforschung's Röntgenblick: WE mod + 3 uses a day, one
    per activation; 18 cm + 3 cm per effective cleric level, which for the
    Göttlicher Jäger is his Jäger level −2 (7 → 5 → 33 cm)."""
    sheet = _sheet(client, db_session, "Göttlicher Jäger", 7, options=ERFORSCHUNG)
    wis_mod = int(next(a for a in sheet["abilities"] if a["key"] == "WE")["mod"])
    assert "33 cm" in _features(sheet)["Röntgenblick"]["summary"]

    action = next(a for a in sheet["actions"] if a.get("sourceId") == ROENTGENBLICK)
    assert (action["dailyLimitRemaining"], action["dailyLimitTotal"]) == (wis_mod + 3, wis_mod + 3)
    assert action["defaultDurationRounds"] == 100
    assert "33 cm" in action["summary"]

    response = client.post(
        f"/api/characters/{sheet['id']}/effects",
        json={"source_type": "class_ability", "source_id": ROENTGENBLICK, "duration_remaining": 100},
    )
    assert response.status_code == 201, response.text
    sheet = client.get(f"/api/characters/{sheet['id']}").json()
    action = next(a for a in sheet["actions"] if a.get("sourceId") == ROENTGENBLICK)
    assert action["dailyLimitRemaining"] == wis_mod + 2

    # The 10 minutes of looking through count down and then end; the use
    # stays spent.
    remaining = client.post(f"/api/characters/{sheet['id']}/advance-time", json={"unit": "minute"}).json()
    assert [e["duration_remaining"] for e in remaining if e["source_id"] == ROENTGENBLICK] == [90]
    for _ in range(9):
        remaining = client.post(f"/api/characters/{sheet['id']}/advance-time", json={"unit": "minute"}).json()
    assert not any(e["source_id"] == ROENTGENBLICK for e in remaining)
    sheet = client.get(f"/api/characters/{sheet['id']}").json()
    action = next(a for a in sheet["actions"] if a.get("sourceId") == ROENTGENBLICK)
    assert action["dailyLimitRemaining"] == wis_mod + 2


def test_domain_cleric_level_by_granting_class() -> None:
    from app.rules.classes.druide import DRUIDE_ROOT_CLASS_ID, JAEGER_ROOT_CLASS_ID
    from app.rules.classes.kleriker import KLERIKER_ROOT_CLASS_ID, domain_cleric_level

    ability = UUID(ROENTGENBLICK)

    def level(levels: dict[UUID, int], granting: set[UUID]) -> int:
        context = CharacterContext(
            level_counts_by_root_id=levels, granting_root_ids_by_ability={ability: frozenset(granting)}
        )
        return domain_cleric_level(context, ability)

    assert level({KLERIKER_ROOT_CLASS_ID: 5}, {KLERIKER_ROOT_CLASS_ID}) == 5
    assert level({DRUIDE_ROOT_CLASS_ID: 6}, {DRUIDE_ROOT_CLASS_ID}) == 6
    assert level({JAEGER_ROOT_CLASS_ID: 7}, {JAEGER_ROOT_CLASS_ID}) == 5
    assert level({JAEGER_ROOT_CLASS_ID: 1}, {JAEGER_ROOT_CLASS_ID}) == 0
    # Kleriker 3 / Göttlicher Jäger 7: the higher counts, not the sum.
    both = {KLERIKER_ROOT_CLASS_ID: 3, JAEGER_ROOT_CLASS_ID: 7}
    assert level(both, {KLERIKER_ROOT_CLASS_ID, JAEGER_ROOT_CLASS_ID}) == 5


def test_ausserweltlicher_gefaehrte_gets_the_celestial_template(client: TestClient, db_session: Session) -> None:
    """A good Göttlicher Jäger's companion gets the Celestische Schablone with
    HG = hit dice (Jäger 7 → 6 TW): Dunkelsicht 18 m, ZR 11, SR 5/Böses,
    resistance 10 against Elektrizität, Kälte and Säure, and Böses
    niederstrecken with +TW damage as a note."""
    from test_companions import _companion

    master = _sheet(client, db_session, "Göttlicher Jäger", 7, alignment="NG", options=ERFORSCHUNG)
    wolf = _companion(client, master, "Wolf")
    assert wolf["level"] == 6
    assert [(s["label"], s["range"]) for s in wolf["senses"]] == [("Dunkelsicht", "18 m"), ("Geruchssinn", None)]
    assert [d["text"] for d in wolf["defenses"]] == [
        "ZR 11", "SR 5/Böses", "Resistenz Elektrizität 10", "Resistenz Kälte 10", "Resistenz Säure 10",
    ]
    assert {source for d in wolf["defenses"] for source in d["sources"]} == {"Celestische Schablone"}
    notes = wolf["companion"]["masterNotes"]
    assert "Außerweltlicher Gefährte: Celestische Schablone (HG = Trefferwürfel)" in notes
    smite = next(n for n in notes if n.startswith("Böses niederstrecken"))
    assert "+6 Schaden gegen ein böses Ziel" in smite
    assert master["defenses"] == []


def test_otherworldly_template_by_master_alignment() -> None:
    from app.rules.classes.jaeger import AUSSERWELTLICHER_GEFAEHRTE_ID
    from app.rules.companions import COMPANION_MODIFIER_HANDLERS, COMPANION_NOTE_HANDLERS
    from app.rules.modifiers import ModifierTarget

    def modifiers(alignment: str, hit_dice: int):
        context = CharacterContext(master_alignment=alignment, character_level=hit_dice, ability_scores={"CH": 14})
        return COMPANION_MODIFIER_HANDLERS[AUSSERWELTLICHER_GEFAEHRTE_ID](context), context

    infernal, context = modifiers("NE", 12)
    assert {(m.target, m.target_id, m.value) for m in infernal} == {
        (ModifierTarget.DARKVISION, None, 18),
        (ModifierTarget.SPELL_RESISTANCE, None, 17),
        (ModifierTarget.DAMAGE_REDUCTION, "Gutes", 10),
        (ModifierTarget.ENERGY_RESISTANCE, "Feuer", 15),
        (ModifierTarget.ENERGY_RESISTANCE, "Kälte", 15),
    }
    assert "Gutes niederstrecken 1/Tag (Schnelle Aktion): +2 Angriff, +12 Schaden" in COMPANION_NOTE_HANDLERS[
        AUSSERWELTLICHER_GEFAEHRTE_ID
    ](context)[1]

    small, _ = modifiers("LG", 3)
    assert ModifierTarget.DAMAGE_REDUCTION not in {m.target for m in small}
    assert {m.value for m in small if m.target is ModifierTarget.ENERGY_RESISTANCE} == {5}

    neutral, context = modifiers("N", 6)
    assert neutral == []
    assert "wählen" in COMPANION_NOTE_HANDLERS[AUSSERWELTLICHER_GEFAEHRTE_ID](context)[0]
