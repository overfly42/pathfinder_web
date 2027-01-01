"""The turn order of a running encounter — roadmap slice 14, step 7
(`app/combat.py`, `routers/combat.py`)."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import BaseCondition, Character, CharacterEffect, EncounterCombatant
from app.seed.monster_seed import seed_monsters

from test_armor import _character
from test_campaigns import _campaign, _join, _overview
from test_companions import _companion, _druide


class Fight:
    """A campaign with a fighter and an active encounter with two goblins."""

    def __init__(self, client: TestClient, db_session: Session) -> None:
        self.client, self.db = client, db_session
        seed_monsters(db_session)
        self.goblin_id = str(db_session.scalar(select(Character.id).where(Character.name == "Goblin")))
        self.hero_id = _character(client, db_session, "Kämpfer")
        self.campaign_id = _campaign(client)
        _join(client, self.campaign_id, self.hero_id)
        self.campaign = f"/api/campaigns/{self.campaign_id}"
        self.encounter_id = self.call("POST", f"{self.campaign}/encounters", 201, name="Marktplatz")["id"]
        self.path = f"{self.campaign}/encounters/{self.encounter_id}"
        self.add_goblins(2)
        self.call("PATCH", self.path, state="active")
        view = self.view()
        self.hero = view["characters"][0]["membershipId"]
        self.one, self.two = (o["id"] for o in view["opponents"])

    def call(self, method: str, path: str, status: int = 200, **body):
        response = self.client.request(method, path, json=body or None)
        assert response.status_code == status, response.text
        return response.json() if response.content else None

    def add_goblins(self, count: int) -> None:
        opponents = [{"character_id": self.goblin_id, "count": count}]
        self.call("POST", f"{self.campaign}/opponents", 204, opponents=opponents, encounter_id=self.encounter_id)

    def view(self) -> dict:
        self.db.expire_all()
        return _overview(self.client, self.campaign_id)

    def encounter(self) -> dict:
        return self.view()["encounters"][0]

    def join(self, initiatives: dict[str, int], status: int = 200) -> dict:
        combatants = [{"id": key, "initiative": value} for key, value in initiatives.items()]
        return self.call("POST", f"{self.path}/combatants", status, combatants=combatants)

    def next(self, status: int = 200) -> dict:
        now = self.encounter()
        return self.call("POST", f"{self.path}/next-turn", status, round=now["round"], current_id=now["currentId"])

    def affect(self, base: str, rounds: int) -> str:
        condition = self.db.scalar(select(BaseCondition.id).limit(1))
        body = {"source_type": "condition", "source_id": str(condition), "duration_remaining": rounds}
        return self.call("POST", f"{base}/effects", 201, **body)["id"]

    def durations(self) -> dict:
        self.db.expire_all()
        return {str(e.id): e.duration_remaining for e in self.db.scalars(select(CharacterEffect))}


@pytest.fixture
def fight(client: TestClient, db_session: Session) -> Fight:
    return Fight(client, db_session)


def _order(encounter: dict) -> list[str]:
    return [c["id"] for c in encounter["combatants"]]


def test_begins_in_initiative_order(fight: Fight) -> None:
    assert (fight.encounter()["round"], fight.encounter()["currentId"]) == (0, None)
    started = fight.join({fight.one: 8, fight.hero: 15, fight.two: 21})
    assert _order(started) == [fight.two, fight.hero, fight.one]
    assert (started["round"], started["currentId"]) == (1, fight.two)
    assert fight.encounter() == started
    opponent = fight.view()["opponents"][0]
    assert opponent["weaponAttacks"] and opponent["speed"]


def test_tie_goes_to_the_higher_bonus(fight: Fight) -> None:
    """The goblin has +6, the fighter less; whoever joins first doesn't matter."""
    assert int(fight.view()["characters"][0]["initiative"]) < 6
    assert _order(fight.join({fight.hero: 12, fight.one: 12})) == [fight.one, fight.hero]
    # Same initiative and bonus: behind the one already there.
    assert _order(fight.join({fight.two: 12})) == [fight.one, fight.two, fight.hero]


def test_joining_later_keeps_the_turn(fight: Fight) -> None:
    fight.join({fight.hero: 15, fight.one: 8})
    joined = fight.join({fight.two: 20})
    assert _order(joined) == [fight.two, fight.hero, fight.one]
    assert (joined["round"], joined["currentId"]) == (1, fight.hero)
    fight.join({fight.two: 3}, 409)


def test_an_opponent_without_encounter_joins(fight: Fight) -> None:
    fight.call("PATCH", f"{fight.campaign}/opponents", 204, opponent_ids=[fight.two], encounter_id=None, state="prepared")
    fight.join({fight.two: 5})
    two = fight.view()["opponents"][1]
    assert (two["encounterId"], two["state"]) == (fight.encounter_id, "active")


def test_turns_and_rounds(fight: Fight) -> None:
    fight.join({fight.hero: 20, fight.one: 10, fight.two: 5})
    fight.call("PATCH", f"{fight.campaign}/opponents", 204, opponent_ids=[fight.one], state="done")
    turns = [(fight.next()["currentId"], fight.encounter()["round"]) for _ in range(3)]
    assert turns == [(fight.two, 1), (fight.hero, 2), (fight.two, 2)]


def test_new_round_counts_everyones_effects_down(fight: Fight) -> None:
    master = _druide(fight.client, fight.db, 1)
    companion = _companion(fight.client, master, "Wolf")["id"]
    _join(fight.client, fight.campaign_id, master["id"])
    druid = next(c["membershipId"] for c in fight.view()["characters"] if c["id"] == master["id"])
    hero = fight.affect(f"/api/characters/{fight.hero_id}", 3)
    pet = fight.affect(f"/api/characters/{companion}", 2)
    goblin = fight.affect(f"/api/occurrences/{fight.one}", 1)
    bystander = fight.affect(f"/api/occurrences/{fight.two}", 4)

    fight.join({fight.hero: 20, druid: 15, fight.one: 10})
    assert fight.next()["endedEffectIds"] == fight.next()["endedEffectIds"] == []
    assert fight.durations() == {hero: 3, pet: 2, goblin: 1, bystander: 4}
    assert fight.next()["endedEffectIds"] == [goblin]
    assert fight.durations() == {hero: 2, pet: 1, bystander: 4}


def test_the_same_turn_ends_only_once(fight: Fight) -> None:
    started = fight.join({fight.hero: 20, fight.one: 10})
    body = {"round": started["round"], "current_id": started["currentId"]}
    fight.call("POST", f"{fight.path}/next-turn", **body)
    fight.call("POST", f"{fight.path}/next-turn", 409, **body)
    assert fight.encounter()["currentId"] == fight.one


def test_order_by_hand(fight: Fight) -> None:
    fight.join({fight.hero: 20, fight.one: 10, fight.two: 5})
    wanted = [fight.two, fight.hero, fight.one]
    changed = fight.call("PUT", f"{fight.path}/order", combatant_ids=wanted)
    assert (_order(changed), changed["currentId"]) == (wanted, fight.hero)
    fight.call("PUT", f"{fight.path}/order", 409, combatant_ids=wanted[:2])
    fight.call("PUT", f"{fight.path}/order", 409, combatant_ids=[fight.two, fight.two, fight.one])
    assert _order(fight.encounter()) == wanted


def test_leaving_passes_the_turn_on(fight: Fight) -> None:
    fight.join({fight.hero: 20, fight.one: 10, fight.two: 5})
    fight.next()
    left = fight.call("DELETE", f"{fight.path}/combatants/{fight.one}")
    assert (_order(left), left["currentId"]) == ([fight.hero, fight.two], fight.two)
    # Still assigned; the last one of the round gives the turn back.
    assert fight.view()["opponents"][0]["encounterId"] == fight.encounter_id
    fight.call("DELETE", f"{fight.campaign}/opponents/{fight.two}", 204)
    assert (_order(fight.encounter()), fight.encounter()["currentId"]) == ([fight.hero], fight.hero)
    fight.call("DELETE", f"{fight.campaign}/characters/{fight.hero_id}", 204)
    assert (_order(fight.encounter()), fight.encounter()["currentId"]) == ([], None)
    fight.call("DELETE", f"{fight.path}/combatants/{fight.one}", 404)
    assert fight.join({fight.one: 4})["currentId"] == fight.one


def test_several_leave_at_once(fight: Fight) -> None:
    fight.join({fight.one: 20, fight.two: 10, fight.hero: 5})
    fight.call("PATCH", f"{fight.campaign}/opponents", 204, opponent_ids=[fight.one, fight.two], encounter_id=None)
    assert (_order(fight.encounter()), fight.encounter()["currentId"]) == ([fight.hero], fight.hero)


def test_ending_forgets_the_order_and_keeps_damage(fight: Fight) -> None:
    fight.join({fight.hero: 20, fight.one: 10})
    fight.call("PATCH", f"/api/occurrences/{fight.one}/hp", delta=-2)
    fight.call("PATCH", fight.path, state="done")
    assert (fight.encounter()["round"], fight.encounter()["combatants"]) == (0, [])
    one = fight.view()["opponents"][0]
    assert (one["state"], one["hp"]["max"] - one["hp"]["current"]) == ("done", 2)
    fight.join({fight.hero: 1}, 409)


def test_deleting_a_running_encounter(fight: Fight) -> None:
    fight.join({fight.hero: 20, fight.one: 10})
    fight.call("DELETE", fight.path, 204)
    assert fight.view()["encounters"] == []
    assert fight.db.scalars(select(EncounterCombatant)).all() == []


def test_strangers_cannot_join(fight: Fight, client: TestClient, db_session: Session) -> None:
    other = _campaign(client, "Andere")
    client.post(
        f"/api/campaigns/{other}/opponents", json={"opponents": [{"character_id": fight.goblin_id, "count": 1}]}
    )
    db_session.expire_all()
    stranger = _overview(client, other)["opponents"][0]["id"]
    fight.join({fight.hero: 10, stranger: 5}, 404)
    fight.join({str(uuid4()): 5}, 404)
    assert fight.encounter()["round"] == 0
