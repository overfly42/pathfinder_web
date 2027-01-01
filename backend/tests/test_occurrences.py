"""Occurrences of an NPC/monster in a campaign — roadmap slice 14, step 4
(`app/occurrences.py`): each has its own hit points, gear, effects and daily
usages, the character behind them stays untouched."""

from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    BaseClass,
    BaseClassSpell,
    Campaign,
    CampaignCharacter,
    Character,
    CharacterAbilityDamage,
    CharacterAbilityUsage,
    CharacterEffect,
    CharacterGear,
    CharacterSpellPreparation,
    CharacterSpellSlotUsage,
    CharacterWand,
)

from test_armor import _character, _item_id

STATE_MODELS = (
    CharacterAbilityDamage,
    CharacterAbilityUsage,
    CharacterEffect,
    CharacterGear,
    CharacterSpellPreparation,
    CharacterSpellSlotUsage,
    CharacterWand,
)


def _occurrences(db_session: Session, character_id: str, *names: str) -> list[str]:
    """There is no endpoint yet (step 6), so straight into the tables."""
    campaign = Campaign(name="Testkampagne")
    links = [CampaignCharacter(character_id=UUID(character_id), name=name) for name in names]
    campaign.memberships = links
    db_session.add(campaign)
    db_session.commit()
    ids = [str(link.id) for link in links]
    db_session.expunge_all()
    return [f"/api/occurrences/{link_id}" for link_id in ids]


def _sheet(client: TestClient, base: str) -> dict:
    response = client.get(base)
    assert response.status_code == 200, response.text
    return response.json()


def _call(client: TestClient, method: str, path: str, status: int = 200, **body) -> dict | None:
    response = client.request(method, path, json=body or None)
    assert response.status_code == status, response.text
    return response.json() if response.content else None


@pytest.fixture
def goblins(client: TestClient, db_session: Session) -> tuple[str, str, str]:
    """A fighter and two occurrences of it: (character, first, second)."""
    character_id = _character(client, db_session, "Kämpfer")
    first, second = _occurrences(db_session, character_id, "Goblin 1", "Goblin 2")
    return f"/api/characters/{character_id}", first, second


def test_occurrence_has_its_name_and_the_characters_values(client: TestClient, goblins: tuple[str, str, str]) -> None:
    character, first, second = (_sheet(client, base) for base in goblins)
    assert (first["name"], second["name"]) == ("Goblin 1", "Goblin 2")
    assert {**first, "name": character["name"]} == character


def test_hit_points_are_separate(client: TestClient, goblins: tuple[str, str, str]) -> None:
    character, first, second = goblins
    maximum = _sheet(client, character)["hp"]["max"]
    _call(client, "PATCH", f"{first}/hp", delta=-3)
    _call(client, "PATCH", f"{first}/hp", temporary_hit_points=4)
    _call(client, "PATCH", f"{character}/hp", delta=-1)
    assert _sheet(client, first)["hp"] == {"current": maximum - 3, "max": maximum, "temporary": 4}
    assert _sheet(client, second)["hp"] == {"current": maximum, "max": maximum, "temporary": 0}
    assert _sheet(client, character)["hp"] == {"current": maximum - 1, "max": maximum, "temporary": 0}


def test_gear_is_separate_and_counts_for_the_ac(client: TestClient, db_session: Session, goblins: tuple[str, str, str]) -> None:
    character, first, second = goblins
    before = _sheet(client, character)
    item_id = _item_id(client, "Kettenhemd")
    _call(client, "POST", f"{first}/gear", 201, item_id=item_id, quantity=1)
    _call(client, "PUT", f"{first}/slots/ruestung", item_id=item_id)
    assert _sheet(client, first)["armorClass"] > before["armorClass"]
    assert _sheet(client, character) == before
    assert _sheet(client, second)["gear"] == []

    # The same item for both others too, and removing one leaves the rest.
    _call(client, "POST", f"{second}/gear", 201, item_id=item_id, quantity=2)
    _call(client, "POST", f"{character}/gear", 201, item_id=item_id, quantity=3)
    _call(client, "DELETE", f"{first}/gear/{item_id}", 204)
    db_session.expunge_all()
    assert [[g["qty"] for g in _sheet(client, base)["gear"]] for base in goblins] == [[3], [], [2]]


def test_wands_are_separate(client: TestClient, db_session: Session, goblins: tuple[str, str, str]) -> None:
    character, first, second = goblins
    spell_id = str(db_session.scalar(select(BaseClassSpell.spell_id).where(BaseClassSpell.grade == 1)))
    _call(client, "POST", f"{first}/wands", 201, spell_id=spell_id)
    [wand] = _sheet(client, first)["wands"]
    assert client.patch(f"{character}/wands/{wand['id']}/use").status_code == 404
    _call(client, "PATCH", f"{first}/wands/{wand['id']}/use")
    assert _sheet(client, first)["wands"][0]["chargesRemaining"] == 49
    assert _sheet(client, character)["wands"] == _sheet(client, second)["wands"] == []


def test_effects_time_and_ability_damage_are_separate(
    client: TestClient, db_session: Session, goblins: tuple[str, str, str]
) -> None:
    character, first, second = goblins
    condition = next(c for c in client.get("/api/conditions").json() if c["name"] == "Erschüttert")
    for base, rounds in ((character, 5), (first, 2)):
        _call(
            client, "POST", f"{base}/effects", 201,
            source_type="condition", source_id=condition["id"], duration_remaining=rounds,
        )
    _call(client, "PUT", f"{first}/ability-damage", 204, ability="ST", kind="damage", amount=2)
    _call(client, "PUT", f"{character}/ability-damage", 204, ability="ST", kind="damage", amount=1)
    _call(client, "POST", f"{first}/advance-time", unit="round")
    db_session.expunge_all()

    def state(base: str) -> tuple[list[int], int]:
        sheet = _sheet(client, base)
        strength = next(a for a in sheet["abilities"] if a["key"] == "ST")
        return [e["durationRemaining"] for e in sheet["activeEffects"]], strength["damage"]

    assert [state(base) for base in goblins] == [([5], 1), ([1], 2), ([], 0)]

    # An effect can't be removed through somebody else.
    effect_id = _sheet(client, first)["activeEffects"][0]["id"]
    assert client.delete(f"{character}/effects/{effect_id}").status_code == 404
    _call(client, "DELETE", f"{first}/effects/{effect_id}", 204)
    db_session.expunge_all()
    _call(client, "POST", f"{first}/advance-time", unit="day")
    db_session.expunge_all()
    assert [state(base) for base in goblins] == [([5], 1), ([], 1), ([], 0)]


def test_daily_limit_is_separate(client: TestClient, db_session: Session) -> None:
    character_id = _character(client, db_session, "Entfesselter Barbar")
    character = f"/api/characters/{character_id}"
    first, second = _occurrences(db_session, character_id, "Räuber 1", "Räuber 2")
    rage = next(a for a in _sheet(client, character)["activatableClassAbilities"] if a["name"] == "Kampfrausch")
    for base in (character, first):
        _call(client, "POST", f"{base}/effects", 201, source_type="class_ability", source_id=rage["key"])
    for base in (character, first, first):
        _call(client, "POST", f"{base}/advance-time", unit="round")
    db_session.expunge_all()

    total = _sheet(client, character)["activeEffects"][0]["dailyLimitTotal"]
    used = [total - _sheet(client, base)["activeEffects"][0]["dailyLimitRemaining"] for base in (character, first)]
    assert used == [1, 2]

    # What follows the rage (Erschöpft) belongs to the same occurrence.
    effect_id = _sheet(client, first)["activeEffects"][0]["id"]
    _call(client, "DELETE", f"{first}/effects/{effect_id}", 204)
    db_session.expunge_all()
    names = [[e["name"] for e in _sheet(client, base)["activeEffects"]] for base in (character, first, second)]
    assert names == [["Kampfrausch"], ["Erschöpft"], []]


def test_prepared_spells_are_separate(client: TestClient, db_session: Session) -> None:
    character_id = _character(client, db_session, "Kleriker")
    character = f"/api/characters/{character_id}"
    first, second = _occurrences(db_session, character_id, "Priester 1", "Priester 2")
    class_id = str(db_session.scalar(select(BaseClass.id).where(BaseClass.name == "Kleriker")))
    spell_id = str(
        db_session.scalar(
            select(BaseClassSpell.spell_id).where(BaseClassSpell.base_class_id == UUID(class_id), BaseClassSpell.grade == 0)
        )
    )
    for base in (character, first):
        _call(client, "POST", f"{base}/spells/{spell_id}/prepare", base_class_id=class_id)
    _call(client, "POST", f"{first}/spells/{spell_id}/cast", base_class_id=class_id)
    db_session.expunge_all()
    assert client.post(f"{second}/spells/{spell_id}/cast", json={"base_class_id": class_id}).status_code == 422
    assert client.delete(f"{first}/spells/{spell_id}/prepare", params={"base_class_id": class_id}).status_code == 204
    db_session.expunge_all()
    rows = db_session.scalars(select(CharacterSpellPreparation)).all()
    assert [(row.campaign_character_id, row.prepared_count) for row in rows] == [(None, 1)]


def test_spontaneous_slots_are_separate(client: TestClient, db_session: Session) -> None:
    """The slot pool is queried directly, not through a collection."""
    from app.occurrences import Occurrence
    from app.rules.spells import consume_spontaneous_slot, remaining_spontaneous_slots_by_grade

    character_id = _character(client, db_session, "Hexenmeister")
    _occurrences(db_session, character_id, "Hexer 1", "Hexer 2")
    class_id = db_session.scalar(select(BaseClass.id).where(BaseClass.name == "Hexenmeister"))
    character = db_session.get(Character, UUID(character_id))
    links = db_session.scalars(select(CampaignCharacter).order_by(CampaignCharacter.name)).all()
    played = [character, *(Occurrence(link) for link in links)]

    def remaining() -> list[int]:
        return [remaining_spontaneous_slots_by_grade(db_session, p, class_id, 1, 0)[1] for p in played]

    full = remaining()[0]
    for who in (played[0], played[1], played[1]):
        consume_spontaneous_slot(db_session, who, class_id, 1)
        db_session.flush()
    assert remaining() == [full - 1, full - 2, full]


def test_only_play_is_possible(client: TestClient, goblins: tuple[str, str, str]) -> None:
    """Nothing lasting: no level-up, renaming or deleting through an occurrence."""
    _, first, _ = goblins
    assert client.post(f"{first}/level-up", json={}).status_code == 404
    assert client.patch(first, json={"name": "X"}).status_code == 405
    assert client.delete(first).status_code == 405


def test_unknown_ids(client: TestClient, db_session: Session) -> None:
    for base in ("/api/occurrences", "/api/characters"):
        assert client.patch(f"{base}/{uuid4()}/hp", json={"delta": 1}).status_code == 404
        assert client.patch(f"{base}/kein-uuid/hp", json={"delta": 1}).status_code == 422
    # A player character's membership isn't an occurrence.
    character_id = _character(client, db_session, "Kämpfer")
    campaign_id = client.post("/api/campaigns", json={"name": "Runde"}).json()["id"]
    client.post(f"/api/campaigns/{campaign_id}/characters", json={"character_ids": [character_id]})
    membership = db_session.scalars(select(CampaignCharacter)).one()
    assert client.get(f"/api/occurrences/{membership.id}").status_code == 404


def test_occurrence_cannot_change_the_character(db_session: Session) -> None:
    from app.occurrences import Occurrence

    with pytest.raises(AttributeError):
        Occurrence(CampaignCharacter(name="Goblin")).user_id = uuid4()


def test_occurrences_stay_out_of_the_player_characters(
    client: TestClient, db_session: Session, goblins: tuple[str, str, str]
) -> None:
    character_id = goblins[0].rsplit("/", 1)[1]
    [campaign] = client.get("/api/campaigns").json()
    overview = client.get(f"/api/campaigns/{campaign['id']}/overview").json()
    assert overview["characters"] == overview["formerCharacters"] == []
    [choice] = client.get("/api/campaigns/character-choices").json()
    assert (choice["id"], choice["campaign"]) == (character_id, None)
    assert client.delete(f"/api/campaigns/{campaign['id']}/characters/{character_id}").status_code == 404


def _fill_every_table(client: TestClient, db_session: Session, base: str) -> None:
    """Puts a row into each state table, with an entry in the child table of gear."""
    link = db_session.get(CampaignCharacter, UUID(base.rsplit("/", 1)[1]))
    spell = db_session.scalars(select(BaseClassSpell).where(BaseClassSpell.grade == 1)).first()
    item_id = _item_id(client, "Langschwert")
    _call(client, "POST", f"{base}/gear", 201, item_id=item_id, quantity=1)
    ability_id = client.get("/api/weapon-abilities").json()[0]["id"]
    _call(client, "PATCH", f"{base}/gear/{item_id}", special_ability_ids=[ability_id])
    link.wands.append(CharacterWand(spell_id=spell.spell_id))
    link.effects.append(CharacterEffect(source_type="custom", source_id=uuid4(), custom_name="Gift"))
    link.ability_usages.append(CharacterAbilityUsage(source_type="feat", source_id=uuid4(), used_today=1))
    link.ability_damage.append(CharacterAbilityDamage(ability="ST", kind="damage", amount=1))
    link.spell_preparations.append(
        CharacterSpellPreparation(base_class_id=spell.base_class_id, spell_id=spell.spell_id, slot_grade=1)
    )
    link.spell_slot_usages.append(CharacterSpellSlotUsage(base_class_id=spell.base_class_id, grade=1, used_today=1))
    db_session.commit()
    for model in STATE_MODELS:
        assert db_session.scalars(select(model).where(model.campaign_character_id == link.id)).all(), model
    db_session.expunge_all()


@pytest.mark.parametrize("delete", ["campaign", "character"])
def test_deleting_removes_the_occurrences_rows(
    client: TestClient, db_session: Session, goblins: tuple[str, str, str], delete: str
) -> None:
    character, first, _ = goblins
    _call(client, "PUT", f"{character}/ability-damage", 204, ability="ST", kind="damage", amount=1)
    _fill_every_table(client, db_session, first)
    [campaign] = client.get("/api/campaigns").json()
    _call(client, "DELETE", character if delete == "character" else f"/api/campaigns/{campaign['id']}", 204)
    db_session.expunge_all()
    for model in STATE_MODELS:
        assert db_session.scalars(select(model).where(model.campaign_character_id.is_not(None))).all() == [], model
    kept = db_session.scalars(select(CharacterAbilityDamage)).all()
    assert len(kept) == (0 if delete == "character" else 1)


def test_database_keeps_rows_consistent(client: TestClient, db_session: Session, goblins: tuple[str, str, str]) -> None:
    character_id, link_id = (UUID(base.rsplit("/", 1)[1]) for base in goblins[:2])
    other_id = UUID(_character(client, db_session, "Kämpfer"))

    def damage(character: UUID, link: UUID | None) -> CharacterAbilityDamage:
        return CharacterAbilityDamage(
            character_id=character, campaign_character_id=link, ability="ST", kind="damage", amount=1
        )

    db_session.add_all([damage(character_id, None), damage(character_id, link_id)])
    db_session.flush()
    for wrong in (
        damage(character_id, None),  # a second own row, despite the empty link
        damage(character_id, link_id),
        damage(other_id, link_id),  # another character's occurrence
    ):
        with pytest.raises(IntegrityError), db_session.begin_nested():
            db_session.add(wrong)
            db_session.flush()
