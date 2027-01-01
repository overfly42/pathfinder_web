"""Monsters as characters — roadmap slice 14, step 5 (`app/creatures.py`,
`app/stat_blocks.py`, `app/seed/monster_seed.py`)."""

from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import BaseCreature, Character, CharacterStatBlock
from app.rules.context import CharacterContext
from app.rules.feats import ABHAERTUNG
from app.rules.feats import HANDLERS as FEAT_HANDLERS
from app.seed.monster_seed import seed_monsters


@pytest.fixture
def monsters(db_session: Session) -> dict[str, str]:
    seed_monsters(db_session)
    return {c.name: str(c.id) for c in db_session.scalars(select(Character).where(Character.role == "monster"))}


def _block(client: TestClient, character_id: str) -> dict:
    response = client.get(f"/api/characters/{character_id}/stat-block")
    assert response.status_code == 200, response.text
    return response.json()


def _differences(block: dict) -> dict:
    return {v["label"]: (v["value"], v["calculated"]) for v in block["values"] if v["value"] != v["calculated"]}


def _correct(client: TestClient, character_id: str, key: str, value: int) -> int:
    url = f"/api/characters/{character_id}/stat-block/corrections"
    return client.put(url, json={"key": key, "value": value}).status_code


def test_goblinhund_matches_the_book(client: TestClient, monsters: dict[str, str]) -> None:
    """Racial hit dice, size, movement, bite, natural armor and saves."""
    block = _block(client, monsters["Goblinhund"])
    assert len(block["values"]) > 20
    assert _differences(block) == {}
    assert (block["challengeRating"], block["experience"]) == ("1", 400)
    assert [a["name"] for a in block["specialAbilities"]] == ["Immunitäten", "Allergische Reaktion (AF)"]

    sheet = client.get(f"/api/characters/{monsters['Goblinhund']}").json()
    assert (sheet["role"], sheet["racialHitDice"], sheet["race"]) == ("monster", True, "Goblinhund")
    assert {s["label"] for s in sheet["senses"]} == {"Dämmersicht", "Geruchssinn"}


def test_goblin_differs_only_by_the_shield_penalty(client: TestClient, monsters: dict[str, str]) -> None:
    """The book leaves the shield's armor check penalty of -1 out. The bow
    isn't wielded, so there is nothing to compare."""
    block = _block(client, monsters["Goblin"])
    assert _differences(block) == {
        "Heimlichkeit": (10, 9), "Reiten": (10, 9), "Schwimmen": (4, 3), "Kurzbogen": ("+4 (1W4)", None),
    }
    assert block["text"].startswith("Goblin HG 1/3")
    assert "Goblins als Charaktere" not in block["text"]


def test_correction_changes_the_sheet_and_can_be_undone(client: TestClient, monsters: dict[str, str]) -> None:
    goblin_id = monsters["Goblin"]
    stealth = next(v for v in _block(client, goblin_id)["values"] if v["label"] == "Heimlichkeit")
    assert stealth["correctable"] is True
    for key, value in ((stealth["key"], 1), ("ac", -1), ("hp", 2), ("fort", 1), ("cmb", 1)):
        assert _correct(client, goblin_id, key, value) == 204

    values = {v["key"]: v for v in _block(client, goblin_id)["values"]}
    assert (values[stealth["key"]]["calculated"], values[stealth["key"]]["correction"]) == (10, 1)
    assert values["ac"]["calculated"] == 15
    assert values["hp"]["calculated"] == 8
    assert values["fort"]["calculated"] == 4
    assert values["cmb"]["calculated"] == 1

    assert _correct(client, goblin_id, stealth["key"], 0) == 204
    values = {v["key"]: v for v in _block(client, goblin_id)["values"]}
    assert (values[stealth["key"]]["calculated"], values[stealth["key"]]["correction"]) == (9, 0)


@pytest.mark.parametrize("key", ["touch", "speed", "ST", "attack:Kurzschwert", "skill:unknown", "nonsense"])
def test_only_printed_values_with_a_target_can_be_corrected(
    client: TestClient, monsters: dict[str, str], key: str
) -> None:
    assert _correct(client, monsters["Goblin"], key, 1) == 422


def test_seed_keeps_changes_and_corrections(client: TestClient, db_session: Session, monsters: dict[str, str]) -> None:
    goblin_id = monsters["Goblin"]
    _correct(client, goblin_id, "ac", 1)
    client.patch(f"/api/characters/{goblin_id}/hp", json={"delta": -2})
    db_session.scalar(select(CharacterStatBlock).where(CharacterStatBlock.character_id == UUID(goblin_id))).experience = 1
    db_session.flush()

    seed_monsters(db_session)
    block = _block(client, goblin_id)
    assert block["experience"] == 135
    assert next(v for v in block["values"] if v["key"] == "ac")["correction"] == 1
    assert client.get(f"/api/characters/{goblin_id}").json()["hp"]["current"] == 4


def test_creature_good_saves_replace_those_of_its_type(
    client: TestClient, db_session: Session, monsters: dict[str, str]
) -> None:
    creature = db_session.scalar(select(BaseCreature).where(BaseCreature.name == "Goblinhund"))
    creature.good_saves = ["will"]
    db_session.flush()
    sheet = client.get(f"/api/characters/{monsters['Goblinhund']}").json()
    assert {s["key"]: s["value"] for s in sheet["saves"]} == {"fort": "+2", "ref": "+2", "will": "+3"}


def test_racial_hit_dice_stay_out_of_every_choice(client: TestClient, monsters: dict[str, str]) -> None:
    assert "Tier" not in {c["name"] for c in client.get("/api/classes").json()}
    races = {r["name"] for r in client.get("/api/races").json()}
    assert "Goblin" in races and "Goblinhund" not in races
    target = {"mode": "new", "class_name": "Tier", "archetypes": [], "options": {}}
    body = {"target": target, "hit_points": 4}
    assert client.post(f"/api/characters/{monsters['Goblinhund']}/level-up", json=body).status_code == 422
    assert client.post(f"/api/characters/{monsters['Goblin']}/level-up", json=body).status_code == 422


def test_monster_is_an_opponent_and_never_a_player(client: TestClient, monsters: dict[str, str]) -> None:
    opponents = {c["name"]: c for c in client.get("/api/campaigns/opponent-choices").json()}
    assert (opponents["Goblin"]["role"], opponents["Goblin"]["classLabel"]) == ("monster", "Krieger 1")
    response = client.patch(f"/api/characters/{monsters['Goblin']}/role", json={"role": "npc", "user_id": None})
    assert response.status_code == 422


def test_deleting_a_monster_removes_its_stat_block(
    client: TestClient, db_session: Session, monsters: dict[str, str]
) -> None:
    assert client.delete(f"/api/characters/{monsters['Goblin']}").status_code == 204
    block = select(CharacterStatBlock).where(CharacterStatBlock.character_id == UUID(monsters["Goblin"]))
    assert db_session.scalar(block) is None


def test_character_without_stat_block(client: TestClient, db_session: Session) -> None:
    from test_armor import _character

    assert client.get(f"/api/characters/{_character(client, db_session, 'Kämpfer')}/stat-block").status_code == 404


@pytest.mark.parametrize("hit_dice, hit_points", [(1, 3), (3, 3), (4, 4), (9, 9)])
def test_abhaertung(hit_dice: int, hit_points: int) -> None:
    [modifier] = FEAT_HANDLERS[ABHAERTUNG](CharacterContext(character_level=hit_dice))
    assert modifier.value == hit_points
