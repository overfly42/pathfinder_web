"""Custom poisons/diseases (`POST .../afflictions`) and the ability damage
they cause (`rules/ability_damage.py`)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from test_items import _create_character

DAY = 14400


def _payload(**overrides) -> dict:
    return {
        "name": "Spinnengift",
        "type": "poison",
        "save_type": "fort",
        "save_dc": 14,
        "damage_ability": "ST",
        "damage_kind": "damage",
        "damage_dice": "1w3",
        "frequency_rounds": 1,
        "saves_total": 6,
        "successes_required": 1,
        **overrides,
    }


def _add(client: TestClient, character_id: str, **overrides) -> str:
    response = client.post(f"/api/characters/{character_id}/afflictions", json=_payload(**overrides))
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _sheet(client: TestClient, character_id: str) -> dict:
    return client.get(f"/api/characters/{character_id}").json()


def _ability(client: TestClient, character_id: str, key: str) -> dict:
    return next(a for a in _sheet(client, character_id)["abilities"] if a["key"] == key)


def _save(client: TestClient, character_id: str, effect_id: str, **body):
    return client.post(f"/api/characters/{character_id}/effects/{effect_id}/save-result", json=body)


def _advance(client: TestClient, character_id: str, unit: str) -> None:
    assert client.post(f"/api/characters/{character_id}/advance-time", json={"unit": unit}).status_code == 200


def test_custom_affliction_is_shown_on_this_character_only(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    catalog_before = client.get("/api/conditions").json()
    _add(client, character_id)

    (effect,) = _sheet(client, character_id)["activeEffects"]
    assert effect["name"] == "Spinnengift"
    assert effect["sourceType"] == "custom"
    assert effect["conditionType"] == "poison"
    assert effect["nextCheckIn"] == 1
    assert effect["affliction"] == {
        "saveType": "fort",
        "saveDc": 14,
        "ability": "ST",
        "damageKind": "damage",
        "damageDice": "1W3",
        "savesRemaining": 6,
    }
    assert client.get("/api/conditions").json() == catalog_before


def test_failed_save_applies_rolled_damage_and_cure_keeps_it(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    before = _ability(client, character_id, "ST")["score"]
    effect_id = _add(client, character_id)

    # Rolled damage has to come with the failed save; nothing is booked without it.
    assert _save(client, character_id, effect_id, success=False).status_code == 422
    assert _ability(client, character_id, "ST")["score"] == before

    assert _save(client, character_id, effect_id, success=False, damage_amount=2).status_code == 200
    assert _save(client, character_id, effect_id, success=False, damage_amount=3).status_code == 200
    strength = _ability(client, character_id, "ST")
    assert strength["score"] == before - 5
    assert strength["damageByKind"] == {"damage": 5, "drain": 0}

    assert _save(client, character_id, effect_id, success=True).status_code == 200
    assert _sheet(client, character_id)["activeEffects"] == []
    assert _ability(client, character_id, "ST")["score"] == before - 5


def test_fixed_damage_is_applied_automatically_and_saves_run_out(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    effect_id = _add(client, character_id, damage_dice="1", saves_total=2, successes_required=None)

    assert _save(client, character_id, effect_id, success=False).status_code == 200
    assert _sheet(client, character_id)["activeEffects"][0]["affliction"]["savesRemaining"] == 1
    assert _save(client, character_id, effect_id, success=False).status_code == 200
    assert _sheet(client, character_id)["activeEffects"] == []
    assert _ability(client, character_id, "ST")["damage"] == 2


def test_day_heals_damage_but_not_drain(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    for kind, amount in (("damage", 2), ("drain", 1)):
        response = client.put(
            f"/api/characters/{character_id}/ability-damage", json={"ability": "GE", "kind": kind, "amount": amount}
        )
        assert response.status_code == 204

    _advance(client, character_id, "hour")
    assert _ability(client, character_id, "GE")["damageByKind"] == {"damage": 2, "drain": 1}
    for expected in (1, 0, 0):
        _advance(client, character_id, "day")
        assert _ability(client, character_id, "GE")["damageByKind"] == {"damage": expected, "drain": 1}

    client.put(f"/api/characters/{character_id}/ability-damage", json={"ability": "GE", "kind": "drain", "amount": 0})
    assert _ability(client, character_id, "GE")["damage"] == 0


def test_daily_disease_becomes_due_after_incubation_and_each_day(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    effect_id = _add(
        client, character_id, type="disease", frequency_rounds=DAY, incubation_remaining=2 * DAY, damage_dice="1"
    )

    def countdowns() -> tuple[int, int]:
        (effect,) = _sheet(client, character_id)["activeEffects"]
        return effect["incubationRemaining"], effect["nextCheckIn"]

    _advance(client, character_id, "day")
    assert countdowns() == (DAY, 0)
    _advance(client, character_id, "day")
    assert countdowns() == (0, 0)
    _save(client, character_id, effect_id, success=False)
    assert countdowns() == (0, DAY)
    _advance(client, character_id, "hour")
    assert countdowns() == (0, DAY - 600)
    _advance(client, character_id, "day")
    assert countdowns() == (0, 0)


def test_ability_damage_never_takes_a_score_below_zero(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    client.put(f"/api/characters/{character_id}/ability-damage", json={"ability": "KO", "kind": "damage", "amount": 90})
    assert _ability(client, character_id, "KO")["score"] == 0


@pytest.mark.parametrize(
    "overrides",
    [
        {"name": "  "},
        {"damage_dice": "viel"},
        {"damage_dice": "0"},
        {"damage_dice": "0W3"},
        {"damage_ability": "XX"},
        {"frequency_rounds": 0},
        {"saves_total": 0},
    ],
)
def test_invalid_affliction_is_rejected(client: TestClient, db_session: Session, overrides: dict) -> None:
    character_id = _create_character(client, db_session)
    response = client.post(f"/api/characters/{character_id}/afflictions", json=_payload(**overrides))
    assert response.status_code == 422
