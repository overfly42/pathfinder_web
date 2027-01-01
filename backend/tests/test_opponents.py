"""NPCs, monsters and prepared encounters in a campaign — roadmap slice 14,
step 6 (`routers/campaigns.py`, `app/occurrences.py`)."""

from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    BaseItem,
    BaseWeaponSpecialAbility,
    BaseClass,
    BaseClassSpell,
    CampaignCharacter,
    Character,
    CharacterGear,
    CharacterGearSpecialAbility,
    CharacterSpellPreparation,
    CharacterWand,
)
from app.occurrences import numbered_names
from app.seed.monster_seed import seed_monsters

from test_armor import _character
from test_campaigns import _campaign, _overview


@pytest.fixture
def campaign(client: TestClient) -> str:
    return f"/api/campaigns/{_campaign(client)}"


@pytest.fixture
def goblin(db_session: Session) -> str:
    seed_monsters(db_session)
    return str(db_session.scalar(select(Character.id).where(Character.name == "Goblin")))


def _call(client: TestClient, method: str, path: str, status: int = 204, **body):
    response = client.request(method, path, json=body or None)
    assert response.status_code == status, response.text
    return response.json() if response.content else None


def _add(client: TestClient, campaign: str, character_id: str, count: int = 1, encounter_id=None, status: int = 204):
    selection = [{"character_id": character_id, "count": count}]
    return _call(client, "POST", f"{campaign}/opponents", status, opponents=selection, encounter_id=encounter_id)


def _encounter(client: TestClient, campaign: str, name: str = "Angriff auf den Marktplatz") -> str:
    return _call(client, "POST", f"{campaign}/encounters", 201, name=name)["id"]


def _view(client: TestClient, db_session: Session, campaign: str) -> dict:
    db_session.expire_all()
    return _overview(client, campaign.rsplit("/", 1)[1])


def _states(view: dict) -> dict:
    return {o["name"]: o["state"] for o in view["opponents"]}


@pytest.mark.parametrize(
    ("existing", "count", "expected"),
    [
        ([], 1, ["Goblin"]),
        ([], 2, ["Goblin 1", "Goblin 2"]),
        (["Goblin"], 1, ["Goblin 2"]),
        (["Goblin 1", "Goblin 9"], 2, ["Goblin 10", "Goblin 11"]),
        (["Goblinhund 7", "Alter Goblin 3"], 1, ["Goblin"]),
    ],
)
def test_names(existing: list[str], count: int, expected: list[str]) -> None:
    assert numbered_names("Goblin", existing, count) == expected


def test_opponents_are_listed_with_their_sheets_values(
    client: TestClient, db_session: Session, campaign: str, goblin: str
) -> None:
    _add(client, campaign, goblin, 11)
    view = _view(client, db_session, campaign)
    assert [o["name"] for o in view["opponents"]] == [f"Goblin {n}" for n in range(1, 12)]
    assert view["characters"] == view["formerCharacters"] == []

    first, second = view["opponents"][:2]
    assert (first["role"], first["characterId"], first["state"], first["encounterId"]) == ("monster", goblin, "prepared", None)
    sheet = client.get(f"/api/occurrences/{first['id']}").json()
    assert first == {**first, **{k: sheet[k] for k in ("name", "hp", "armorClass", "initiative", "saves", "senses")}}

    client.patch(f"/api/occurrences/{first['id']}/hp", json={"delta": -4})
    after = _view(client, db_session, campaign)["opponents"]
    assert after[0]["hp"]["current"] == first["hp"]["current"] - 4
    assert after[1]["hp"] == second["hp"]


def test_only_npcs_and_monsters(client: TestClient, db_session: Session, campaign: str, goblin: str) -> None:
    player = _character(client, db_session, "Kämpfer")
    _add(client, campaign, player, status=422)
    _add(client, campaign, str(uuid4()), status=422)
    _add(client, campaign, goblin, count=0, status=422)
    _add(client, campaign, goblin, encounter_id=str(uuid4()), status=404)
    assert _view(client, db_session, campaign)["opponents"] == []


def test_copies_gear_wands_and_prepared_spells(client: TestClient, db_session: Session, campaign: str, goblin: str) -> None:
    """A later change on either side doesn't reach the other."""
    original = db_session.get(Character, UUID(goblin))
    weapon = next(g for g in original.gear if g.equipped_slot == "hauptwaffe")
    ability_id = db_session.scalar(select(BaseWeaponSpecialAbility.id).limit(1))
    weapon.enhancement = 2
    weapon.special_abilities = [CharacterGearSpecialAbility(ability_id=ability_id)]
    magier = db_session.scalar(select(BaseClass).where(BaseClass.name == "Magier"))
    spell_id = db_session.scalar(select(BaseClassSpell.spell_id).where(BaseClassSpell.base_class_id == magier.id).limit(1))
    original.wands = [CharacterWand(spell_id=spell_id, charges_remaining=7)]
    original.spell_preparations = [
        CharacterSpellPreparation(base_class_id=magier.id, spell_id=spell_id, slot_grade=0, prepared_count=2, used_count=1)
    ]
    original.damage_taken = 3
    db_session.commit()
    worn = {(g.item_id, g.quantity, g.equipped_slot, g.enhancement) for g in original.gear}

    _add(client, campaign, goblin)
    db_session.expire_all()
    link = db_session.scalar(select(CampaignCharacter).where(CampaignCharacter.name == "Goblin"))
    assert {(g.item_id, g.quantity, g.equipped_slot, g.enhancement) for g in link.gear} == worn
    copied = next(g for g in link.gear if g.equipped_slot == "hauptwaffe")
    assert [a.ability_id for a in copied.special_abilities] == [ability_id]
    assert [(w.spell_id, w.charges_remaining) for w in link.wands] == [(spell_id, 7)]
    assert [(p.prepared_count, p.used_count) for p in link.spell_preparations] == [(2, 0)]
    assert (link.damage_taken, link.effects) == (0, [])

    dagger = db_session.scalar(select(BaseItem.id).where(BaseItem.name == "Dolch"))
    client.post(f"/api/characters/{goblin}/gear", json={"item_id": str(dagger), "quantity": 1})
    sheet = client.get(f"/api/occurrences/{link.id}").json()
    assert "Dolch" not in {g["name"] for g in sheet["gear"]}


def test_encounter_sets_its_opponents_state(client: TestClient, db_session: Session, campaign: str, goblin: str) -> None:
    encounter_id = _encounter(client, campaign)
    path = f"{campaign}/encounters/{encounter_id}"
    _add(client, campaign, goblin)
    _add(client, campaign, goblin, 2, encounter_id)
    assert _call(client, "PATCH", path, 200, state="active")["state"] == "active"
    view = _view(client, db_session, campaign)
    assert [(e["id"], e["name"], e["state"]) for e in view["encounters"]] == [
        (encounter_id, "Angriff auf den Marktplatz", "active")
    ]
    assert _states(view) == {"Goblin": "prepared", "Goblin 2": "active", "Goblin 3": "active"}

    # One on its own; renaming the encounter leaves it alone.
    second = view["opponents"][1]["id"]
    _call(client, "PATCH", f"{campaign}/opponents", opponent_ids=[second], state="done")
    _call(client, "PATCH", path, 200, name="Marktplatz")
    _add(client, campaign, goblin, 1, encounter_id)
    view = _view(client, db_session, campaign)
    assert view["encounters"][0]["name"] == "Marktplatz"
    assert _states(view) == {"Goblin": "prepared", "Goblin 2": "done", "Goblin 3": "active", "Goblin 4": "active"}


def test_assigning_to_an_encounter(client: TestClient, db_session: Session, campaign: str, goblin: str) -> None:
    encounter_id = _encounter(client, campaign)
    _call(client, "PATCH", f"{campaign}/encounters/{encounter_id}", 200, state="active")
    _add(client, campaign, goblin, 2)
    ids = [o["id"] for o in _view(client, db_session, campaign)["opponents"]]

    _call(client, "PATCH", f"{campaign}/opponents", opponent_ids=ids, encounter_id=encounter_id)
    view = _view(client, db_session, campaign)
    assert {(o["encounterId"], o["state"]) for o in view["opponents"]} == {(encounter_id, "active")}

    _call(client, "PATCH", f"{campaign}/opponents", opponent_ids=ids[:1], encounter_id=None)
    view = _view(client, db_session, campaign)
    assert [(o["encounterId"], o["state"]) for o in view["opponents"]] == [(None, "active"), (encounter_id, "active")]

    _call(client, "PATCH", f"{campaign}/opponents", 404, opponent_ids=[ids[0], str(uuid4())], state="done")
    assert set(_states(_view(client, db_session, campaign)).values()) == {"active"}


def test_one_active_encounter_per_campaign(client: TestClient, db_session: Session, campaign: str) -> None:
    first, second = (_encounter(client, campaign, name) for name in ("Eins", "Zwei"))
    _call(client, "PATCH", f"{campaign}/encounters/{first}", 200, state="active")
    _call(client, "PATCH", f"{campaign}/encounters/{second}", 409, state="active")
    _call(client, "PATCH", f"{campaign}/encounters/{first}", 200, state="done")
    _call(client, "PATCH", f"{campaign}/encounters/{second}", 200, state="active")


def test_deleting(client: TestClient, db_session: Session, campaign: str, goblin: str) -> None:
    encounter_id = _encounter(client, campaign)
    _add(client, campaign, goblin, 2, encounter_id)
    _call(client, "DELETE", f"{campaign}/encounters/{encounter_id}")
    view = _view(client, db_session, campaign)
    assert view["encounters"] == []
    assert [o["encounterId"] for o in view["opponents"]] == [None, None]

    _call(client, "DELETE", f"{campaign}/opponents/{view['opponents'][0]['id']}")
    assert _states(_view(client, db_session, campaign)) == {"Goblin 2": "prepared"}

    _encounter(client, campaign)
    _call(client, "DELETE", campaign)
    db_session.expire_all()
    left = db_session.scalars(select(CharacterGear.campaign_character_id).where(CharacterGear.character_id == UUID(goblin)))
    assert set(left) == {None}


def test_another_campaigns_opponents_are_out_of_reach(
    client: TestClient, db_session: Session, campaign: str, goblin: str
) -> None:
    other = f"/api/campaigns/{_campaign(client, 'Andere')}"
    encounter_id = _encounter(client, campaign)
    _add(client, campaign, goblin)
    opponent_id = _view(client, db_session, campaign)["opponents"][0]["id"]
    _add(client, other, goblin, encounter_id=encounter_id, status=404)
    _call(client, "PATCH", f"{other}/encounters/{encounter_id}", 404, name="X")
    _call(client, "DELETE", f"{other}/encounters/{encounter_id}", 404)
    _call(client, "PATCH", f"{other}/opponents", 404, opponent_ids=[opponent_id], state="done")
    _call(client, "DELETE", f"{other}/opponents/{opponent_id}", 404)
