"""Forms (Gestalt, roadmap slice 13): activating Tiergestalt with a creature
and a form spell (`app/forms.py`, `rules/forms.py`) and what the active form
does on the sheet (`sheet.py`)."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import BaseCreature

from test_armor import _equip
from test_jaeger_archetypes import _sheet

WILDE_TIERGESTALT = "f46377fe-1b2a-5ba2-bc92-fa313845b92f"
BESTIENGESTALT_I = "677f1073-fab2-5fb9-a163-646db17ebb2d"
BESTIENGESTALT_II = "1b286d31-f46e-5996-8643-ce6cc7d403fd"
BESTIENGESTALT_III = "e08400c6-b9bc-5955-b1d0-6cc96c75646d"
MAGIERRUESTUNG = "b987fa2d-d38f-5913-8073-93a4f671a92e"


def _creature_id(db_session: Session, name: str) -> str:
    return str(db_session.scalars(select(BaseCreature.id).where(BaseCreature.name == name)).one())


def _tiergestalt_action(sheet: dict) -> dict:
    return next(a for a in sheet["actions"] if a.get("sourceId") == WILDE_TIERGESTALT)


def _take_form(client: TestClient, sheet: dict, spell_id: str, creature_id: str, expected: int = 201) -> dict:
    response = client.post(
        f"/api/characters/{sheet['id']}/effects",
        json={
            "source_type": "class_ability",
            "source_id": WILDE_TIERGESTALT,
            "form_spell_id": spell_id,
            "creature_id": creature_id,
            "duration_remaining": 600,
        },
    )
    assert response.status_code == expected, response.text
    return client.get(f"/api/characters/{sheet['id']}").json()


def _score(sheet: dict, key: str) -> int:
    return next(a["score"] for a in sheet["abilities"] if a["key"] == key)


def _attack_names(sheet: dict) -> list[str]:
    return [attack["name"] for attack in sheet["weaponAttacks"]]


def test_wilder_jaeger_offers_forms_by_level(client: TestClient, db_session: Session) -> None:
    sheet = _sheet(client, db_session, "Wilder Jäger", 9)
    action = _tiergestalt_action(sheet)
    choices = action["formChoices"]
    assert choices["durationRounds"] == 9 * 600
    assert [form["spellName"] for form in choices["forms"]] == ["Bestiengestalt III", "Bestiengestalt II", "Bestiengestalt I"]
    by_spell = {form["spellName"]: {c["name"] for c in form["creatures"]} for form in choices["forms"]}
    assert {"Adler", "Leopard", "Gepard", "Oktopus"} <= by_spell["Bestiengestalt I"]
    assert "Hai" not in by_spell["Bestiengestalt I"] and "Katze" not in by_spell["Bestiengestalt I"]
    assert {"Hai", "Katze", "Grizzlybär"} <= by_spell["Bestiengestalt II"]

    early = _tiergestalt_action(_sheet(client, db_session, "Wilder Jäger", 5))["formChoices"]
    assert [form["spellName"] for form in early["forms"]] == ["Bestiengestalt I"]


def test_leopard_form_on_the_sheet(client: TestClient, db_session: Session) -> None:
    sheet = _sheet(client, db_session, "Wilder Jäger", 9)
    uses_before = _tiergestalt_action(sheet)["dailyLimitRemaining"]
    formed = _take_form(client, sheet, BESTIENGESTALT_II, _creature_id(db_session, "Leopard"))

    assert formed["form"]["creature"] == "Leopard"
    assert formed["form"]["spell"] == "Bestiengestalt II"
    # Mittelgroßes Tier: +2 size bonus on ST, +2 natural armor.
    assert _score(formed, "ST") == _score(sheet, "ST") + 2
    assert formed["armorClass"] == sheet["armorClass"] + 2
    assert formed["speed"] == "9 m" and formed["climbSpeed"] == "6 m"
    # Bestiengestalt II passes on Anspringen and Ergreifen, not yet Krallen.
    names = {a["name"] for a in formed["form"]["abilities"]}
    assert {"Anspringen", "Ergreifen", "Dämmersicht", "Geruchssinn"} <= names
    assert "Krallen" not in names
    assert {s["label"] for s in formed["senses"]} >= {"Dämmersicht", "Geruchssinn"}
    assert set(_attack_names(formed)) >= {"Biss", "Klauen"}
    assert _tiergestalt_action(formed)["dailyLimitRemaining"] == uses_before - 1

    stronger = _take_form(client, sheet, BESTIENGESTALT_III, _creature_id(db_session, "Leopard"))
    assert "Krallen" in {a["name"] for a in stronger["form"]["abilities"]}
    # A new form replaces the old one.
    forms = [e for e in stronger["activeEffects"] if e["sourceId"] == WILDE_TIERGESTALT]
    assert [e["name"] for e in forms] == ["Tiergestalt (Wilder Jäger): Leopard"]


def test_shark_has_no_land_speed_and_large_size(client: TestClient, db_session: Session) -> None:
    sheet = _sheet(client, db_session, "Wilder Jäger", 9)
    formed = _take_form(client, sheet, BESTIENGESTALT_II, _creature_id(db_session, "Hai"))
    assert formed["speed"] == "0 m"
    # The shark swims 18 m; Bestiengestalt II caps at 18 m.
    assert formed["swimSpeed"] == "18 m"
    size = next(c for c in formed["combat"] if c["key"] == "size")
    assert size["value"].startswith("Groß")
    # Blindgespür is a Bestiengestalt III ability.
    assert "Blindgespür" not in {a["name"] for a in formed["form"]["abilities"]}


def test_illegal_picks_are_rejected(client: TestClient, db_session: Session) -> None:
    sheet = _sheet(client, db_session, "Wilder Jäger", 9)
    # Großes Tier needs Bestiengestalt II.
    _take_form(client, sheet, BESTIENGESTALT_I, _creature_id(db_session, "Hai"), expected=422)
    # Missing creature.
    response = client.post(
        f"/api/characters/{sheet['id']}/effects",
        json={"source_type": "class_ability", "source_id": WILDE_TIERGESTALT, "form_spell_id": BESTIENGESTALT_I},
    )
    assert response.status_code == 422
    # A non-form effect with a creature.
    response = client.post(
        f"/api/characters/{sheet['id']}/effects",
        json={"source_type": "spell", "source_id": MAGIERRUESTUNG, "creature_id": _creature_id(db_session, "Adler")},
    )
    assert response.status_code == 422

    too_low = _sheet(client, db_session, "Wilder Jäger", 5)
    _take_form(client, too_low, BESTIENGESTALT_II, _creature_id(db_session, "Leopard"), expected=422)


def test_armor_melds_but_its_bonus_stops(client: TestClient, db_session: Session) -> None:
    sheet = _sheet(client, db_session, "Wilder Jäger", 9)
    armored = _equip(client, sheet["id"], "ruestung", "Kettenhemd")
    assert armored["armorClass"] > sheet["armorClass"]
    formed = _take_form(client, armored, BESTIENGESTALT_I, _creature_id(db_session, "Leopard"))
    # Only the Mittelgroß natural armor +2 counts, the chain shirt doesn't.
    assert formed["armorClass"] == sheet["armorClass"] + 2
    assert formed["form"]["meldsGear"] is True
