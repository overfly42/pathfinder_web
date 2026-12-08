"""What a character's inventory is worth, and the coin purse (decision
2026-12-08). All amounts are whole copper pieces (KM), so sums never pick
up float noise; the catalog's `BaseItem.price` is gold (GM), fractional.

Coins: 10 KM = 1 SM, 10 SM = 1 GM, 10 GM = 1 PM (PF1e).

An item's value is its market price, per unit, times the quantity:

- the catalog price (`BaseItem.price`);
- plus the masterwork surcharge (`BaseItem.masterwork_price_delta`) when the
  copy is masterwork by its own flag — or when it carries an enhancement
  bonus, since a magic weapon/armor/shield is always masterwork (RAW);
- plus the enhancement price for a weapon (bonus² × 2000 GM) or an
  armor/shield (bonus² × 1000 GM), where the bonus is the "+N" plus the
  bonus equivalents of its special abilities.

Not priced, so the value is a lower bound (`incomplete`): the special
material's price (`BaseMaterial.price_modifiers` are PRD table text, not
numbers — a material that makes the item masterwork still adds the regular
masterwork surcharge, which the material's price includes), a special
ability with no bonus equivalent (flat-price abilities), and freetext
`properties`.

Wands (`CharacterWand`) are priced 750 GM × spell grade × caster level
(grade 0: 375 GM × caster level) for 50 charges, prorated by the charges
left — the usual PF1e valuation of a used wand.
"""

from __future__ import annotations

from dataclasses import dataclass

from .materials import is_masterwork

CP_PER_SP = 10
CP_PER_GP = 100
CP_PER_PP = 1000

WEAPON_ENHANCEMENT_GP_PER_BONUS_SQUARED = 2000
ARMOR_ENHANCEMENT_GP_PER_BONUS_SQUARED = 1000

WAND_FULL_CHARGES = 50
WAND_GP_PER_GRADE_AND_CASTER_LEVEL = 750


def gp_to_cp(gp: float) -> int:
    return round(gp * CP_PER_GP)


@dataclass(frozen=True)
class ItemValue:
    unit_cp: int
    total_cp: int
    incomplete: bool


def _bonus_equivalents(gear_row, abilities: dict) -> list[int | None]:
    return [
        abilities[link.ability_id].bonus_equivalent if link.ability_id in abilities else None
        for link in gear_row.special_abilities
    ]


def gear_value(item, gear_row, abilities: dict) -> ItemValue:
    """`abilities` maps `BaseWeaponSpecialAbility` ids to their rows (at
    least every one linked to `gear_row`)."""
    unit_cp = gp_to_cp(item.price or 0)
    enhancement = gear_row.enhancement or 0
    equivalents = _bonus_equivalents(gear_row, abilities)
    if (is_masterwork(gear_row) or enhancement > 0) and item.masterwork_price_delta:
        unit_cp += gp_to_cp(item.masterwork_price_delta)
    if enhancement > 0:
        bonus = enhancement + sum(equivalent or 0 for equivalent in equivalents)
        if item.category == "weapon":
            unit_cp += gp_to_cp(bonus * bonus * WEAPON_ENHANCEMENT_GP_PER_BONUS_SQUARED)
        elif item.category in ("armor", "shield"):
            unit_cp += gp_to_cp(bonus * bonus * ARMOR_ENHANCEMENT_GP_PER_BONUS_SQUARED)
    incomplete = (
        gear_row.material is not None
        or bool(gear_row.properties)
        or any(not equivalent for equivalent in equivalents)
    )
    return ItemValue(unit_cp=unit_cp, total_cp=unit_cp * gear_row.quantity, incomplete=incomplete)


def wand_value_cp(spell_grade: int, caster_level: int, charges_remaining: int) -> int:
    full_gp = WAND_GP_PER_GRADE_AND_CASTER_LEVEL * caster_level * (spell_grade if spell_grade > 0 else 0.5)
    return round(gp_to_cp(full_gp) * charges_remaining / WAND_FULL_CHARGES)


def coins_to_cp(pp: int, gp: int, sp: int, cp: int) -> int:
    return pp * CP_PER_PP + gp * CP_PER_GP + sp * CP_PER_SP + cp


def cp_to_coins(total_cp: int) -> dict[str, int]:
    """Smallest number of coins below platinum: gold/silver/copper, no
    platinum (PF1e prices and payouts are quoted in gold)."""
    gp, rest = divmod(max(0, total_cp), CP_PER_GP)
    sp, cp = divmod(rest, CP_PER_SP)
    return {"pp": 0, "gp": gp, "sp": sp, "cp": cp}
