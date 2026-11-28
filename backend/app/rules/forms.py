"""Forms (Gestalt) — roadmap slice 13, modelling decided 2026-11-28: one
Gestalt effect, one generic form computation, small per-source handlers.

Tiergestalt is defined in its own text as "works like Bestiengestalt I
except …", so a Tiergestalt form and a cast Bestiengestalt share the whole
computation (`resolve_form`: creature × form-spell row, both pure data from
`models/creature.py`). What differs per *source* is only unlocking, cost and
duration — `FORM_SOURCE_HANDLERS`, keyed by the source's own id (the spell,
or the class ability), returns a `FormSource`. This file holds the spells'
slice (one factory: "exactly my own tier"); the Tiergestalt variants live
with their class (`rules/classes/druide.py`, `jaeger.py`) and merge in via
`rules/handlers.py`, like every other handler family.

Gestaltwechsel rules applied (PRD Grundregelwerk, Magie):
- size bonuses/penalties and natural armor per the spell's size row;
- the creature's movement modes and abilities only as far as the spell's
  list allows, capped at its ranges (the fly maneuverability is the
  spell's); the base land speed always becomes the creature's;
- +20 Verkleiden;
- gear melds for Tier, Drache, Elementar, magische Bestie, Pflanze and
  Ungeziefer forms (`FormState.melds_gear`; what that switches off is
  `sheet.py`'s side: armor and shield bonuses, weapons);
- one form at a time, and size-changing effects don't work during a form
  (`active_form_effect`, read by `rules/size.py` and `rules/effects.py`).
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING
from uuid import UUID

from .context import CharacterContext
from .modifiers import Modifier, ModifierTarget, NaturalAttack

if TYPE_CHECKING:
    from ..models.effect import CharacterEffect

BESTIENGESTALT_I = UUID("677f1073-fab2-5fb9-a163-646db17ebb2d")
BESTIENGESTALT_II = UUID("1b286d31-f46e-5996-8643-ce6cc7d403fd")
BESTIENGESTALT_III = UUID("e08400c6-b9bc-5955-b1d0-6cc96c75646d")

# Form spells with a `base_form_spell_sizes`/`…_transfers` table, by name —
# Tiergestalt's level tables name their forms. A form without a table yet
# (Elementargestalt, Pflanzengestalt: thick pass) is simply not offered.
FORM_SPELL_IDS: dict[str, UUID] = {
    "Bestiengestalt I": BESTIENGESTALT_I,
    "Bestiengestalt II": BESTIENGESTALT_II,
    "Bestiengestalt III": BESTIENGESTALT_III,
}

TIER = "Tier"
MELDING_TYPES = frozenset({"Tier", "Drache", "Elementar", "Magische Bestie", "Pflanze", "Ungeziefer"})
ROUNDS_PER_HOUR = 600
VERKLEIDEN_SKILL_ID = UUID("22c5835f-bdd0-415c-a0cd-23899325e702")
DISGUISE_BONUS = 20


@dataclass(frozen=True)
class FormSource:
    """What one source lets a character take right now.

    - `spell_ids`: the form spells whose rules may apply, weakest first. A
      character may pick a weaker one (Schnelle Tiergestalt: Tiergestalt as
      a move/swift action with a lower effective druid level — the action
      itself isn't modelled, the lower tier is just a pick).
    - `creature_types`: an extra restriction on top of the spell table
      (Tiergestalt: only "Tier", though Bestiengestalt III also allows
      magical beasts); `None` = whatever the spell allows.
    - `duration_rounds`: pre-fill for the activation form; `None` when it
      depends on the caster level entered at activation (a cast spell).
    - `is_tiergestalt`: whether Tiergestalt-only rules apply (Kraftvolle
      Tiergestalt, In Tiergestalt zaubern, the Druide's favored-class
      bonus) — not to a cast Bestiengestalt."""

    spell_ids: tuple[UUID, ...]
    creature_types: frozenset[str] | None
    duration_rounds: int | None
    is_tiergestalt: bool


def tiergestalt_source(
    effective_level: int, forms_by_level: Iterable[tuple[int, str]], creature_types: frozenset[str]
) -> FormSource | None:
    """A Tiergestalt variant's `FormSource` at `effective_level` (Druide
    level, Jäger level, …): the forms its table unlocks by then, 1 hour per
    level. `None` before the first form."""
    spell_ids = tuple(
        FORM_SPELL_IDS[name] for min_level, name in forms_by_level if effective_level >= min_level and name in FORM_SPELL_IDS
    )
    if not spell_ids:
        return None
    return FormSource(spell_ids, creature_types, effective_level * ROUNDS_PER_HOUR, is_tiergestalt=True)


def _spell_source(spell_id: UUID) -> Callable[[CharacterContext], FormSource | None]:
    def handler(context: CharacterContext) -> FormSource | None:
        del context
        return FormSource((spell_id,), None, None, is_tiergestalt=False)

    return handler


FORM_SOURCE_HANDLERS: dict[UUID, Callable[[CharacterContext], FormSource | None]] = {
    spell_id: _spell_source(spell_id) for spell_id in FORM_SPELL_IDS.values()
}


def is_form_effect(effect: "CharacterEffect") -> bool:
    # `getattr`: rule tests pass lightweight stand-ins for effect rows.
    return getattr(effect, "creature_id", None) is not None


def active_form_effect(context: CharacterContext) -> "CharacterEffect | None":
    """The character's active form, if any — at most one (a new form
    replaces the old one at activation)."""
    return next((effect for effect in context.active_effects if is_form_effect(effect)), None)


# ---- the form computation: creature × spell row ----


@dataclass(frozen=True)
class FormSizeRow:
    creature_type: str
    size: str
    ability_modifiers: dict[str, int]
    natural_armor: int


@dataclass(frozen=True)
class FormTransfer:
    speed_mode: str | None
    ability_id: UUID | None
    max_range_m: float | None
    fly_maneuverability: str | None


@dataclass(frozen=True)
class FormCreature:
    name: str
    creature_type: str
    size: str
    speeds: dict[str, float]
    natural_attacks: list[dict]
    # ability id -> the creature's own range (None: no range)
    abilities: dict[UUID, float | None]


@dataclass
class FormState:
    creature_name: str
    spell_name: str
    size: str
    melds_gear: bool
    is_tiergestalt: bool
    modifiers: list[Modifier] = field(default_factory=list)
    # mode -> meters; `land` is always present (0 for a creature without
    # one, e.g. Hai)
    speeds: dict[str, float] = field(default_factory=dict)
    fly_maneuverability: str | None = None
    # transferred abilities, ability id -> effective range (None: no range)
    abilities: dict[UUID, float | None] = field(default_factory=dict)
    natural_attacks: list[NaturalAttack] = field(default_factory=list)


def _capped(own: float | None, cap: float | None) -> float | None:
    if own is None:
        return cap if cap is not None else None
    return own if cap is None else min(own, cap)


def resolve_form(
    creature: FormCreature,
    spell_name: str,
    size_row: FormSizeRow,
    transfers: Iterable[FormTransfer],
    *,
    is_tiergestalt: bool,
) -> FormState:
    """What `creature` taken under `spell_name`'s rules does. Abilities and
    movement modes the creature has but the spell doesn't list are dropped;
    a listed one the creature lacks isn't granted."""
    source = f"Gestalt ({creature.name})"
    modifiers = [
        Modifier(
            source=source,
            type="size" if value > 0 else "untyped",
            value=value,
            target=ModifierTarget.SCORE,
            target_id=ability,
        )
        for ability, value in size_row.ability_modifiers.items()
    ]
    if size_row.natural_armor:
        modifiers.append(Modifier(source=source, type="natural", value=size_row.natural_armor, target=ModifierTarget.AC))
    modifiers.append(
        Modifier(
            source=source, type="untyped", value=DISGUISE_BONUS, target=ModifierTarget.SKILL, target_id=str(VERKLEIDEN_SKILL_ID)
        )
    )

    speeds: dict[str, float] = {"land": creature.speeds.get("land", 0)}
    fly_maneuverability = None
    abilities: dict[UUID, float | None] = {}
    for transfer in transfers:
        if transfer.speed_mode is not None:
            own = creature.speeds.get(transfer.speed_mode)
            if own:
                speeds[transfer.speed_mode] = _capped(own, transfer.max_range_m)
                if transfer.speed_mode == "fly":
                    fly_maneuverability = transfer.fly_maneuverability
        elif transfer.ability_id in creature.abilities:
            abilities[transfer.ability_id] = _capped(creature.abilities[transfer.ability_id], transfer.max_range_m)

    return FormState(
        creature_name=creature.name,
        spell_name=spell_name,
        size=size_row.size,
        melds_gear=creature.creature_type in MELDING_TYPES,
        is_tiergestalt=is_tiergestalt,
        modifiers=modifiers,
        speeds=speeds,
        fly_maneuverability=fly_maneuverability,
        abilities=abilities,
        natural_attacks=[
            NaturalAttack(
                name=row["name"],
                count=row["count"],
                damage_dice=row["dice"] or "",
                damage_type=row["damage_type"] or "",
                base_size=creature.size,
                is_secondary=row["secondary"],
                note=row.get("note"),
                alternative=row.get("alternative", False),
            )
            for row in creature.natural_attacks
        ],
    )
