"""Player characters, NPCs and monsters — roadmap slice 14, step 5."""

from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import BaseRace, BaseSkill, Character

from test_armor import _character, _equip
from test_campaigns import _campaign, _join
from test_companions import _companion, _druide
from test_characters import _character_payload, _create_user


def _goblin_payload(db: Session, **changes) -> dict:
    race_id = str(db.scalar(select(BaseRace.id).where(BaseRace.name == "Goblin")))
    payload = _character_payload(None, race_id, db, classes=[{"class_name": "Krieger", "level": 1}])
    payload.pop("user_id", None)
    # ST 11, GE 15, KO 12, IN 10, WE 9, CH 6 after the race's -2/+4/-2.
    scores = {"ST": 13, "GE": 11, "KO": 12, "IN": 10, "WE": 9, "CH": 8}
    return {**payload, "name": "Goblin", "role": "npc", "ability_scores": scores, "feats": [], **changes}


def _goblin(client: TestClient, db: Session, **changes) -> str:
    response = client.post("/api/characters", json=_goblin_payload(db, **changes))
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _skill_id(db: Session, name: str) -> str:
    return str(db.scalar(select(BaseSkill.id).where(BaseSkill.name == name)))


def _change_role(client: TestClient, character_id: str, role: str, user_id: str | None = None):
    return client.patch(f"/api/characters/{character_id}/role", json={"role": role, "user_id": user_id})


def test_npc_belongs_to_no_user(client: TestClient, db_session: Session) -> None:
    character = client.get(f"/api/characters/{_goblin(client, db_session)}").json()
    assert character["role"] == "npc"
    assert db_session.get(Character, UUID(character["id"])).user_id is None


def test_user_and_role_have_to_match(client: TestClient, db_session: Session) -> None:
    user_id = _create_user(client)
    assert client.post("/api/characters", json=_goblin_payload(db_session, user_id=user_id)).status_code == 422
    assert client.post("/api/characters", json=_goblin_payload(db_session, role="player")).status_code == 422
    assert client.post("/api/characters", json=_goblin_payload(db_session, role="monster")).status_code == 422


def test_npc_class_only_for_npcs(client: TestClient, db_session: Session) -> None:
    payload = _goblin_payload(db_session, role="player", user_id=_create_user(client))
    assert client.post("/api/characters", json=payload).json()["detail"] == "Unknown class_name"
    flags = {row["name"]: row["npcClass"] for row in client.get("/api/classes").json()}
    assert flags["Krieger"] is True
    assert [name for name, npc_class in flags.items() if npc_class] == ["Krieger"]


def test_wizard_gets_the_favored_class_bonuses_of_an_npc_class(client: TestClient, db_session: Session) -> None:
    race_id = str(db_session.scalar(select(BaseRace.id).where(BaseRace.name == "Goblin")))
    response = client.get(f"/api/favored-class-bonus-options?base_class_name=Krieger&race_id={race_id}")
    assert response.status_code == 200
    assert {"hp", "skill"} <= set(response.json()["options"])


def test_goblin_warrior_values(client: TestClient, db_session: Session) -> None:
    """Race and class of the Monsterhandbuch goblin, without its gear."""
    ranks = [{"skill_id": _skill_id(db_session, name), "ranks": 1} for name in ("Reiten", "Schwimmen")]
    sheet = client.get(f"/api/characters/{_goblin(client, db_session, skill_ranks=ranks)}").json()
    assert {a["key"]: a["score"] for a in sheet["abilities"]} == {"ST": 11, "GE": 15, "KO": 12, "IN": 10, "WE": 9, "CH": 6}
    assert {s["key"]: s["value"] for s in sheet["saves"]} == {"fort": "+3", "ref": "+2", "will": "-1"}
    skills = {s["label"]: int(s["value"]) for s in sheet["skills"]}
    assert (skills["Heimlichkeit"], skills["Reiten"], skills["Schwimmen"]) == (10, 10, 4)
    assert sheet["hp"]["max"] == 12  # favored class bonus included
    assert [(s["label"], s["range"]) for s in sheet["senses"]] == [("Dunkelsicht", "18 m")]


def test_goblinoid_makes_stealth_a_class_skill(client: TestClient, db_session: Session) -> None:
    ranks = [{"skill_id": _skill_id(db_session, "Heimlichkeit"), "ranks": 1}]
    sheet = client.get(f"/api/characters/{_goblin(client, db_session, skill_ranks=ranks)}").json()
    assert next(int(s["value"]) for s in sheet["skills"] if s["label"] == "Heimlichkeit") == 2 + 4 + 4 + 1 + 3


def test_krieger_is_proficient(client: TestClient, db_session: Session) -> None:
    sheet = _equip(client, _goblin(client, db_session), "hauptwaffe", "Kurzschwert")
    attack = next(a for a in sheet["weaponAttacks"] if a["name"].startswith("Kurzschwert"))
    assert attack["attackBonus"] in (2, "+2")


def test_lists_separate_players_and_opponents(client: TestClient, db_session: Session) -> None:
    player_id, npc_id = _character(client, db_session, "Kämpfer"), _goblin(client, db_session)
    players = {c["id"] for c in client.get("/api/campaigns/character-choices").json()}
    opponents = {c["id"]: c for c in client.get("/api/campaigns/opponent-choices").json()}
    assert player_id in players and npc_id not in players
    assert player_id not in opponents
    assert opponents[npc_id] == {
        "id": npc_id, "name": "Goblin", "role": "npc", "race": "Goblin", "classLabel": "Krieger 1",
    }
    assert _join(client, _campaign(client), npc_id).status_code == 422


def test_role_changes_with_companions_and_back(client: TestClient, db_session: Session) -> None:
    druide = _druide(client, db_session, 1)
    druide_id, companion_id = druide["id"], _companion(client, druide, "Wolf")["id"]
    user_id = str(db_session.get(Character, UUID(druide_id)).user_id)

    assert _change_role(client, druide_id, "npc").status_code == 200
    for character_id in (druide_id, companion_id):
        character = db_session.get(Character, UUID(character_id))
        assert (character.role, character.user_id) == ("npc", None)
    assert client.get(f"/api/users/{user_id}/characters").json() == []

    assert _change_role(client, druide_id, "player").status_code == 422
    assert _change_role(client, druide_id, "player", str(uuid4())).status_code == 422
    assert _change_role(client, druide_id, "player", user_id).status_code == 200
    assert {c["id"] for c in client.get(f"/api/users/{user_id}/characters").json()} == {druide_id, companion_id}


def test_role_is_fixed_during_a_campaign(client: TestClient, db_session: Session) -> None:
    character_id, campaign_id = _character(client, db_session, "Kämpfer"), _campaign(client)
    _join(client, campaign_id, character_id)
    assert _change_role(client, character_id, "npc").status_code == 409
    client.delete(f"/api/campaigns/{campaign_id}/characters/{character_id}")
    assert _change_role(client, character_id, "npc").status_code == 200


def test_npc_class_blocks_the_change_to_player(client: TestClient, db_session: Session) -> None:
    response = _change_role(client, _goblin(client, db_session), "player", _create_user(client))
    assert response.status_code == 422
    assert "Krieger" in response.json()["detail"]
