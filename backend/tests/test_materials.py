"""Special materials (`BaseMaterial`, `rules/materials.py`,
`scripts/import_materialien_prd.py`): the catalog, picking one per item, and
what each computed material changes on the sheet."""

import re
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.rules.materials import HANDLERS
from test_armor import _character, _equip, _item_id, _skill


def _material_id(client: TestClient, name: str) -> str:
    return next(m["id"] for m in client.get("/api/materials").json() if m["name"] == name)


def _with_material(client: TestClient, db_session: Session, class_name: str, slot: str, item: str, material: str) -> dict:
    character_id = _character(client, db_session, class_name)
    return _equip(client, character_id, slot, item, material_id=_material_id(client, material))


def _attack(sheet: dict) -> dict:
    return next(a for a in sheet["weaponAttacks"] if a["key"] == "hauptwaffe")


def _defenses(sheet: dict) -> list[str]:
    return [entry["text"] for entry in sheet["defenses"]]


def test_catalog_has_the_prd_materials_without_primitive_ones(client: TestClient, db_session: Session) -> None:
    materials = {m["name"]: m for m in client.get("/api/materials").json()}
    assert len(materials) == 19
    assert not {"Bronze", "Gold", "Knochen", "Obsidian", "Stein"} & set(materials)
    assert {"item": "Mittelschwere Rüstung", "price": "+4.000 GM"} in materials["Mithral"]["priceModifiers"]
    assert materials["Mithral"]["countsAsMasterwork"] and not materials["Kaltes Eisen"]["countsAsMasterwork"]
    assert "Diese Minderung verleiht jedoch keine Fertigkeit" in materials["Mithral"]["description"]
    # Every handler belongs to a catalog row.
    assert {str(material_id) for material_id in HANDLERS} <= {m["id"] for m in materials.values()}
    assert all(UUID(m["id"]) for m in materials.values())


def test_mithral_armor(client: TestClient, db_session: Session) -> None:
    """Brustplatte (mittelschwer, Malus −4, max. GE +3) of Mithral: −3 that
    includes masterwork (−1), max. GE +5, light for movement (9 m)."""
    character_id = _character(client, db_session, "Kämpfer")
    before = client.get(f"/api/characters/{character_id}").json()
    sheet = _equip(client, character_id, "ruestung", "Brustplatte", material_id=_material_id(client, "Mithral"))

    assert _skill(sheet, "Klettern") == _skill(before, "Klettern") - 1
    assert sheet["speed"] == "9 m"
    gear = next(g for g in sheet["gear"] if g["name"] == "Brustplatte")
    assert gear["material"]["name"] == "Mithral"
    assert "gilt als Meisterarbeit" in gear["material"]["effects"]
    assert "max. GE-Bonus +2" in gear["material"]["effects"]


def test_mithral_masterwork_flag_does_not_stack(client: TestClient, db_session: Session) -> None:
    character_id = _character(client, db_session, "Kämpfer")
    before = client.get(f"/api/characters/{character_id}").json()
    sheet = _equip(
        client, character_id, "ruestung", "Brustplatte", is_masterwork=True, material_id=_material_id(client, "Mithral")
    )
    assert _skill(sheet, "Klettern") == _skill(before, "Klettern") - 1


def test_mithral_heavy_armor_keeps_barbarian_fast_movement(client: TestClient, db_session: Session) -> None:
    """Ritterrüstung of Mithral counts as medium: Schnelle Bewegung applies
    (9 + 3 = 12 m), then medium armor slows to 9 m."""
    sheet = _with_material(client, db_session, "Barbar", "ruestung", "Ritterrüstung", "Mithral")
    assert sheet["speed"] == "9 m"


def test_mithral_raises_the_max_dex_cap(client: TestClient, db_session: Session) -> None:
    from test_characters import _character_payload, _create_user, _human_race_id

    payload = _character_payload(
        _create_user(client), _human_race_id(client, db_session), db_session,
        classes=[{"class_name": "Kämpfer", "level": 1}],
        ability_scores={"ST": 10, "GE": 18, "KO": 10, "IN": 10, "WE": 10, "CH": 10},
    )
    payload["flex_ability"] = "ST"
    character_id = client.post("/api/characters", json=payload).json()["id"]
    sheet = _equip(client, character_id, "schild", "Turmschild", material_id=_material_id(client, "Mithral"))
    dex = next(e for e in sheet["armorClassBreakdown"] if e["label"].startswith("Geschicklichkeit"))
    assert dex["value"] == 4


def test_adamant_armor_damage_reduction(client: TestClient, db_session: Session) -> None:
    sheet = _with_material(client, db_session, "Kämpfer", "ruestung", "Brustplatte", "Adamant")
    assert "SR 2/–" in _defenses(sheet)


def test_forged_steel_and_eel_hide_resistances(client: TestClient, db_session: Session) -> None:
    fire = _with_material(client, db_session, "Kämpfer", "ruestung", "Kettenhemd", "Feuergeschmiedeter Stahl")
    assert "Resistenz Feuer 2" in _defenses(fire)
    # Lamellar-Rüstung (Leder) counts as leather armor (decision 2026-11-09).
    eel = _with_material(client, db_session, "Kämpfer", "ruestung", "Lamellar-Rüstung (Leder)", "Aalhaut")
    assert "Resistenz Elektrizität 2" in _defenses(eel)


def test_alchemical_silver_lowers_damage(client: TestClient, db_session: Session) -> None:
    character_id = _character(client, db_session, "Kämpfer")
    plain = _attack(_equip(client, character_id, "hauptwaffe", "Langschwert"))
    item_id = _item_id(client, "Langschwert")
    response = client.patch(
        f"/api/characters/{character_id}/gear/{item_id}",
        json={"material_id": _material_id(client, "Alchemistensilber")},
    )
    assert response.status_code == 200, response.text
    silver = _attack(client.get(f"/api/characters/{character_id}").json())

    def flat(damage: str) -> int:
        match = re.match(r"\d+W\d+([+-]\d+)?", damage)
        return int(match.group(1) or 0)

    assert flat(silver["damage"]) == flat(plain["damage"]) - 1
    assert silver["attackBonus"] == plain["attackBonus"]
    assert "überwindet SR/Silber" in silver["note"]


def test_mithral_weapon_counts_as_masterwork(client: TestClient, db_session: Session) -> None:
    character_id = _character(client, db_session, "Kämpfer")
    plain = _attack(_equip(client, character_id, "hauptwaffe", "Langschwert"))
    item_id = _item_id(client, "Langschwert")
    client.patch(f"/api/characters/{character_id}/gear/{item_id}", json={"material_id": _material_id(client, "Mithral")})
    mithral = _attack(client.get(f"/api/characters/{character_id}").json())
    assert int(mithral["attackBonus"].split("/")[0]) == int(plain["attackBonus"].split("/")[0]) + 1
    assert "Meisterarbeit (+1 Angriff)" in mithral["note"]


def test_material_must_fit_the_item(client: TestClient, db_session: Session) -> None:
    character_id = _character(client, db_session, "Kämpfer")
    _equip(client, character_id, "ruestung", "Kettenhemd")
    item_id = _item_id(client, "Kettenhemd")
    response = client.patch(
        f"/api/characters/{character_id}/gear/{item_id}", json={"material_id": _material_id(client, "Kaltes Eisen")}
    )
    assert response.status_code == 422


def test_material_can_be_removed(client: TestClient, db_session: Session) -> None:
    sheet = _with_material(client, db_session, "Kämpfer", "ruestung", "Brustplatte", "Adamant")
    character_id = sheet["id"]
    item_id = _item_id(client, "Brustplatte")
    # Omitting material_id keeps it.
    client.patch(f"/api/characters/{character_id}/gear/{item_id}", json={"enhancement": 1})
    assert "SR 2/–" in _defenses(client.get(f"/api/characters/{character_id}").json())
    client.patch(f"/api/characters/{character_id}/gear/{item_id}", json={"material_id": None})
    after = client.get(f"/api/characters/{character_id}").json()
    assert "SR 2/–" not in _defenses(after)
    assert "material" not in next(g for g in after["gear"] if g["name"] == "Brustplatte")
