"""Creature catalog and form-spell table (roadmap slice 13): what the seed
puts into `base_creatures` and the Bestiengestalt I–III rows."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import BaseCreature, BaseFormSpellSize, BaseFormSpellTransfer, BaseRaceAbility

BESTIENGESTALT_I = UUID("677f1073-fab2-5fb9-a163-646db17ebb2d")
BESTIENGESTALT_II = UUID("1b286d31-f46e-5996-8643-ce6cc7d403fd")
BESTIENGESTALT_III = UUID("e08400c6-b9bc-5955-b1d0-6cc96c75646d")


def _creature(db_session: Session, name: str) -> BaseCreature:
    return db_session.scalars(select(BaseCreature).where(BaseCreature.name == name)).one()


def _ability_names(db_session: Session, creature: BaseCreature) -> dict[str, float | None]:
    names = {
        row.id: row.name
        for row in db_session.scalars(
            select(BaseRaceAbility).where(BaseRaceAbility.id.in_([a.ability_id for a in creature.abilities]))
        )
    }
    return {names[a.ability_id]: a.range_m for a in creature.abilities}


def test_leopard_statblock(db_session: Session) -> None:
    leopard = _creature(db_session, "Leopard")
    assert (leopard.creature_type, leopard.size) == ("Tier", "Mittelgroß")
    assert leopard.speeds == {"land": 9, "climb": 6}
    assert [(a["count"], a["name"], a["dice"], a["note"]) for a in leopard.natural_attacks] == [
        (1, "Biss", "1W6", "Ergreifen"),
        (2, "Klauen", "1W3", None),
    ]
    assert set(_ability_names(db_session, leopard)) == {"Dämmersicht", "Geruchssinn", "Ergreifen", "Anspringen", "Krallen"}


def test_ranged_and_new_abilities(db_session: Session) -> None:
    assert _creature(db_session, "Hai").speeds == {"swim": 18}
    assert _ability_names(db_session, _creature(db_session, "Hai"))["Blindgespür"] == 9
    octopus = _ability_names(db_session, _creature(db_session, "Oktopus"))
    assert octopus["Wasserstoß"] == 60
    assert "Tintenwolke" in octopus


def test_thin_pass_creatures_are_animals_bestiengestalt_iii_allows(db_session: Session) -> None:
    allowed = {
        (row.creature_type, row.size)
        for row in db_session.scalars(select(BaseFormSpellSize).where(BaseFormSpellSize.spell_id == BESTIENGESTALT_III))
    }
    creatures = db_session.scalars(select(BaseCreature)).all()
    assert len(creatures) >= 9
    assert all((c.creature_type, c.size) in allowed for c in creatures)


def test_form_spell_sizes_and_caps(db_session: Session) -> None:
    large = db_session.scalars(
        select(BaseFormSpellSize).where(BaseFormSpellSize.spell_id == BESTIENGESTALT_II, BaseFormSpellSize.size == "Groß")
    ).one()
    assert (large.ability_modifiers, large.natural_armor) == ({"ST": 4, "GE": -2}, 4)
    assert not db_session.scalars(
        select(BaseFormSpellSize).where(BaseFormSpellSize.spell_id == BESTIENGESTALT_I, BaseFormSpellSize.size == "Groß")
    ).all()

    fly = {
        row.spell_id: (row.max_range_m, row.fly_maneuverability)
        for row in db_session.scalars(select(BaseFormSpellTransfer).where(BaseFormSpellTransfer.speed_mode == "fly"))
    }
    assert fly[BESTIENGESTALT_I] == (9, "durchschnittlich")
    assert fly[BESTIENGESTALT_III] == (27, "gut")
