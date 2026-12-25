"""What a special material does (Ausrüstungskompendium, "Besondere
Materialien"; roadmap.md slice 4). Which materials exist, what they can be
made into and whether they count as masterwork is `BaseMaterial` catalog
data; the effects are resolved here by the material's id (CLAUDE.md:
composition stays data, computation stays code). One material per item
(decision 2026-11-09).

Most materials share one shape — a few flat changes to armor stats, a
defense, a weapon damage change, a reminder — so `HANDLERS` maps each id to
a `MaterialRules` (the "generic handler parameterized per ability" case);
a material without an entry only shows its description.

Computed:

- **Armor/shield stats** (`effective_weight_class`, `max_dex_bonus`,
  `check_penalty`): Mithral counts one weight class lighter for movement and
  class limits — not for proficiency ("Diese Minderung verleiht jedoch keine
  Fertigkeit im Umgang"), so `rules/armor.required_proficiency_feat` keeps
  the armor's own class. Max. GE bonus up (Mithral/Schwarzblattstoff +2,
  Aalhaut +1). A material's Rüstungsmalus reduction *includes* masterwork's
  1 (decision 2026-11-09): Mithral −3, not −4; Adamant's −1 is the
  masterwork one ("Daher ... um 1 niedriger").
- **Masterwork** (`is_masterwork`): a material with `counts_as_masterwork`
  makes the item masterwork — +1 attack on a weapon without enhancement.
- **Defenses** (`armor_material_modifiers`): Adamant armor SR 1/2/3 by
  weight class, Elysische Bronze the same only against magical beasts and
  monstrous humanoids, Feuer-/Eisgeschmiedeter Stahl Resistenz 2 and
  Aalhaut Elektrizität 2 — onto the "Verteidigung" line
  (`rules/defenses.py`). Greifenmähne's +2 competence bonus on Fliegen.
- **Weapon damage** (`weapon_damage_adjustment`): Alchemistensilber −1 on a
  slashing or piercing weapon. The readout is static, so the "minimum 1"
  stays in the note.

Text only: the arcane spell failure reduction (no spell failure system yet,
decision 2026-11-09), weight (no encumbrance), hardness/HP, and every
situational weapon effect (overcoming DR, extra damage against some
creature types, ...) — `weapon_notes`, shown on the attack.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from .defenses import DEFENSE_TYPE
from .modifiers import Modifier, ModifierTarget
from .skill_ids import FLIEGEN_SKILL_ID

# Ammunition is plain "gear" in the item catalog (not equipped, no attack
# readout), so it's recognized by id. Each catalog row is a pack; the value
# is how many pieces it holds (a material's ammunition price is per piece).
AMMUNITION_PIECES: dict[UUID, int] = {
    UUID("622cfbb9-9390-4c08-b6a7-95f5e700053b"): 10,  # Armbrustbolzen (10)
    UUID("ec2aa57c-05d8-4be5-aa5b-35edaadd3ec0"): 20,  # Pfeile (20)
}

# Weapons `BaseItem.is_light` counts as light only for Waffenfinesse
# (its docstring) though they are one-handed — priced as one-handed. The
# two-handed exceptions (Stachelkette, Elf. Krummschwert) already are by `hands`.
_FINESSE_ONLY_LIGHT_WEAPON_IDS: frozenset[UUID] = frozenset(
    {
        UUID("39672b63-1356-4b0b-964c-73f14290ced4"),  # Rapier
        UUID("c2734978-df5c-5c59-9680-9fe954a645ce"),  # Peitsche
    }
)

LIGHTER_WEIGHT_CLASS = {"heavy": "medium", "medium": "light", "light": "light"}
SPELL_FAILURE_NOTE = "Zauberpatzer −10 % (wird nicht berechnet)"


@dataclass(frozen=True)
class MaterialRules:
    """One material's effects. Armor fields apply to an armor or shield made
    of it, weapon fields to a weapon."""

    lighter_weight_class: bool = False
    max_dex_increase: int = 0
    # Includes masterwork's own 1 (module docstring).
    check_penalty_reduction: int = 0
    # Armor weight class -> SR value; `damage_reduction_bypass` is what's
    # shown after the slash ("–" when None).
    damage_reduction: dict[str, int] = field(default_factory=dict)
    damage_reduction_bypass: str | None = None
    energy_resistance: tuple[str, int] | None = None
    fly_bonus: int = 0
    armor_notes: tuple[str, ...] = ()
    # Applied to a slashing ("H") or piercing ("S") weapon's damage.
    slashing_piercing_damage: int = 0
    weapon_notes: tuple[str, ...] = ()
    # Material surcharge in GM by price kind (`price_kind`): the PRD price
    # table as numbers. Ammunition is per piece. For a material with
    # `counts_as_masterwork` the masterwork cost is included (every such
    # material's text says so). A kind missing here — or a material whose
    # price is a formula (Kaltes Eisen, Schwarzholz, ...) — is not priced.
    price_gp: dict[str, float] = field(default_factory=dict)


def _uid(value: str) -> UUID:
    return UUID(value)


AALHAUT = _uid("1b450b13-1f51-5378-a2d5-23ba4c484ec8")
ADAMANT = _uid("c64e3e9c-1fc3-52db-be47-4b37554a5e73")
ALCHEMISTENSILBER = _uid("b1437468-eb0c-5b66-b3fa-1acc10734031")
BLUTKRISTALL = _uid("fac02010-8915-590e-9ed8-c020b0d6f121")
EISGESCHMIEDETER_STAHL = _uid("871e7a12-64e9-53f1-9aab-1133b703d94a")
ELYSISCHE_BRONZE = _uid("317b9b1b-6f6d-5d0c-b492-b363fe67c6e1")
ENGELHAUT = _uid("05ac2ccd-33bc-5081-9781-cceb52398a9e")
FEUERGESCHMIEDETER_STAHL = _uid("374345a5-43cd-572c-89ad-538e107aaa2b")
GREIFENMAEHNE = _uid("61571182-37de-5279-a854-4fb0420155e1")
KALTES_EISEN = _uid("89e764fe-7fc7-5a93-ac12-32e17c9f6a28")
LEBENDSTAHL = _uid("ebbdfbbf-ad8a-57b6-8d3a-dfceeaf2fb3c")
MITHRAL = _uid("2876165c-4c6f-5ca3-a67c-f4358ab278ab")
PEITSCHENHOLZ = _uid("88c9d212-c302-5c78-9220-f3f8122d3c60")
SCHWARZBLATTSTOFF = _uid("ab737d9b-3206-515f-87d9-fc0747d11680")
SCHWARZHOLZ = _uid("bb42bdf5-d988-5335-9f36-49a469a629cc")
TRAUERWURZ = _uid("94c2bd49-095e-50d1-9140-2b5a3d85480d")
VIRIDIUM = _uid("4bdd0219-d1d5-5ef7-819e-f9c718fda365")

_FORGED_WEAPON_NOTE = (
    "{name}: nach mindestens 10 {energy}schaden 2 Runden +1W4 {energy} "
    "(mit Rüstung aus {name} 4 Runden +1W6)"
)

# "Eisgeschmiedeter Stahl kostet genauso viel wie Feuergeschmiedeter Stahl."
_FORGED_STEEL_PRICE_GP = {
    "ammunition": 15,
    "armor_light": 1000,
    "armor_medium": 2500,
    "armor_heavy": 3000,
    "weapon": 600,
}

HANDLERS: dict[UUID, MaterialRules] = {
    AALHAUT: MaterialRules(
        max_dex_increase=1,
        check_penalty_reduction=1,
        energy_resistance=("Elektrizität", 2),
        price_gp={"armor_light": 1200, "armor_medium": 1800},
    ),
    ADAMANT: MaterialRules(
        check_penalty_reduction=1,
        damage_reduction={"light": 1, "medium": 2, "heavy": 3},
        weapon_notes=("Adamant: überwindet SR/Adamant, ignoriert Härte unter 20",),
        price_gp={
            "ammunition": 60,
            "armor_light": 5000,
            "armor_medium": 10000,
            "armor_heavy": 15000,
            "weapon": 3000,
        },
    ),
    ALCHEMISTENSILBER: MaterialRules(
        slashing_piercing_damage=-1,
        weapon_notes=("Alchemistensilber: überwindet SR/Silber",),
        price_gp={"ammunition": 2, "weapon_light": 20, "weapon_one": 90, "weapon_two": 180},
    ),
    BLUTKRISTALL: MaterialRules(
        weapon_notes=("Blutkristall: +1 Schaden gegen Ziele unter Blutung",),
        price_gp={"ammunition": 30, "weapon": 1500},
    ),
    EISGESCHMIEDETER_STAHL: MaterialRules(
        energy_resistance=("Kälte", 2),
        weapon_notes=(_FORGED_WEAPON_NOTE.format(name="Eisgeschmiedeter Stahl", energy="Kälte"),),
        price_gp=_FORGED_STEEL_PRICE_GP,
    ),
    ELYSISCHE_BRONZE: MaterialRules(
        damage_reduction={"light": 1, "medium": 2, "heavy": 3},
        damage_reduction_bypass="– (nur gegen natürliche Waffen magischer Bestien und monströser Humanoider)",
        weapon_notes=("Elysische Bronze: +1 Schaden gegen magische Bestien und monströse Humanoide",),
        price_gp={"ammunition": 20, "armor_light": 1000, "armor_medium": 2000, "armor_heavy": 3000, "weapon": 1000},
    ),
    ENGELHAUT: MaterialRules(
        armor_notes=(
            "Böse Aura des Trägers um 10 TW schwächer; 20 % Chance, gegen Effekte gegen Böses als neutral zu gelten",
        ),
        price_gp={"armor_light": 1000, "armor_medium": 2000},
    ),
    FEUERGESCHMIEDETER_STAHL: MaterialRules(
        energy_resistance=("Feuer", 2),
        weapon_notes=(_FORGED_WEAPON_NOTE.format(name="Feuergeschmiedeter Stahl", energy="Feuer"),),
        price_gp=_FORGED_STEEL_PRICE_GP,
    ),
    GREIFENMAEHNE: MaterialRules(fly_bonus=2, price_gp={"armor_light": 200}),
    KALTES_EISEN: MaterialRules(weapon_notes=("Kaltes Eisen: überwindet SR/Kaltes Eisen",)),
    LEBENDSTAHL: MaterialRules(
        armor_notes=("Metallwaffe mit natürlicher 1 gegen den Träger: ZÄH SG 20, sonst beschädigt",),
        price_gp={
            "ammunition": 10,
            "armor_light": 500,
            "armor_medium": 1000,
            "armor_heavy": 1500,
            "weapon": 500,
            "shield": 100,
        },
    ),
    MITHRAL: MaterialRules(
        lighter_weight_class=True,
        max_dex_increase=2,
        check_penalty_reduction=3,
        armor_notes=(SPELL_FAILURE_NOTE,),
        weapon_notes=("Mithral: überwindet SR/Silber",),
        price_gp={"armor_light": 1000, "armor_medium": 4000, "armor_heavy": 9000, "shield": 1500},
    ),
    PEITSCHENHOLZ: MaterialRules(
        weapon_notes=("Peitschenholz: +2 KMV gegen Zerschmettern",),
        # Prose, not a table: "um 500 GM teurer als gewöhnliche Waffen ihrer Art".
        price_gp={"weapon": 500},
    ),
    SCHWARZBLATTSTOFF: MaterialRules(
        max_dex_increase=2,
        check_penalty_reduction=3,
        armor_notes=("Zauberpatzer −10 %, mind. 5 % (wird nicht berechnet)",),
        price_gp={"armor_light": 750, "armor_medium": 1500},
    ),
    SCHWARZHOLZ: MaterialRules(check_penalty_reduction=2),
    TRAUERWURZ: MaterialRules(
        weapon_notes=("Trauerwurz: bestätigter kritischer Treffer speichert 1 Lebenskraftpunkt statt Schaden",)
    ),
    VIRIDIUM: MaterialRules(
        weapon_notes=("Viridium: Treffer Lepra (ZÄH SG 12), kritischer Treffer Grünblutöl (ZÄH SG 13)",),
        price_gp={"ammunition": 20, "weapon": 200},
    ),
}

_NO_RULES = MaterialRules()


def rules_for(gear_row) -> MaterialRules:
    return HANDLERS.get(gear_row.material_id, _NO_RULES) if gear_row.material_id else _NO_RULES


def item_kind(item) -> str | None:
    """The `BaseMaterial.applies_to` kind of a catalog item, or None when no
    material can be picked for it."""
    if item.category == "armor":
        return f"armor_{item.armor_weight_class}" if item.armor_weight_class else None
    if item.category in ("shield", "weapon"):
        return item.category
    if item.id in AMMUNITION_PIECES:
        return "ammunition"
    return None


def price_kind(item) -> str | None:
    """`MaterialRules.price_gp`'s key for an item: its `item_kind`, except
    that a weapon is also looked up by size ("weapon_light"/"weapon_one"/
    "weapon_two", Alchemistensilber). A two-handed weapon counts as both
    heads of a double weapon (the catalog doesn't know double weapons)."""
    kind = item_kind(item)
    if kind != "weapon":
        return kind
    if item.hands == "two":
        return "weapon_two"
    if item.hands == "one":
        light = item.is_light and item.id not in _FINESSE_ONLY_LIGHT_WEAPON_IDS
        return "weapon_light" if light else "weapon_one"
    return None


def material_price_cp(item, gear_row) -> int | None:
    """The material surcharge for one catalog unit of `item` in KM, or None
    when the item has no material or its price isn't computed (formula
    materials, a kind the material's table doesn't list) — `todos.md`."""
    if gear_row.material_id is None:
        return None
    table = rules_for(gear_row).price_gp
    kind = item_kind(item)
    gp = table.get(kind) if kind is not None else None
    if gp is None and kind == "weapon" and (size := price_kind(item)) is not None:
        gp = table.get(size)
    if gp is None:
        return None
    if kind == "ammunition":
        gp *= AMMUNITION_PIECES[item.id]
    return round(gp * 100)


def is_masterwork(gear_row) -> bool:
    """Masterwork by the player's own flag or by its material."""
    return gear_row.is_masterwork or bool(gear_row.material and gear_row.material.counts_as_masterwork)


def effective_weight_class(item, gear_row) -> str | None:
    """Armor weight class for movement and class limits (Mithral one lighter)."""
    weight_class = item.armor_weight_class
    if weight_class and gear_row is not None and rules_for(gear_row).lighter_weight_class:
        return LIGHTER_WEIGHT_CLASS[weight_class]
    return weight_class


def max_dex_bonus(item, gear_row) -> int | None:
    if item.max_dex_bonus is None:
        return None
    return item.max_dex_bonus + rules_for(gear_row).max_dex_increase


def check_penalty_reduction(gear_row) -> int:
    """How much an armor's/shield's Rüstungsmalus is lowered: the material's
    own reduction, which includes masterwork's 1, or 1 for plain masterwork."""
    return max(rules_for(gear_row).check_penalty_reduction, 1 if is_masterwork(gear_row) else 0)


def armor_material_modifiers(equipped: list[tuple[object, object]]) -> list[Modifier]:
    """Defense and skill `Modifier`s from the materials of the worn armor and
    shield (`equipped`: their (item, gear row) pairs)."""
    modifiers: list[Modifier] = []
    for item, gear_row in equipped:
        if gear_row.material is None:
            continue
        rules = rules_for(gear_row)
        source = f"{item.name} ({gear_row.material.name})"
        if value := rules.damage_reduction.get(item.armor_weight_class or ""):
            modifiers.append(
                Modifier(
                    source=source,
                    type=DEFENSE_TYPE,
                    value=value,
                    target=ModifierTarget.DAMAGE_REDUCTION,
                    target_id=rules.damage_reduction_bypass,
                )
            )
        if rules.energy_resistance:
            energy, value = rules.energy_resistance
            modifiers.append(
                Modifier(
                    source=source,
                    type=DEFENSE_TYPE,
                    value=value,
                    target=ModifierTarget.ENERGY_RESISTANCE,
                    target_id=energy,
                )
            )
        if rules.fly_bonus:
            modifiers.append(
                Modifier(
                    source=source,
                    type="competence",
                    value=rules.fly_bonus,
                    target=ModifierTarget.SKILL,
                    target_id=str(FLIEGEN_SKILL_ID),
                )
            )
    return modifiers


def _slashing_or_piercing(damage_type: str | None) -> bool:
    return bool(damage_type) and bool({"H", "S"} & set(damage_type.replace(",", " ").split()))


def weapon_damage_adjustment(item, gear_row) -> int:
    rules = rules_for(gear_row)
    if rules.slashing_piercing_damage and _slashing_or_piercing(item.damage_type):
        return rules.slashing_piercing_damage
    return 0


def weapon_notes(item, gear_row) -> list[str]:
    rules = rules_for(gear_row)
    notes = list(rules.weapon_notes)
    if adjustment := weapon_damage_adjustment(item, gear_row):
        notes.append(f"{gear_row.material.name}: {adjustment} Schaden eingerechnet (mind. 1)")
    return notes


def material_summary(item, gear_row) -> list[str]:
    """Short effect lines for the gear entry, by what the item is."""
    rules = rules_for(gear_row)
    kind = item_kind(item)
    lines: list[str] = []
    if kind and (kind.startswith("armor_") or kind == "shield"):
        if rules.lighter_weight_class and item.armor_weight_class:
            lighter = effective_weight_class(item, gear_row)
            if lighter != item.armor_weight_class:
                lines.append(f"gilt für Bewegung als {_WEIGHT_CLASS_LABEL[lighter]}e Rüstung (nicht für den Umgang)")
        if rules.max_dex_increase and item.max_dex_bonus is not None:
            lines.append(f"max. GE-Bonus +{rules.max_dex_increase}")
        if rules.check_penalty_reduction and item.armor_check_penalty:
            lines.append(f"Rüstungsmalus −{rules.check_penalty_reduction} (inkl. Meisterarbeit, mind. 0)")
        if value := rules.damage_reduction.get(item.armor_weight_class or ""):
            lines.append(f"SR {value}/{rules.damage_reduction_bypass or '–'}")
        if rules.energy_resistance:
            lines.append(f"Resistenz {rules.energy_resistance[0]} {rules.energy_resistance[1]}")
        if rules.fly_bonus:
            lines.append(f"+{rules.fly_bonus} Kompetenzbonus auf Fliegen")
        lines.extend(rules.armor_notes)
    elif kind in ("weapon", "ammunition"):
        lines.extend(weapon_notes(item, gear_row))
    if gear_row.material and gear_row.material.counts_as_masterwork:
        lines.append("gilt als Meisterarbeit")
    return lines


_WEIGHT_CLASS_LABEL = {"light": "leicht", "medium": "mittelschwer", "heavy": "schwer"}
