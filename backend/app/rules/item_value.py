"""What a character's inventory is worth, and the coin purse (decision
2026-12-08). All amounts are whole copper pieces (KM), so sums never pick
up float noise; the catalog's `BaseItem.price` is gold (GM), fractional.

Coins: 10 KM = 1 SM, 10 SM = 1 GM, 10 GM = 1 PM (PF1e).

An item's value is its market price, per unit, times the quantity:

- the catalog price (`BaseItem.price`), or for a wondrous item/ring sold in
  "+N" tiers the price of the copy's own tier (`TIERED_PRICES_GP`);
- plus the special material's surcharge (`rules/materials.material_price_cp`,
  the PRD price table by item kind — ammunition per piece, Alchemistensilber
  by weapon size);
- plus the masterwork surcharge (`BaseItem.masterwork_price_delta`) when the
  copy is masterwork by its own flag, by its material or because it carries
  an enhancement bonus (a magic weapon/armor/shield is always masterwork,
  RAW) — except when a priced material that counts as masterwork already
  includes it (every such material's text says so: Mithral, Adamant, ...);
- plus the enhancement price for a weapon (bonus² × 2000 GM) or an
  armor/shield (bonus² × 1000 GM), where the bonus is the "+N" plus the
  bonus equivalents of its special abilities.

Not priced, so the value is a lower bound (`incomplete`): a material whose
price is a formula or needs data the app doesn't have (Kaltes Eisen,
Drachenhaut, Schwarzholz, Grünholz, Trauerwurz, Mithral weapons, ... —
`todos.md`; such a material still adds the masterwork surcharge, part of
its real price), a special ability with no bonus equivalent (flat-price
abilities), freetext `properties`, and a tiered item whose bonus isn't
entered or isn't one of its tiers (valued at the next lower tier, at least
the cheapest).

Wands (`CharacterWand`) are priced 750 GM × spell grade × caster level
(grade 0: 375 GM × caster level) for 50 charges, prorated by the charges
left — the usual PF1e valuation of a used wand.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from .materials import is_masterwork, material_price_cp

CP_PER_SP = 10
CP_PER_GP = 100
CP_PER_PP = 1000

WEAPON_ENHANCEMENT_GP_PER_BONUS_SQUARED = 2000
ARMOR_ENHANCEMENT_GP_PER_BONUS_SQUARED = 1000

WAND_FULL_CHARGES = 50
WAND_GP_PER_GRADE_AND_CASTER_LEVEL = 750

_BONUS_SQUARED_1000 = {bonus: bonus * bonus * 1000 for bonus in range(1, 6)}
_BONUS_SQUARED_2000 = {bonus: bonus * bonus * 2000 for bonus in range(1, 6)}
_BONUS_SQUARED_4000 = {bonus: bonus * bonus * 4000 for bonus in range(1, 6)}
_BONUS_SQUARED_8000 = {bonus: bonus * bonus * 8000 for bonus in range(1, 6)}
_ATTRIBUTE_BOOK = {bonus: bonus * 27500 for bonus in range(1, 6)}
_TWO_ATTRIBUTES = {2: 10000, 4: 40000, 6: 90000}
_THREE_ATTRIBUTES = {2: 16000, 4: 64000, 6: 144000}

# Market price in GM by `CharacterGear.enhancement`, for the items the PRD
# lists as one entry with a price per bonus. The catalog row's own `price`
# is only the cheapest tier; `tests/test_coins.py` checks this table against
# the price list in each row's description.
TIERED_PRICES_GP: dict[UUID, dict[int, int]] = {
    UUID("b3ad668c-de5b-5ad9-bd47-3905daaddb63"): _BONUS_SQUARED_4000,  # Amulett der mächtigen Fäuste
    UUID("b1915dac-613f-5953-9d6d-017bdda26912"): _BONUS_SQUARED_8000,  # Armschienen der mächtigen Fäuste (house rule)
    UUID("79c4612e-064d-5bac-b068-2a9d5bd74e0c"): _BONUS_SQUARED_2000,  # Amulett der natürlichen Rüstung
    UUID("acac405b-466a-5c2b-92d7-37f9f4f76c8a"): _BONUS_SQUARED_2000,  # Schutzring
    UUID("79dd49d1-907f-536f-a367-f0517c1954a8"): _BONUS_SQUARED_1000,  # Resistenzumhang
    UUID("52f7e1b5-5e16-51d3-ab26-7b756d26d7ca"): {  # Rüstungsarmschienen
        **_BONUS_SQUARED_1000, 6: 36000, 7: 49000, 8: 64000,
    },
    UUID("ab27c4a2-7e51-562c-81df-22c88b1cada0"): _TWO_ATTRIBUTES,  # Gürtel der Körperkraft
    UUID("3f8e0b10-1e52-5b36-b5e1-104238e4c4f4"): _TWO_ATTRIBUTES,  # Stirnreif der geistigen Stärke
    UUID("66aea665-3a9e-5896-8a3d-c7007eee6e9b"): _THREE_ATTRIBUTES,  # Gürtel des perfekten Körpers
    UUID("77acbc79-bbf9-5e51-8580-959e8c147eef"): _THREE_ATTRIBUTES,  # Stirnreif der geistigen Überlegenheit
    UUID("f06ecf6a-c795-57c6-9012-824af05c8316"): _ATTRIBUTE_BOOK,  # Handbuch der Gesundheit
    UUID("ff6ce386-c88b-59fe-a630-9adc24d5b11e"): _ATTRIBUTE_BOOK,  # Handbuch der körperlichen Ertüchtigung
    UUID("56973f2f-f1fd-5217-a745-0b9a9c43ec56"): _ATTRIBUTE_BOOK,  # Handbuch des schnellen Handelns
    UUID("69b7c479-e5b4-5365-9b51-68be5b315361"): _ATTRIBUTE_BOOK,  # Leitfaden der Einsicht
    UUID("0d5622e2-d72e-53fe-9e4e-bdd9c85a005a"): _ATTRIBUTE_BOOK,  # Leitfaden der Führungsstärke und Einflußnahme
    UUID("15cd2f4a-6660-5f5e-a8df-aa30d8d942ac"): _ATTRIBUTE_BOOK,  # Leitfaden des klaren Denkens
}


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
    enhancement = gear_row.enhancement or 0
    tiers = TIERED_PRICES_GP.get(item.id)
    if tiers:
        unit_cp = gp_to_cp(tiers[max((bonus for bonus in tiers if bonus <= enhancement), default=min(tiers))])
    else:
        unit_cp = gp_to_cp(item.price or 0)
    equivalents = _bonus_equivalents(gear_row, abilities)
    material_cp = material_price_cp(item, gear_row)
    if material_cp is not None:
        unit_cp += material_cp
    masterwork_included = material_cp is not None and gear_row.material.counts_as_masterwork
    if (is_masterwork(gear_row) or enhancement > 0) and item.masterwork_price_delta and not masterwork_included:
        unit_cp += gp_to_cp(item.masterwork_price_delta)
    if enhancement > 0:
        bonus = enhancement + sum(equivalent or 0 for equivalent in equivalents)
        if item.category == "weapon":
            unit_cp += gp_to_cp(bonus * bonus * WEAPON_ENHANCEMENT_GP_PER_BONUS_SQUARED)
        elif item.category in ("armor", "shield"):
            unit_cp += gp_to_cp(bonus * bonus * ARMOR_ENHANCEMENT_GP_PER_BONUS_SQUARED)
    incomplete = (
        (gear_row.material is not None and material_cp is None)
        or bool(gear_row.properties)
        or bool(tiers and enhancement not in tiers)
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
