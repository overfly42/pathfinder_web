"""Campaigns and the game master's overview — roadmap slice 14, step 3
(`app/campaigns.py`, `routers/campaigns.py`)."""

from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import CampaignCharacter, Character

from test_armor import _character
from test_companions import _companion, _druide


def _campaign(client: TestClient, name: str = "Zorn der Wälder") -> str:
    response = client.post("/api/campaigns", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _join(client: TestClient, campaign_id: str, *character_ids: str):
    return client.post(f"/api/campaigns/{campaign_id}/characters", json={"character_ids": list(character_ids)})


def _overview(client: TestClient, campaign_id: str) -> dict:
    response = client.get(f"/api/campaigns/{campaign_id}/overview")
    assert response.status_code == 200, response.text
    return response.json()


def _member_ids(client: TestClient, campaign_id: str) -> set[str]:
    return {character["id"] for character in _overview(client, campaign_id)["characters"]}


def test_create_rename_list_and_delete(client: TestClient) -> None:
    campaign_id = _campaign(client, "  Alt  ")
    assert client.patch(f"/api/campaigns/{campaign_id}", json={"name": "Neu"}).json() == {"id": campaign_id, "name": "Neu"}
    assert client.get("/api/campaigns").json() == [{"id": campaign_id, "name": "Neu"}]
    assert client.delete(f"/api/campaigns/{campaign_id}").status_code == 204
    assert client.get("/api/campaigns").json() == []
    assert client.get(f"/api/campaigns/{campaign_id}/overview").status_code == 404


@pytest.mark.parametrize("name", ["", "   ", "x" * 256])
def test_invalid_name_is_rejected(client: TestClient, name: str) -> None:
    assert client.post("/api/campaigns", json={"name": name}).status_code == 422


def test_overview_shows_the_sheets_values(client: TestClient, db_session: Session) -> None:
    character_id = _character(client, db_session, "Kämpfer")
    campaign_id = _campaign(client)
    assert _join(client, campaign_id, character_id).status_code == 204
    client.patch(f"/api/characters/{character_id}/hp", json={"delta": -3, "temporary_hit_points": 0})
    client.patch(f"/api/characters/{character_id}/hp", json={"temporary_hit_points": 5})

    sheet = client.get(f"/api/characters/{character_id}").json()
    [card] = _overview(client, campaign_id)["characters"]
    for key in ("name", "hp", "armorClass", "armorClassTouch", "armorClassFlatFooted", "initiative", "saves", "senses"):
        assert card[key] == sheet[key]
    assert card["hp"]["current"] == card["hp"]["max"] - 3
    assert card["hp"]["temporary"] == 5
    assert card["perception"] == next(s["value"] for s in sheet["skills"] if s["label"] == "Wahrnehmung")
    assert card["classLabel"] == "Kämpfer 1"
    assert card["companions"] == []


def test_overview_shows_active_effects_with_their_duration(client: TestClient, db_session: Session) -> None:
    character_id = _character(client, db_session, "Kämpfer")
    campaign_id = _campaign(client)
    _join(client, campaign_id, character_id)
    condition = next(c for c in client.get("/api/conditions").json() if c["name"] == "Erschüttert")
    response = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "condition", "source_id": condition["id"], "duration_remaining": 4},
    )
    assert response.status_code == 201, response.text
    [effect] = _overview(client, campaign_id)["characters"][0]["activeEffects"]
    assert (effect["name"], effect["durationRemaining"]) == ("Erschüttert", 4)


def test_companions_come_with_their_master(client: TestClient, db_session: Session) -> None:
    master = _druide(client, db_session, 1)
    wolf = _companion(client, master, "Wolf")
    campaign_id = _campaign(client)
    assert _join(client, campaign_id, wolf["id"]).status_code == 422
    assert _join(client, campaign_id, master["id"]).status_code == 204
    [card] = _overview(client, campaign_id)["characters"]
    assert [(c["id"], c["hp"], c["armorClass"]) for c in card["companions"]] == [
        (wolf["id"], wolf["hp"], wolf["armorClass"])
    ]
    assert wolf["id"] not in {choice["id"] for choice in client.get("/api/campaigns/character-choices").json()}


def test_only_one_campaign_at_a_time_and_history_stays(client: TestClient, db_session: Session) -> None:
    character_id = _character(client, db_session, "Kämpfer")
    other_id = _character(client, db_session, "Magier")
    first, second = _campaign(client, "Erste"), _campaign(client, "Zweite")
    assert _join(client, first, character_id).status_code == 204

    choices = {c["id"]: c for c in client.get("/api/campaigns/character-choices").json()}
    assert choices[character_id]["campaign"] == {"id": first, "name": "Erste"}
    assert choices[other_id]["campaign"] is None
    assert choices[other_id]["userName"] == "Anna"

    # All or none: the free character isn't added either.
    response = _join(client, second, other_id, character_id)
    assert response.status_code == 409
    assert "Erste" in response.json()["detail"]
    db_session.expunge_all()  # the real app gives every request its own session
    assert _member_ids(client, second) == set()

    assert client.delete(f"/api/campaigns/{first}/characters/{character_id}").status_code == 204
    assert client.delete(f"/api/campaigns/{first}/characters/{character_id}").status_code == 404
    assert _join(client, second, character_id).status_code == 204
    db_session.expunge_all()
    overview = _overview(client, first)
    assert overview["characters"] == []
    assert [former["id"] for former in overview["formerCharacters"]] == [character_id]


def test_rejoining_adds_a_row_and_is_no_longer_former(client: TestClient, db_session: Session) -> None:
    character_id = _character(client, db_session, "Kämpfer")
    campaign_id = _campaign(client)
    _join(client, campaign_id, character_id)
    client.delete(f"/api/campaigns/{campaign_id}/characters/{character_id}")
    assert _join(client, campaign_id, character_id).status_code == 204
    db_session.expunge_all()
    assert _member_ids(client, campaign_id) == {character_id}
    assert _overview(client, campaign_id)["formerCharacters"] == []
    assert len(db_session.scalars(select(CampaignCharacter)).all()) == 2


def test_database_refuses_a_second_open_membership(client: TestClient, db_session: Session) -> None:
    character_id = _character(client, db_session, "Kämpfer")
    _join(client, _campaign(client, "Erste"), character_id)
    second = _campaign(client, "Zweite")
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(CampaignCharacter(campaign_id=UUID(second), character_id=UUID(character_id)))
        db_session.flush()


def test_deleting_keeps_the_other_side(client: TestClient, db_session: Session) -> None:
    kept, deleted = _character(client, db_session, "Kämpfer"), _character(client, db_session, "Magier")
    campaign_id = _campaign(client)
    _join(client, campaign_id, kept, deleted)
    db_session.expunge_all()
    assert client.delete(f"/api/characters/{deleted}").status_code == 204
    db_session.expunge_all()
    assert _member_ids(client, campaign_id) == {kept}
    assert client.delete(f"/api/campaigns/{campaign_id}").status_code == 204
    db_session.expunge_all()
    assert db_session.get(Character, UUID(kept)) is not None
    assert db_session.scalars(select(CampaignCharacter)).all() == []
