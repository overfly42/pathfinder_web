"""Checks an imported monster's calculated sheet against its printed stat
block (roadmap slice 14 step 5) and applies the game master's corrections."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Character, CharacterStatBlock
from .rules.modifiers import Modifier, ModifierTarget

# Printed value key -> what a correction of it changes. "skill:<id>" is
# handled in `_target`. Everything else (touch AC, ability scores, attacks)
# follows from other values and is only compared.
CORRECTION_TARGETS = {
    "initiative": ModifierTarget.INITIATIVE,
    "ac": ModifierTarget.AC,
    "hp": ModifierTarget.HIT_POINTS,
    "fort": ModifierTarget.SAVE_FORT,
    "ref": ModifierTarget.SAVE_REF,
    "will": ModifierTarget.SAVE_WILL,
    "cmb": ModifierTarget.CMB,
    "cmd": ModifierTarget.CMD,
}


def _target(key: str) -> tuple[ModifierTarget, str | None] | None:
    if key.startswith("skill:"):
        return ModifierTarget.SKILL, key.removeprefix("skill:")
    target = CORRECTION_TARGETS.get(key)
    return (target, None) if target else None


def stat_block_of(db: Session, character: Character) -> CharacterStatBlock | None:
    if character.role != "monster":
        return None
    return db.scalar(select(CharacterStatBlock).where(CharacterStatBlock.character_id == character.id))


def correction_modifiers(block: CharacterStatBlock | None) -> list[Modifier]:
    modifiers = []
    for key, value in (block.corrections if block else {}).items():
        target, target_id = _target(key)
        modifiers.append(
            Modifier(source="Korrektur laut Spielwerteblock", type="untyped", value=value, target=target, target_id=target_id)
        )
    return modifiers


def _calculated_values(sheet: dict) -> dict[str, int | str]:
    """The sheet's values under the keys of `CharacterStatBlock.printed`."""
    return {
        "initiative": int(sheet["initiative"]),
        "ac": sheet["armorClass"],
        "touch": sheet["armorClassTouch"],
        "flatFooted": sheet["armorClassFlatFooted"],
        "hp": sheet["hp"]["max"],
        "speed": sheet["speed"],
        **{entry["key"]: int(entry["value"]) for entry in sheet["saves"]},
        **{entry["key"]: int(entry["value"]) for entry in sheet["combat"] if entry["key"] in ("bab", "cmb", "cmd")},
        **{entry["key"]: entry["score"] for entry in sheet["abilities"]},
        **{f"skill:{entry['key']}": int(entry["value"]) for entry in sheet["skills"]},
        # "1W6+3 H/S/W" -> "1W6+3": the book prints no damage type.
        **{
            f"attack:{entry['name']}": f"{entry['attackBonus']} ({entry['damage'].split(' ')[0]})"
            for entry in sheet["weaponAttacks"]
        },
    }


def stat_block_payload(block: CharacterStatBlock, sheet: dict) -> dict:
    """`values` is the printed block next to the calculated one; `calculated`
    is `None` for an attack whose weapon isn't wielded."""
    calculated = _calculated_values(sheet)
    return {
        "challengeRating": block.challenge_rating,
        "experience": block.experience,
        "environment": block.environment,
        "organization": block.organization,
        "treasure": block.treasure,
        "specialAbilities": block.special_abilities,
        "text": block.text,
        "source": block.source,
        "prdUrl": block.prd_url,
        "values": [
            {
                **row,
                "calculated": calculated.get(row["key"]),
                "correction": block.corrections.get(row["key"], 0),
                "correctable": _target(row["key"]) is not None and isinstance(row["value"], int),
            }
            for row in block.printed
        ],
    }


def set_correction(block: CharacterStatBlock, key: str, value: int) -> None:
    """Sets the delta for one printed value; 0 removes it."""
    printed = next((row for row in block.printed if row["key"] == key), None)
    if printed is None or _target(key) is None or not isinstance(printed["value"], int):
        raise ValueError(key)
    corrections = {**block.corrections, key: value}
    block.corrections = {k: v for k, v in corrections.items() if v}
