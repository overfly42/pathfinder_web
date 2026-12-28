"""Writes a character's ability damage/drain totals (`CharacterAbilityDamage`,
one row per ability and kind). Reading them into the scores is
`rules/effective_scores.py`'s job."""

from ..models import Character, CharacterAbilityDamage


def ability_damage_amount(character: Character, ability: str, kind: str) -> int:
    return sum(row.amount for row in character.ability_damage if row.ability == ability and row.kind == kind)


def set_ability_damage(character: Character, ability: str, kind: str, amount: int) -> None:
    """Sets the running total; 0 removes the row."""
    row = next((r for r in character.ability_damage if r.ability == ability and r.kind == kind), None)
    if amount <= 0:
        if row is not None:
            character.ability_damage.remove(row)
    elif row is None:
        character.ability_damage.append(CharacterAbilityDamage(ability=ability, kind=kind, amount=amount))
    else:
        row.amount = amount


def add_ability_damage(character: Character, ability: str, kind: str, amount: int) -> None:
    set_ability_damage(character, ability, kind, ability_damage_amount(character, ability, kind) + amount)


def heal_ability_damage_for_day(character: Character) -> None:
    """Natural healing: 1 point of ability *damage* per ability and day.
    Drain and burn never heal on their own."""
    for row in list(character.ability_damage):
        if row.kind == "damage":
            set_ability_damage(character, row.ability, row.kind, row.amount - 1)
