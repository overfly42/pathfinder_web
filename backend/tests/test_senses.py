"""Senses on the sheet (`rules/senses.py`): Dunkelsicht, Dämmersicht and
Geruchssinn from race abilities and companion/familiar species."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from test_characters import _character_payload, _create_user, _human_race_id, _race_id
from test_companions import _companion, _druide
from test_familiars import _familiar, _magier


def _sheet(client: TestClient, db_session: Session, race: str, **overrides) -> dict:
    payload = _character_payload(_create_user(client), _race_id(client, db_session, race), db_session, **overrides)
    response = client.post("/api/characters", json=payload)
    assert response.status_code == 201, response.text
    return client.get(f"/api/characters/{response.json()['id']}").json()


def _senses(sheet: dict) -> dict[str, dict]:
    return {sense["label"]: sense for sense in sheet["senses"]}


def test_halbork_has_darkvision_18_m(client: TestClient, db_session: Session) -> None:
    sheet = _sheet(client, db_session, "Halb-Ork", flex_ability="ST")
    assert sheet["senses"] == [
        {"key": "darkvision", "label": "Dunkelsicht", "range": "18 m", "note": None, "sources": ["Dunkelsicht"]}
    ]
    darkvision = next(a for a in sheet["raceAbilities"] if a["name"] == "Dunkelsicht")
    assert darkvision["hasHandler"] is True


def test_gesteigerte_dunkelsicht_replaces_the_range(client: TestClient, db_session: Session) -> None:
    sheet = _sheet(client, db_session, "Halb-Ork", flex_ability="ST", alt_traits=["Gesteigerte Dunkelsicht"])
    darkvision = _senses(sheet)["Dunkelsicht"]
    assert darkvision["range"] == "27 m"
    assert darkvision["sources"] == ["Gesteigerte Dunkelsicht"]
    assert len(sheet["senses"]) == 1


def test_elf_low_light_vision_or_light_sensitive_darkvision(client: TestClient, db_session: Session) -> None:
    elf = _sheet(client, db_session, "Elf")
    assert elf["senses"] == [
        {"key": "low_light_vision", "label": "Dämmersicht", "range": None, "note": None, "sources": ["Dämmersicht"]}
    ]
    alt = _sheet(client, db_session, "Elf", alt_traits=["Dunkelsicht"])
    assert [(s["label"], s["range"], s["note"]) for s in alt["senses"]] == [("Dunkelsicht", "18 m", "lichtempfindlich")]


def test_human_has_no_senses(client: TestClient, db_session: Session) -> None:
    payload = _character_payload(_create_user(client), _human_race_id(client, db_session), db_session)
    payload["flex_ability"] = "ST"
    response = client.post("/api/characters", json=payload)
    assert response.status_code == 201, response.text
    assert client.get(f"/api/characters/{response.json()['id']}").json()["senses"] == []


def test_grizzly_companion_has_low_light_vision_and_scent(client: TestClient, db_session: Session) -> None:
    bear = _companion(client, _druide(client, db_session, 7), "Grizzlybär")
    assert [(s["label"], s["range"]) for s in bear["senses"]] == [("Dämmersicht", None), ("Geruchssinn", None)]


def test_falcon_familiar_has_low_light_vision(client: TestClient, db_session: Session) -> None:
    falcon = _familiar(client, _magier(client, db_session, 7), "Falke")
    assert [s["label"] for s in falcon["senses"]] == ["Dämmersicht"]

