"""Coin purse and inventory value (`rules/item_value.py`, decision 2026-12-08)."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.rules.item_value import cp_to_coins, wand_value_cp

from test_characters import _character_payload, _create_user, _elf_race_id, _item_id
from test_items import _create_character, _weapon_ability_id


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


def test_freetext_properties_mark_value_incomplete(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    dolch_id = _item_id(client, db_session, "Dolch")
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": dolch_id, "quantity": 1})
    client.patch(f"/api/characters/{character_id}/gear/{dolch_id}", json={"properties": ["Irgendwas"]})

    sheet = _sheet(client, character_id)
    assert _gear(sheet, "Dolch")["valueIncomplete"] is True
    assert sheet["wealth"]["itemsIncomplete"] is True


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
