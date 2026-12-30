import re
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

import app.sheet as sheet_module
from app.models import BaseItem, Character, RaceAbilityGrant
from app.rules.effects import IM_HALTEGRIFF_CONDITION_ID, VOLLE_VERTEIDIGUNG_CONDITION_ID
from app.rules.modifiers import NaturalAttack
from app.seed.condition_seed import seed_conditions

from test_characters import _item_id, _spells_by_class
from test_items import _create_character


def _ability_score(sheet: dict, key: str) -> int:
    return next(a["score"] for a in sheet["abilities"] if a["key"] == key)


def test_equip_ability_bonus_item_raises_ability_score_on_sheet(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    belt_id = _item_id(client, db_session, "Gürtel der großen Konstitution +2")

    before = client.get(f"/api/characters/{character_id}").json()
    ko_before = _ability_score(before, "KO")

    client.post(f"/api/characters/{character_id}/gear", json={"item_id": belt_id, "quantity": 1})
    equip = client.put(f"/api/characters/{character_id}/slots/guertel", json={"item_id": belt_id})
    assert equip.status_code == 200

    after = client.get(f"/api/characters/{character_id}").json()
    ko_after = _ability_score(after, "KO")
    assert ko_after == ko_before + 2


def test_ability_bonus_item_only_offered_for_its_own_slot(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    belt_id = _item_id(client, db_session, "Gürtel der großen Konstitution +2")
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": belt_id, "quantity": 1})

    sheet = client.get(f"/api/characters/{character_id}").json()
    slots_by_key = {s["key"]: s for s in sheet["equipmentSlots"]}
    guertel_options = {o["value"] for o in slots_by_key["guertel"]["options"]}
    hals_options = {o["value"] for o in slots_by_key["hals"]["options"]}
    assert belt_id in guertel_options
    assert belt_id not in hals_options


def test_equip_wondrous_item_wrong_slot_is_rejected(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    belt_id = _item_id(client, db_session, "Gürtel der großen Konstitution +2")
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": belt_id, "quantity": 1})

    response = client.put(f"/api/characters/{character_id}/slots/hals", json={"item_id": belt_id})
    assert response.status_code == 422


def test_both_ring_slots_can_be_equipped_independently(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    ring_a = _item_id(client, db_session, "Chamäleonring")
    ring_b = _item_id(client, db_session, "Flimmerring")
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": ring_a, "quantity": 1})
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": ring_b, "quantity": 1})

    left = client.put(f"/api/characters/{character_id}/slots/ring-links", json={"item_id": ring_a})
    right = client.put(f"/api/characters/{character_id}/slots/ring-rechts", json={"item_id": ring_b})
    assert left.status_code == 200
    assert right.status_code == 200

    sheet = client.get(f"/api/characters/{character_id}").json()
    slots_by_key = {s["key"]: s for s in sheet["equipmentSlots"]}
    assert slots_by_key["ring-links"]["selected"] == ring_a
    assert slots_by_key["ring-rechts"]["selected"] == ring_b


def _spell_id_by_name(client: TestClient, db_session: Session, class_name: str, spell_name: str) -> str:
    _, spells_by_name = _spells_by_class(client, db_session, class_name)
    return spells_by_name[spell_name]


def test_wands_count_charges_independently(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    _, spells_by_name = _spells_by_class(client, db_session, "Magier")
    first_name, second_name = list(spells_by_name)[:2]

    first = client.post(f"/api/characters/{character_id}/wands", json={"spell_id": spells_by_name[first_name]})
    second = client.post(f"/api/characters/{character_id}/wands", json={"spell_id": spells_by_name[second_name]})
    assert first.status_code == 201
    assert second.status_code == 201

    # Keyed by spell name: `created_at` ties inside the test's single rolled-back
    # transaction, so list order isn't meaningful here.
    def wands_by_spell() -> dict[str, dict]:
        wands = client.get(f"/api/characters/{character_id}").json()["wands"]
        return {w["spellName"]: w for w in wands}

    wands = wands_by_spell()
    assert set(wands) == {first_name, second_name}
    assert all(w["chargesRemaining"] == 50 and w["maxCharges"] == 50 for w in wands.values())

    use = client.patch(f"/api/characters/{character_id}/wands/{wands[first_name]['id']}/use")
    assert use.status_code == 200
    wands = wands_by_spell()
    assert wands[first_name]["chargesRemaining"] == 49
    assert wands[second_name]["chargesRemaining"] == 50

    deleted = client.delete(f"/api/characters/{character_id}/wands/{wands[first_name]['id']}")
    assert deleted.status_code == 204
    assert set(wands_by_spell()) == {second_name}


def test_wand_caster_level_is_derived_from_lowest_spell_grade(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    _, spells_by_name = _spells_by_class(client, db_session, "Magier")
    client.post(f"/api/characters/{character_id}/wands", json={"spell_id": next(iter(spells_by_name.values()))})

    wand = client.get(f"/api/characters/{character_id}").json()["wands"][0]
    assert wand["casterLevel"] == max(1, 2 * wand["spellGrade"] - 1)


def test_wand_cannot_run_below_zero_charges(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    _, spells_by_name = _spells_by_class(client, db_session, "Magier")
    client.post(f"/api/characters/{character_id}/wands", json={"spell_id": next(iter(spells_by_name.values()))})
    wand_id = client.get(f"/api/characters/{character_id}").json()["wands"][0]["id"]

    for _ in range(50):
        assert client.patch(f"/api/characters/{character_id}/wands/{wand_id}/use").status_code == 200
    assert client.patch(f"/api/characters/{character_id}/wands/{wand_id}/use").status_code == 422


def test_wand_item_cannot_be_added_as_plain_gear(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    wand_id = _item_id(client, db_session, "Zauberstab")
    response = client.post(f"/api/characters/{character_id}/gear", json={"item_id": wand_id, "quantity": 1})
    assert response.status_code == 422


def test_stored_spell_id_rejected_for_non_wand_item(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    dolch_id = _item_id(client, db_session, "Dolch")
    _, spells_by_name = _spells_by_class(client, db_session, "Magier")
    spell_id = next(iter(spells_by_name.values()))
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": dolch_id, "quantity": 1})

    response = client.patch(f"/api/characters/{character_id}/gear/{dolch_id}", json={"stored_spell_id": spell_id})
    assert response.status_code == 422


def test_use_gear_with_no_trackable_counter_is_rejected(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    dolch_id = _item_id(client, db_session, "Dolch")
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": dolch_id, "quantity": 1})

    response = client.patch(f"/api/characters/{character_id}/gear/{dolch_id}/use")
    assert response.status_code == 422


def test_uses_per_day_counter_depletes_and_resets_on_rest(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    ring_id = _item_id(client, db_session, "Chamäleonring")
    # No seeded item has uses_per_day populated yet (deliberate import gap,
    # see build_wondrous_items_seed.py) - set it directly for this test.
    item = db_session.get(BaseItem, ring_id)
    item.activation = "activatable"
    item.uses_per_day = 2
    db_session.commit()

    client.post(f"/api/characters/{character_id}/gear", json={"item_id": ring_id, "quantity": 1})

    sheet = client.get(f"/api/characters/{character_id}").json()
    gear = next(g for g in sheet["gear"] if g["id"] == ring_id)
    assert gear["usesRemainingToday"] == 2

    client.patch(f"/api/characters/{character_id}/gear/{ring_id}/use")
    client.patch(f"/api/characters/{character_id}/gear/{ring_id}/use")
    depleted = client.patch(f"/api/characters/{character_id}/gear/{ring_id}/use")
    assert depleted.status_code == 422

    rest = client.post(f"/api/characters/{character_id}/rest")
    assert rest.status_code == 200
    sheet = client.get(f"/api/characters/{character_id}").json()
    gear = next(g for g in sheet["gear"] if g["id"] == ring_id)
    assert gear["usesRemainingToday"] == 2


def test_toggle_active_flips_state_for_activatable_item(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    ring_id = _item_id(client, db_session, "Energieschildring")
    item = db_session.get(BaseItem, ring_id)
    item.activation = "activatable"
    db_session.commit()

    client.post(f"/api/characters/{character_id}/gear", json={"item_id": ring_id, "quantity": 1})

    sheet = client.get(f"/api/characters/{character_id}").json()
    gear = next(g for g in sheet["gear"] if g["id"] == ring_id)
    assert gear["isActive"] is False

    toggle = client.patch(f"/api/characters/{character_id}/gear/{ring_id}/toggle")
    assert toggle.status_code == 200
    sheet = client.get(f"/api/characters/{character_id}").json()
    gear = next(g for g in sheet["gear"] if g["id"] == ring_id)
    assert gear["isActive"] is True


def test_toggle_rejected_for_non_activatable_item(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    dolch_id = _item_id(client, db_session, "Dolch")
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": dolch_id, "quantity": 1})

    response = client.patch(f"/api/characters/{character_id}/gear/{dolch_id}/toggle")
    assert response.status_code == 422


def _equip(client: TestClient, db_session: Session, character_id: str, name: str, slot: str, enhancement: int = 0) -> None:
    item_id = _item_id(client, db_session, name)
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": item_id, "quantity": 1})
    if enhancement:
        client.patch(f"/api/characters/{character_id}/gear/{item_id}", json={"enhancement": enhancement})
    assert client.put(f"/api/characters/{character_id}/slots/{slot}", json={"item_id": item_id}).status_code == 200


def _save(sheet: dict, key: str) -> int:
    return int(next(s["value"] for s in sheet["saves"] if s["key"] == key))


def _skill(sheet: dict, label: str) -> int:
    return int(next(s["value"] for s in sheet["skills"] if s["label"] == label))


def test_amulett_der_natuerlichen_ruestung_adds_enhancement_to_ac(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    before = client.get(f"/api/characters/{character_id}").json()["armorClass"]

    _equip(client, db_session, character_id, "Amulett der natürlichen Rüstung", "hals", enhancement=2)

    assert client.get(f"/api/characters/{character_id}").json()["armorClass"] == before + 2


def test_resistenzumhang_adds_to_all_saves_but_not_ac(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    before = client.get(f"/api/characters/{character_id}").json()

    _equip(client, db_session, character_id, "Resistenzumhang", "schultern", enhancement=3)

    after = client.get(f"/api/characters/{character_id}").json()
    for key in ("fort", "ref", "will"):
        assert _save(after, key) == _save(before, key) + 3
    assert after["armorClass"] == before["armorClass"]


def test_swimmer_rings_add_competence_bonus_to_swimming(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    before = _skill(client.get(f"/api/characters/{character_id}").json(), "Schwimmen")

    _equip(client, db_session, character_id, "Schwimmerring", "ring-links")
    assert _skill(client.get(f"/api/characters/{character_id}").json(), "Schwimmen") == before + 5

    # Same competence bonus type: the improved ring replaces, not adds to it.
    _equip(client, db_session, character_id, "Verbesserter Schwimmerring", "ring-rechts")
    assert _skill(client.get(f"/api/characters/{character_id}").json(), "Schwimmen") == before + 10


def test_wondrous_item_enhancement_without_handler_does_not_change_ac(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    before = client.get(f"/api/characters/{character_id}").json()["armorClass"]

    _equip(client, db_session, character_id, "Chamäleonring", "ring-links", enhancement=2)

    assert client.get(f"/api/characters/{character_id}").json()["armorClass"] == before


def test_ring_des_waessrigen_weges_grants_swim_speed_and_racial_bonus_that_stacks_with_swimmer_ring(
    client: TestClient, db_session: Session
) -> None:
    character_id = _create_character(client, db_session)
    before = client.get(f"/api/characters/{character_id}").json()
    assert before["swimSpeed"] is None

    _equip(client, db_session, character_id, "Ring des wässrigen Weges", "ring-links")
    after = client.get(f"/api/characters/{character_id}").json()
    assert after["swimSpeed"] == "9 m"
    assert _skill(after, "Schwimmen") == _skill(before, "Schwimmen") + 8

    # Competence (Schwimmerring) and racial (swim speed) are different bonus types.
    _equip(client, db_session, character_id, "Schwimmerring", "ring-rechts")
    both = client.get(f"/api/characters/{character_id}").json()
    assert _skill(both, "Schwimmen") == _skill(before, "Schwimmen") + 13


def test_mighty_fists_items_boost_only_unarmed_and_natural_attacks(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Amulett and Armschienen der mächtigen Fäuste: enhancement bonus on
    attack and damage of natural attacks and unarmed strikes; the higher one
    counts, also against the unarmed strike's own enhancement."""
    character_id = _create_character(client, db_session)
    race_id = db_session.get(Character, UUID(character_id)).race_id
    ability_id = db_session.scalars(
        select(RaceAbilityGrant.ability_id)
        .where(RaceAbilityGrant.race_id == race_id, RaceAbilityGrant.is_alternate.is_(False))
        .order_by(RaceAbilityGrant.ability_id)
        .limit(1)
    ).one()
    bite = NaturalAttack(name="Biss", count=1, damage_dice="1W6", damage_type="S")
    monkeypatch.setattr(sheet_module, "NATURAL_ATTACK_HANDLERS", {ability_id: lambda context: bite})

    def attacks() -> dict[str, tuple[int, int]]:
        """name -> (attack bonus, flat damage bonus)"""
        sheet = client.get(f"/api/characters/{character_id}").json()
        return {
            a["name"]: (int(a["attackBonus"].split("/")[0]), int((re.search(r"W\d+([+-]\d+)?", a["damage"])[1]) or 0))
            for a in sheet["weaponAttacks"]
        }

    def raised(before: dict[str, tuple[int, int]], bonus: int) -> dict[str, tuple[int, int]]:
        return {name: (attack + bonus, damage + bonus) for name, (attack, damage) in before.items()}

    _equip(client, db_session, character_id, "Waffenloser Schlag", "hauptwaffe", enhancement=0)
    before = attacks()
    assert set(before) == {"Waffenloser Schlag", "Biss"}

    _equip(client, db_session, character_id, "Armschienen der mächtigen Fäuste", "handgelenke", enhancement=2)
    assert attacks() == raised(before, 2)

    _equip(client, db_session, character_id, "Amulett der mächtigen Fäuste", "hals", enhancement=3)
    assert attacks() == raised(before, 3)

    unarmed_id = _item_id(client, db_session, "Waffenloser Schlag")
    client.patch(f"/api/characters/{character_id}/gear/{unarmed_id}", json={"enhancement": 1})
    assert attacks() == raised(before, 3)

    # A manufactured weapon gets nothing; the bite still does.
    client.patch(f"/api/characters/{character_id}/gear/{unarmed_id}", json={"enhancement": 0})
    _equip(client, db_session, character_id, "Langschwert", "hauptwaffe", enhancement=0)
    with_items = attacks()
    for slot in ("hals", "handgelenke"):
        assert client.put(f"/api/characters/{character_id}/slots/{slot}", json={"item_id": None}).status_code == 200
    without = attacks()
    assert with_items["Langschwert"] == without["Langschwert"]
    assert with_items["Biss"] == (without["Biss"][0] + 3, without["Biss"][1] + 3)


def test_touch_ac_ignores_armor_shield_and_natural_armor(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    seed_conditions(db_session)

    def sheet() -> dict:
        data = client.get(f"/api/characters/{character_id}").json()
        assert sum(entry["value"] for entry in data["armorClassTouchBreakdown"]) == data["armorClassTouch"]
        return data

    before = sheet()
    assert before["armorClassTouch"] == before["armorClass"]

    _equip(client, db_session, character_id, "Lederrüstung", "ruestung", enhancement=1)
    _equip(client, db_session, character_id, "Leichter Holzschild", "schild", enhancement=0)
    _equip(client, db_session, character_id, "Amulett der natürlichen Rüstung", "hals", enhancement=2)
    armored = sheet()
    assert armored["armorClass"] == before["armorClass"] + 2 + 1 + 1 + 2
    assert armored["armorClassTouch"] == before["armorClassTouch"]

    # Dodge bonuses count; pinned they don't, and its -4 does.
    def activate(condition_id: UUID) -> None:
        effect = {"source_type": "condition", "source_id": str(condition_id)}
        assert client.post(f"/api/characters/{character_id}/effects", json=effect).status_code == 201

    activate(VOLLE_VERTEIDIGUNG_CONDITION_ID)
    assert sheet()["armorClassTouch"] == before["armorClassTouch"] + 4
    activate(IM_HALTEGRIFF_CONDITION_ID)
    dex_mod = int(next(a["mod"] for a in before["abilities"] if a["key"] == "GE"))
    assert sheet()["armorClassTouch"] == 10 + min(dex_mod, 0) - 4
