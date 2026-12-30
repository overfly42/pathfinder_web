"""Coin purse and inventory value (`rules/item_value.py`, decision 2026-12-08)."""

import json
import re
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.rules.item_value import TIERED_PRICES_GP, cp_to_coins, wand_value_cp
from app.rules.materials import EISGESCHMIEDETER_STAHL, HANDLERS, PEITSCHENHOLZ

from test_characters import _character_payload, _create_user, _elf_race_id, _item_id
from test_items import _create_character, _weapon_ability_id
from test_materials import _material_id


def _sheet(client: TestClient, character_id: str) -> dict:
    return client.get(f"/api/characters/{character_id}").json()


def _gear(sheet: dict, name: str) -> dict:
    return next(g for g in sheet["gear"] if g["name"] == name)


def test_patch_coins_sets_purse_and_wealth(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)

    response = client.patch(f"/api/characters/{character_id}/coins", json={"pp": 1, "gp": 12, "sp": 3, "cp": 45})
    assert response.status_code == 200

    sheet = _sheet(client, character_id)
    assert sheet["coins"] == {"pp": 1, "gp": 12, "sp": 3, "cp": 45}
    # 1000 + 1200 + 30 + 45 KM — coins aren't exchanged, only summed.
    assert sheet["wealth"]["coinsCp"] == 2275


def test_patch_coins_rejects_negative_counts(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    response = client.patch(f"/api/characters/{character_id}/coins", json={"pp": 0, "gp": -1, "sp": 0, "cp": 0})
    assert response.status_code == 422


def test_gear_value_is_catalog_price_times_quantity(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    dolch_id = _item_id(client, db_session, "Dolch")  # 2 GM
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": dolch_id, "quantity": 3})

    sheet = _sheet(client, character_id)
    dolch = _gear(sheet, "Dolch")
    assert dolch["unitValueCp"] == 200
    assert dolch["valueCp"] == 600
    assert "valueIncomplete" not in dolch
    assert sheet["wealth"]["itemsCp"] >= 600


def test_gear_value_adds_masterwork_and_enhancement(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    dolch_id = _item_id(client, db_session, "Dolch")
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": dolch_id, "quantity": 1})

    client.patch(f"/api/characters/{character_id}/gear/{dolch_id}", json={"is_masterwork": True})
    assert _gear(_sheet(client, character_id), "Dolch")["unitValueCp"] == 30200  # 2 + 300 GM

    # +2 dagger: 2 + 300 (magic is always masterwork) + 2² × 2000 GM.
    client.patch(f"/api/characters/{character_id}/gear/{dolch_id}", json={"is_masterwork": False, "enhancement": 2})
    assert _gear(_sheet(client, character_id), "Dolch")["unitValueCp"] == 830200


def test_gear_value_counts_special_ability_bonus_equivalents(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    langschwert_id = _item_id(client, db_session, "Langschwert")  # 15 GM
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": langschwert_id, "quantity": 1})
    aufflammen_id = _weapon_ability_id(client, db_session, "Aufflammen")  # +1 equivalent

    client.patch(
        f"/api/characters/{character_id}/gear/{langschwert_id}",
        json={"enhancement": 1, "special_ability_ids": [aufflammen_id]},
    )
    langschwert = _gear(_sheet(client, character_id), "Langschwert")
    # (+1 + 1)² × 2000 + 300 + 15 GM.
    assert langschwert["unitValueCp"] == 831500
    assert "valueIncomplete" not in langschwert


def test_tiered_prices_match_catalog_descriptions() -> None:
    """Every catalog row with a "Preis: 2.000 GM (+1), ..." list has exactly
    those tiers in `TIERED_PRICES_GP`."""
    path = Path(__file__).parents[1] / "app/fixtures/seed/base_items.json"
    expected = {}
    for row in json.loads(path.read_text()):
        description = row.get("description") or ""
        tiers = re.findall(r"([\d.]+) GM \(\+(\d+)\)", description) if description.startswith("Preis:") else []
        if tiers:
            expected[row["id"]] = {int(bonus): int(price.replace(".", "")) for price, bonus in tiers}
    assert expected == {str(item_id): tiers for item_id, tiers in TIERED_PRICES_GP.items()}


def test_gear_value_uses_the_price_of_the_bonus_tier(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)

    def value(name: str, enhancement: int) -> tuple[int, bool]:
        response = client.patch(
            f"/api/characters/{character_id}/gear/{item_ids[name]}", json={"enhancement": enhancement}
        )
        assert response.status_code == 200
        entry = _gear(_sheet(client, character_id), name)
        return entry["unitValueCp"], entry.get("valueIncomplete", False)

    amulet, belt = "Amulett der natürlichen Rüstung", "Gürtel der Körperkraft"
    item_ids = {name: _item_id(client, db_session, name) for name in (amulet, belt)}
    for item_id in item_ids.values():
        client.post(f"/api/characters/{character_id}/gear", json={"item_id": item_id, "quantity": 1})

    assert value(amulet, 1) == (200_000, False)
    assert value(amulet, 2) == (800_000, False)
    assert value(amulet, 5) == (5_000_000, False)
    # No bonus entered, or one the item doesn't come in: a lower bound.
    assert value(amulet, 0) == (200_000, True)
    assert value(belt, 4) == (4_000_000, False)
    assert value(belt, 3) == (1_000_000, True)


def test_freetext_properties_mark_value_incomplete(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    dolch_id = _item_id(client, db_session, "Dolch")
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": dolch_id, "quantity": 1})
    client.patch(f"/api/characters/{character_id}/gear/{dolch_id}", json={"properties": ["Irgendwas"]})

    sheet = _sheet(client, character_id)
    assert _gear(sheet, "Dolch")["valueIncomplete"] is True
    assert sheet["wealth"]["itemsIncomplete"] is True


def _gear_with_material(
    client: TestClient, db_session: Session, item: str, material: str, **patch: object
) -> dict:
    character_id = _create_character(client, db_session)
    item_id = _item_id(client, db_session, item)
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": item_id, "quantity": 1})
    response = client.patch(
        f"/api/characters/{character_id}/gear/{item_id}",
        json={"material_id": _material_id(client, material), **patch},
    )
    assert response.status_code == 200, response.text
    return _gear(_sheet(client, character_id), item)


def test_masterwork_material_price_includes_masterwork(client: TestClient, db_session: Session) -> None:
    # 60 GM + 750 GM (Schwarzblattstoff, light armor) — no extra 150 GM
    # masterwork: "der Preis für diese Qualität ist bereits ... enthalten".
    lamellar = _gear_with_material(client, db_session, "Lamellar-Rüstung (Leder)", "Schwarzblattstoff")
    assert lamellar["unitValueCp"] == 81000
    assert "valueIncomplete" not in lamellar


def test_material_price_by_armor_weight_class(client: TestClient, db_session: Session) -> None:
    # Mithral prices by the armor's own class (heavy), not the lighter one it counts as.
    ritter = _gear_with_material(client, db_session, "Ritterrüstung", "Mithral")
    assert ritter["unitValueCp"] == (1500 + 9000) * 100


def test_mithral_shield_price(client: TestClient, db_session: Session) -> None:
    # PRD: Schild +1.500 GM (masterwork included).
    schild = _gear_with_material(client, db_session, "Schwerer Stahlschild", "Mithral")
    assert schild["unitValueCp"] == (20 + 1500) * 100


def test_magic_material_armor_adds_enhancement_but_no_second_masterwork(
    client: TestClient, db_session: Session
) -> None:
    kettenhemd = _gear_with_material(client, db_session, "Kettenhemd", "Mithral", enhancement=1)
    # 100 + 1000 (Mithral, light) + 1² × 1000 GM.
    assert kettenhemd["unitValueCp"] == 210000


def test_non_masterwork_material_keeps_own_masterwork_surcharge(client: TestClient, db_session: Session) -> None:
    langschwert = _gear_with_material(client, db_session, "Langschwert", "Lebendstahl")
    assert langschwert["unitValueCp"] == (15 + 500) * 100
    # Lebendstahl isn't masterwork by itself: a masterwork copy pays the 300 GM on top.
    langschwert = _gear_with_material(client, db_session, "Langschwert", "Lebendstahl", is_masterwork=True)
    assert langschwert["unitValueCp"] == (15 + 500 + 300) * 100


def test_alchemical_silver_price_by_weapon_size(client: TestClient, db_session: Session) -> None:
    assert _gear_with_material(client, db_session, "Dolch", "Alchemistensilber")["unitValueCp"] == (2 + 20) * 100
    assert _gear_with_material(client, db_session, "Langschwert", "Alchemistensilber")["unitValueCp"] == (15 + 90) * 100
    assert _gear_with_material(client, db_session, "Zweihänder", "Alchemistensilber")["unitValueCp"] == (50 + 180) * 100
    # Rapier is "light" only for Waffenfinesse — priced as one-handed.
    assert _gear_with_material(client, db_session, "Rapier", "Alchemistensilber")["unitValueCp"] == (20 + 90) * 100


def test_ammunition_material_price_is_per_piece(client: TestClient, db_session: Session) -> None:
    # Pfeile (20) at 1 GM + 20 × 60 GM (Adamant, per piece).
    pfeile = _gear_with_material(client, db_session, "Pfeile (20)", "Adamant")
    assert pfeile["unitValueCp"] == (1 + 20 * 60) * 100
    assert "valueIncomplete" not in pfeile


def test_formula_priced_material_stays_lower_bound(client: TestClient, db_session: Session) -> None:
    # Kaltes Eisen doubles the base price (todos.md) — not computed yet.
    langschwert = _gear_with_material(client, db_session, "Langschwert", "Kaltes Eisen")
    assert langschwert["unitValueCp"] == 1500
    assert langschwert["valueIncomplete"] is True


# `MaterialRules.price_gp` key -> the PRD price table's row label.
_PRD_PRICE_ROWS = {
    "ammunition": "Munition",
    "armor_light": "Leichte Rüstung",
    "armor_medium": "Mittelschwere Rüstung",
    "armor_heavy": "Schwere Rüstung",
    "shield": "Schild",
    "weapon": "Waffe",
    "weapon_light": "Leichte Waffe",
    "weapon_one": "Einhand-, Zweihand- oder Doppelwaffe",
    "weapon_two": "Zweihandwaffe oder beide Köpfe einer Doppelwaffe",
}


def _prd_gp(text: str) -> float:
    # "+1.500 GM", "+60 GM pro Gegenstand"
    return float(text.removeprefix("+").split(" GM")[0].replace(".", ""))


def test_material_prices_match_prd_tables(client: TestClient, db_session: Session) -> None:
    materials = {m["id"]: m for m in client.get("/api/materials").json()}
    # Priced in the description's prose, not a table.
    prose_priced = {PEITSCHENHOLZ, EISGESCHMIEDETER_STAHL}
    for material_id, rules in HANDLERS.items():
        if not rules.price_gp or material_id in prose_priced:
            continue
        table = {row["item"]: _prd_gp(row["price"]) for row in materials[str(material_id)]["priceModifiers"]}
        expected = {kind: table[label] for kind, label in _PRD_PRICE_ROWS.items() if label in table}
        assert rules.price_gp == expected, materials[str(material_id)]["name"]


def test_creation_puts_remaining_start_gold_into_purse(client: TestClient, db_session: Session) -> None:
    user_id = _create_user(client)
    race_id = _elf_race_id(client, db_session)
    dolch_id = _item_id(client, db_session, "Dolch")
    payload = _character_payload(user_id, race_id, db_session)
    payload["gear"] = [{"item_id": dolch_id, "quantity": 2}]
    payload["gold"] = 10.55

    response = client.post("/api/characters", json=payload)
    assert response.status_code == 201

    # 10.55 GM − 2 × 2 GM = 6 GM 5 SM 5 KM.
    assert _sheet(client, response.json()["id"])["coins"] == {"pp": 0, "gp": 6, "sp": 5, "cp": 5}


def test_creation_with_gear_above_start_gold_leaves_empty_purse(client: TestClient, db_session: Session) -> None:
    user_id = _create_user(client)
    race_id = _elf_race_id(client, db_session)
    dolch_id = _item_id(client, db_session, "Dolch")
    payload = _character_payload(user_id, race_id, db_session)
    payload["gear"] = [{"item_id": dolch_id, "quantity": 2}]
    payload["gold"] = 1

    response = client.post("/api/characters", json=payload)
    assert response.status_code == 201
    assert _sheet(client, response.json()["id"])["coins"] == {"pp": 0, "gp": 0, "sp": 0, "cp": 0}


def test_wand_value_is_prorated_by_charges() -> None:
    # Grade 1, CL 1: 750 GM full.
    assert wand_value_cp(1, 1, 50) == 75000
    assert wand_value_cp(1, 1, 25) == 37500
    # Grade 2, CL 3: 4500 GM full.
    assert wand_value_cp(2, 3, 50) == 450000
    # Grade 0, CL 1: 375 GM full.
    assert wand_value_cp(0, 1, 50) == 37500


def test_cp_to_coins_breaks_down_without_platinum() -> None:
    assert cp_to_coins(12345) == {"pp": 0, "gp": 123, "sp": 4, "cp": 5}
    assert cp_to_coins(-5) == {"pp": 0, "gp": 0, "sp": 0, "cp": 0}
