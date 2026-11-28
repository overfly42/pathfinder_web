"""A character's languages (roadmap slice 12): automatic languages, slot
counts and pools (`rules/languages.py`), picking and removing via
`/api/characters/{id}/languages`."""

from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import BaseLanguage, BaseSkill, Character, CharacterLanguage, CharacterLevel, CharacterSkillRank
from app.rules.languages import KOSMOPOLIT, SPRACHENMEISTER, ZUNGEN, LanguageInputs, language_slots

from test_characters import _character_payload, _create_user, _elf_race_id, _human_race_id


def _create(
    client: TestClient,
    db_session: Session,
    race_id: str,
    class_name: str = "Kämpfer",
    level: int = 1,
    options: dict | None = None,
    **extra,
) -> str:
    selection: dict = {"class_name": class_name, "level": level}
    if options:
        selection["options"] = options
    payload = _character_payload(_create_user(client), race_id, db_session, classes=[selection], **extra)
    response = client.post("/api/characters", json=payload)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _set_int(db_session: Session, character_id: str, score: int) -> None:
    db_session.get(Character, UUID(character_id)).ability_score_in = score
    db_session.flush()


def _languages(client: TestClient, character_id: str) -> dict:
    response = client.get(f"/api/characters/{character_id}/languages")
    assert response.status_code == 200, response.text
    return response.json()


def _slot(body: dict, key: str) -> dict | None:
    return next((slot for slot in body["slots"] if slot["key"] == key), None)


def _language_id(db_session: Session, name: str) -> str:
    return str(db_session.scalars(select(BaseLanguage).where(BaseLanguage.name == name)).one().id)


def _choose(client: TestClient, character_id: str, slot: str, language_id: str):
    return client.post(f"/api/characters/{character_id}/languages", json={"slot": slot, "language_id": language_id})


def _names(items: list[dict]) -> set[str]:
    return {item["name"] for item in items}


def test_elf_bonus_languages_from_creation_int(client: TestClient, db_session: Session) -> None:
    character_id = _create(client, db_session, _elf_race_id(client, db_session))
    _set_int(db_session, character_id, 14)  # +2 Elf -> 16, mod +3

    body = _languages(client, character_id)
    assert _names(body["automatic"]) == {"Gemeinsprache", "Elfisch"}
    int_slot = _slot(body, "int_bonus")
    assert int_slot["count"] == 3 and int_slot["open"] == 3
    assert _names(int_slot["options"]) == {
        "Celestisch", "Drakonisch", "Gnoll", "Gnomisch", "Goblinisch", "Orkisch", "Sylvanisch"
    }
    assert body["openTotal"] == 3

    assert _choose(client, character_id, "int_bonus", _language_id(db_session, "Zwergisch")).status_code == 400
    assert _choose(client, character_id, "int_bonus", _language_id(db_session, "Elfisch")).status_code == 409
    assert _choose(client, character_id, "nope", _language_id(db_session, "Orkisch")).status_code == 404

    for name in ("Sylvanisch", "Orkisch", "Gnomisch"):
        response = _choose(client, character_id, "int_bonus", _language_id(db_session, name))
        assert response.status_code == 200, response.text
    body = response.json()
    assert _slot(body, "int_bonus")["open"] == 0
    assert "Sylvanisch" not in _names(_slot(body, "int_bonus")["options"])
    assert {"Sylvanisch", "Orkisch", "Gnomisch", "Elfisch"} <= _names(body["all"])
    assert _choose(client, character_id, "int_bonus", _language_id(db_session, "Drakonisch")).status_code == 409

    removed = client.delete(f"/api/characters/{character_id}/languages/{_language_id(db_session, 'Orkisch')}")
    assert removed.status_code == 200, removed.text
    assert _slot(removed.json(), "int_bonus")["open"] == 1
    orkisch_url = f"/api/characters/{character_id}/languages/{_language_id(db_session, 'Orkisch')}"
    assert client.delete(orkisch_url).status_code == 404


def test_later_int_increase_grants_no_bonus_language(client: TestClient, db_session: Session) -> None:
    """Decided 2026-11-22: only the IN modifier at creation counts."""
    character_id = _create(client, db_session, _elf_race_id(client, db_session), level=4)
    _set_int(db_session, character_id, 15)  # +2 Elf -> 17, mod +3
    level_four = db_session.scalars(
        select(CharacterLevel).where(CharacterLevel.character_id == UUID(character_id), CharacterLevel.level == 4)
    ).one()
    level_four.ability_increase = "IN"  # -> 18 on the sheet, mod +4
    db_session.flush()

    assert _slot(_languages(client, character_id), "int_bonus")["count"] == 3


def test_low_int_has_no_bonus_slot(client: TestClient, db_session: Session) -> None:
    character_id = _create(client, db_session, _human_race_id(client, db_session), flex_ability="ST")
    body = _languages(client, character_id)  # IN 10, mod 0
    assert _names(body["automatic"]) == {"Gemeinsprache"}
    assert body["slots"] == [] and body["openTotal"] == 0


def test_human_picks_any_open_language_and_druide_gets_druidisch(client: TestClient, db_session: Session) -> None:
    character_id = _create(
        client, db_session, _human_race_id(client, db_session), class_name="Druide", flex_ability="IN", alignment="N"
    )  # IN 10 + 2 flex -> 12, mod +1
    body = _languages(client, character_id)
    assert _names(body["automatic"]) == {"Gemeinsprache", "Druidisch"}
    options = _names(_slot(body, "int_bonus")["options"])
    assert {"Sylvanisch", "Zwergisch", "Felin"} <= options
    assert "Druidisch" not in options and "Gemeinsprache" not in options


def test_sprachenkunde_ranks_open_any_language(client: TestClient, db_session: Session) -> None:
    character_id = _create(client, db_session, _elf_race_id(client, db_session))
    level = db_session.scalars(select(CharacterLevel).where(CharacterLevel.character_id == UUID(character_id))).first()
    sprachenkunde = db_session.scalars(select(BaseSkill).where(BaseSkill.name == "Sprachenkunde")).one()
    db_session.add(CharacterSkillRank(level_id=level.id, skill_id=sprachenkunde.id, ranks=1))
    db_session.flush()

    slot = _slot(_languages(client, character_id), "linguistics")
    assert slot["count"] == 1
    assert "Zwergisch" in _names(slot["options"])  # not on the Elf's own list
    assert "Druidisch" not in _names(slot["options"])
    assert _choose(client, character_id, "linguistics", _language_id(db_session, "Zwergisch")).status_code == 200


def test_shrunk_slot_shows_overfilled_and_delete_cascades(client: TestClient, db_session: Session) -> None:
    character_id = _create(client, db_session, _elf_race_id(client, db_session))
    _set_int(db_session, character_id, 12)  # 14, mod +2
    for name in ("Sylvanisch", "Orkisch"):
        assert _choose(client, character_id, "int_bonus", _language_id(db_session, name)).status_code == 200
    _set_int(db_session, character_id, 10)  # 12, mod +1
    slot = _slot(_languages(client, character_id), "int_bonus")
    assert slot["overfilled"] == 1 and slot["open"] == 0

    assert client.delete(f"/api/characters/{character_id}").status_code == 204
    remaining = select(CharacterLanguage).where(CharacterLanguage.character_id == UUID(character_id))
    assert db_session.scalars(remaining).all() == []


def test_mystiker_curse_zungen_adds_a_second_language_at_level_five(client: TestClient, db_session: Session) -> None:
    elf = _elf_race_id(client, db_session)

    def zungen_slot(level: int) -> dict:
        character_id = _create(client, db_session, elf, "Mystiker", level, {"curse": ["Zungen"]})
        return _slot(_languages(client, character_id), f"class_ability:{ZUNGEN}")

    first = zungen_slot(1)
    assert first["label"] == "Zungen" and first["count"] == 1
    assert _names(first["options"]) == {
        "Abyssisch", "Aklo", "Aqual", "Aural", "Celestisch", "Ignal", "Infernalisch", "Terral"
    }
    assert zungen_slot(5)["count"] == 2


def test_slot_handlers_for_feats_and_racial_traits() -> None:
    gemeinsprache, zwergisch = UUID(int=1), UUID(int=2)
    inputs = LanguageInputs(
        creation_int=10,
        linguistics_ranks=2,
        feat_pick_counts={KOSMOPOLIT: 1},
        trait_ids=frozenset(),
        race_ability_ids=frozenset({SPRACHENMEISTER}),
        open_languages={gemeinsprache: "Gemeinsprache", zwergisch: "Zwergisch"},
        race_bonus_pool=frozenset(),
    )
    slots = {slot.label: slot.count for slot in language_slots(inputs)}
    assert slots == {"Sprachenkunde": 2, "Kosmopolit": 2, "Sprachenmeister": 2}


def test_catalog_endpoint_lists_languages(client: TestClient) -> None:
    body = client.get("/api/languages").json()
    druidisch = next(item for item in body if item["name"] == "Druidisch")
    assert druidisch["isSecret"] is True
