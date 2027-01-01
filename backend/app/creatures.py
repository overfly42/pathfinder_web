"""Monsters with racial hit dice (roadmap slice 14 step 5): a `Character`
whose race belongs to a `BaseCreature`. Its hit dice are levels in the
creature type's pseudo class ("Tier", `BaseClass.creature_type`), its
ability scores are its own; everything else its sheet needs from the
species comes from here, the way `app/companions.py` does it for a
companion."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from .companions import movement_modifiers, natural_attack_list
from .models import BaseCreature, Character
from .rules.modifiers import Modifier, ModifierTarget, NaturalAttack
from .rules.progression import class_save_bonus


@dataclass
class CreatureState:
    size: str
    land_speed: int | None
    modifiers: list[Modifier]
    natural_attacks: list[NaturalAttack]
    natural_attack_count: int
    species_ability_ids: set[UUID]
    base_saves: dict[str, int]


def creature_state(db: Session, character: Character) -> CreatureState | None:
    """`None` for a character whose race isn't a creature."""
    creature = db.scalar(select(BaseCreature).where(BaseCreature.race_id == character.race_id))
    if creature is None:
        return None
    modifiers = movement_modifiers(creature)
    if creature.natural_armor:
        modifiers.append(
            Modifier(source="Natürliche Rüstung", type="natural", value=creature.natural_armor, target=ModifierTarget.AC)
        )
    return CreatureState(
        size=creature.size,
        land_speed=creature.speeds.get("land"),
        modifiers=modifiers,
        natural_attacks=natural_attack_list(creature.natural_attacks, creature.size),
        natural_attack_count=sum(row["count"] for row in creature.natural_attacks if not row.get("alternative", False)),
        species_ability_ids={link.ability_id for link in creature.abilities},
        base_saves=_base_saves(character, creature.good_saves),
    )


def _base_saves(character: Character, good_saves: list[str] | None) -> dict[str, int]:
    """The character's base saves, with its racial hit dice following the
    creature's own good saves where it has any listed."""
    saves = character.saves
    if good_saves is None:
        return saves
    racial = [level.base_class for level in character.levels if level.base_class.creature_type is not None]
    if not racial:
        return saves
    type_class, hit_dice = racial[0], len(racial)
    type_saves = {"fort": type_class.fort_save, "ref": type_class.ref_save, "will": type_class.wil_save}
    return {
        key: value - class_save_bonus(type_saves[key], hit_dice) + class_save_bonus(key in good_saves, hit_dice)
        for key, value in saves.items()
    }
