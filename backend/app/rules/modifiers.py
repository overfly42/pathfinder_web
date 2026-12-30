"""Shared bonus-stacking primitive (roadmap slice 4's "shared modifier/
bonus-stacking design", built here so slice 5 (effects) can reuse it without
a second implementation — see `readme.md`'s Guiding Decisions).

PF1e stacking rule: two bonuses of the same named type don't stack (only the
higher applies); dodge/circumstance/untyped bonuses always stack with
anything, including each other. Penalties (negative values) always stack,
whatever their type — the type cap only ever picks between *bonuses*
(fixed 2026-10-17: a typed penalty used to be dropped, because the per-type
maximum started from 0). "armor"/"shield" (`sheet.py`'s AC from
equipped gear) and "enhancement" (`sheet.py`'s gear-granted ability-score
bonuses) are the types actually produced today; the type-max logic for
everything else is inert until effects start contributing other typed
bonuses (e.g. a spell granting natural armor or deflection).

`target`/`target_id` say *which* stat a `Modifier` applies to — the vocabulary
the unified ability-effect registry (`rules/handlers.py`) is keyed against, so
one `HANDLERS: dict[UUID, Callable[[], list[Modifier]]]` can serve every
computed stat instead of a separate handler dict per stat (see the
CLAUDE.md-guided design discussion this followed). `target_id` disambiguates
within a `target` that isn't a single fixed slot: which ability score
(`"ST"`/`"GE"`/...) for `SCORE`, or `None` for a player-chosen one (e.g.
Human's flex bonus); which skill (`BaseSkill.id` as `str`) for `SKILL`, or `None` for every
skill (Feste Hoffnung).
`AC`/`SPEED`/`SAVE_*` each have exactly one slot, so `target_id` stays `None`
for those. `SAVE_*`/`SKILL` have no producing handler yet — reserved, same
"inert until used" state the stacking-type comment above already documents
for AC's own bonus types."""

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

# Raises an existing natural armor bonus (the feat Verbesserte Natürliche
# Rüstung): adds up like an untyped bonus, but is still natural armor.
NATURAL_ARMOR_INCREASE = "natural_increase"

ALWAYS_STACKS = {"dodge", "circumstance", "untyped", NATURAL_ARMOR_INCREASE}

# AC modifier types a touch attack ignores: armor, shield and natural armor,
# each including its enhancement bonus. "enhancement" on `AC` is always one
# to natural armor (Rindenhaut, Amulett der natürlichen Rüstung); a worn
# armor's/shield's own is already part of its "armor"/"shield" modifier.
TOUCH_IGNORED_AC_TYPES = {"armor", "shield", "natural", "enhancement", NATURAL_ARMOR_INCREASE}


class ModifierTarget(StrEnum):
    SCORE = "score"
    AC = "ac"
    SPEED = "speed"
    SAVE_FORT = "save_fort"
    SAVE_REF = "save_ref"
    SAVE_WILL = "save_will"
    SKILL = "skill"
    # Melee attack rolls/melee+thrown damage rolls (`sheet.py`'s
    # `_build_weapon_attacks` computed readout) — first producer is
    # Kampfrausch's flat +2 (`rules/classes/barbarian.py`). Single slot, no
    # `target_id`, same as AC/SPEED/SAVE_*.
    ATTACK = "attack"
    DAMAGE = "damage"
    # Every weapon attack/damage roll, melee *and* ranged (natural attacks
    # included) — unlike ATTACK/DAMAGE above, which are melee-only. First
    # producer is the Paladin's Böses niederstrecken ("zu allen
    # Angriffswürfen", `rules/classes/paladin.py`).
    ANY_ATTACK = "any_attack"
    ANY_DAMAGE = "any_damage"
    # Konzentrationswürfe (`sheet.py`'s `_build_concentration`) — first
    # producer is Fokussierter Verstand's flat +2 trait bonus
    # (`rules/traits.py`). Single slot, no `target_id`, same as AC/SPEED/
    # SAVE_*: unlike SKILL, a class's own caster-level+ability-mod base
    # isn't itself a `Modifier` (computed directly in `sheet.py`), only the
    # bonuses stacked on top of it are.
    CONCENTRATION = "concentration"
    # A non-land movement mode's own speed in meters — distinct from SPEED
    # (land speed), which every character has; this only exists for a
    # character who actually has the mode. First producer is Katzenvolk's
    # "Kletterer" alternate racial trait (`rules/speed.py`, 6 m climb speed).
    # Single slot, no `target_id`, same as SPEED — a second producer (e.g. a
    # spell like Spinnenklettern) would stack onto this the same way a class
    # ability stacks onto land speed.
    CLIMB_SPEED = "climb_speed"
    # A swim speed, the water-mode mirror of CLIMB_SPEED above — same
    # "only exists for a character who actually has the mode" shape. First
    # producer is Hexenmeister's Meeresblutlinie "Aquatische Anpassung"
    # (`rules/classes/hexenmeister.py`), reachable either as a real
    # Hexenmeister's own class ability or via the Sekundärklasse alternate
    # rule (`rules/secondary_class.py`); resolved the generic
    # `granted_ability_modifiers` way (`rules/handlers.py`), not through a
    # dedicated `speed.py` function the way CLIMB_SPEED's race-only
    # `race_climb_speed` is, since this one comes from a granted class
    # ability rather than a race grant.
    SWIM_SPEED = "swim_speed"
    # A fly speed in meters — like CLIMB_SPEED/SWIM_SPEED, only present for a
    # character who actually has the mode. First producer is Mystiker's
    # Luftschwingen (`rules/classes/mystiker.py`), an activatable revelation,
    # so it reaches `sheet.py` through `character_modifiers`' active-effect
    # branch. Single slot, no `target_id`. Maneuverability (a label, not a
    # number) rides along as `Modifier.detail`.
    FLY_SPEED = "fly_speed"
    # A burrow speed in meters — same "only present for a character who has
    # the mode" shape as CLIMB/SWIM/FLY (roadmap slice 10 step 2a, needed by
    # companion species like the badger; no PC source yet).
    BURROW_SPEED = "burrow_speed"
    # Senses (`rules/senses.py`) — present only for a character who has the
    # sense, like the movement modes above. A grant is typed "sense" (only
    # the longest range counts: Gesteigerte Dunkelsicht's 27 m beats the
    # base 18 m), a "range increases by X if already present" clause is
    # untyped and adds on top. A sense without a range carries value 0;
    # its target key existing is what marks it present. `detail` carries a
    # drawback to show with it (lichtempfindlich).
    DARKVISION = "darkvision"
    LOW_LIGHT_VISION = "low_light_vision"
    SCENT = "scent"
    # Defenses (`rules/defenses.py`), typed `DEFENSE_TYPE` so the highest of
    # several sources counts. Zauberresistenz is a single slot;
    # Schadensreduzierung's `target_id` is what overcomes it ("Böses",
    # "–"), Energieresistenz's the energy type ("Kälte").
    SPELL_RESISTANCE = "spell_resistance"
    DAMAGE_REDUCTION = "damage_reduction"
    ENERGY_RESISTANCE = "energy_resistance"
    # Kampfmanöverbonus (`sheet.py`'s `bab + str_mod + …`) — first producer
    # is the size category's special size modifier (`rules/size.py`).
    CMB = "cmb"
    # Extra maximum hit points on top of the per-level rolls and KO — first
    # producer is the Katzenvolk Druide's favored-class bonus on the
    # companion (roadmap slice 10 step 3, `rules/companions.py`).
    HIT_POINTS = "hit_points"
    # Damage of natural attacks only (melee weapons don't get it) — first
    # producer is the Ork Druide's favored-class bonus on the companion.
    NATURAL_DAMAGE = "natural_damage"
    # Enhancement bonus on attack *and* damage rolls of natural attacks and
    # unarmed strikes, no other weapon — Amulett/Armschienen der mächtigen
    # Fäuste (`rules/items.py`).
    NATURAL_ENHANCEMENT = "natural_enhancement"
    # Kampfmanöverabwehr (`sheet.py`'s inline `10 + bab + str_mod + dex_mod`
    # formula) — first producer is Mönch's Rüstungsklassenbonus
    # (`rules/classes/moench.py`), which grants the same value to both AC
    # and CMD. Single slot, no `target_id`, same as AC/SPEED/SAVE_*. Unlike
    # AC, nothing else (gear, dodge bonuses) feeds this yet — PF1e's own
    # rule that dodge bonuses also apply to CMD isn't modeled here, only
    # this one ability's explicit "RK- und KMV-Bonus" grant is.
    CMD = "cmd"
    # Initiative (`sheet.py`'s `dex_mod + …`) — first producers are
    # Verbesserte Initiative (`rules/feats.py`) and the Reaktionsschnell
    # trait (`rules/traits.py`). Single slot, no `target_id`.
    INITIATIVE = "initiative"


@dataclass
class Modifier:
    source: str
    type: str
    value: int
    target: ModifierTarget
    target_id: str | None = None
    # Free-text presentation detail a number can't carry (FLY_SPEED's
    # maneuverability label); never read by stacking.
    detail: str | None = None


@dataclass(frozen=True)
class SkillNote:
    """A *conditional* skill bonus — one that only applies in some
    situation the sheet can't itself detect (Seeräuber's Wilder Seemann
    only applies in water/on ships/at the coast; Sprung's Volksbonus only
    applies to a jump check, not Akrobatik's other uses) — sibling to
    `Modifier`, deliberately not a `Modifier`: everything that reaches
    `stack()`/`stack_by_target()` is treated as unconditionally active and
    folded straight into a stat's displayed value, which would be wrong
    here. `sheet.py`'s `_build_skills` is the only consumer — it renders
    every `SkillNote` targeting a skill as that skill's info `note` (never
    added to `value`) and is where `title`/`modifier_label`/`detail` end up
    in the sentence; this dataclass only carries the ingredients, not
    presentation logic, same "handler computes, sheet.py formats" split
    `Modifier`/`stack_by_target` already keep.

    Produced by two different kinds of source, per `rules/handlers.py`'s
    `SITUATIONAL_SKILL_HANDLERS` docstring:
    - id-keyed (granted class ability or feat) — `value` is already fully
      resolved by the handler (e.g. scaled by grant count), no further
      conditioning needed.
    - universal (`rules/speed.py`'s jump bonus) — applies to every
      character regardless of composition, so it's never looked up by id
      at all; called directly and unconditionally instead."""

    skill_id: UUID
    # The note's leading label, e.g. "Wilder Seemann (im Wasser, auf
    # Schiffen, an der Küste)" or "Sprung (Hoch-/Weitsprung)".
    title: str
    # The bonus's own name inside the "skill total + this" breakdown, e.g.
    # "Wilder Seemann" or "Volksbonus/-malus" — usually equal to `title`
    # minus its parenthetical, but kept separate since they diverge for
    # Sprung.
    modifier_label: str
    value: int
    # Trailing free text after the value, e.g. jump's
    # " bei 9 m Bewegungsrate, 4 pro volle 3 m über/unter 9 m" — empty for
    # notes with nothing more to add.
    detail: str = ""


@dataclass(frozen=True)
class NaturalAttack:
    """A bite/claw/etc.-style natural weapon attack a race or class ability
    grants (e.g. Halb-Ork's Reißzähne, Entfesselter Barbar's
    Bestientotem-Klauen) — sibling to `Modifier`/`SkillNote`, not a
    `Modifier`: it isn't a bonus to fold into an existing stat, it's a whole
    extra attack-roll/damage-roll line `sheet.py`'s `_build_natural_attacks`
    turns into a `WeaponAttack`-shaped entry so it renders in the sheet's
    existing "Waffen" section alongside equipped-weapon attacks. Dice/type/
    count are fixed per ability for its `base_size`; `sheet.py` scales the
    dice to the character's resolved size (`rules/size.py`). Whether a manufactured weapon
    is wielded (full vs. half BAB/Str) is resolved uniformly by
    `_build_natural_attacks` itself, not per handler — but a handler *does*
    still take `CharacterContext`, because not every natural attack is
    unconditionally present: a rage power's claws (Entfesselter Barbar's
    Bestientotem) only manifest while actually raging
    (`context.active_effects`), unlike a racial bite (always present)
    — the same "return nothing if the condition isn't met" shape
    `HANDLERS` entries already use, just returning `NaturalAttack | None`
    instead of `list[Modifier]`."""

    name: str
    count: int
    damage_dice: str
    damage_type: str
    # The creature size `damage_dice` is given for (roadmap slice 10 step 2a):
    # `sheet.py` steps the dice by the difference to the character's actual
    # size (`rules/size.py`'s `step_damage`) — a Small race's bite deals less
    # than a Medium one's, Person vergrößern makes it hit harder. Companion
    # species rows will give their dice per advancement stage instead.
    base_size: str = "Mittelgroß"
    # PF1e primary vs. secondary natural attack (a tail slap is secondary by
    # nature): a secondary one always rolls at BAB −5 and adds only ½ ST to
    # damage; a primary one only becomes secondary while a manufactured
    # weapon is wielded.
    is_secondary: bool = False
    # A rider or explanation shown with the attack ("Zu-Fall-bringen", "nur
    # gegen einen festgehaltenen Gegner").
    note: str | None = None
    # Not part of the normal attack routine — an "… oder …" alternative
    # (Krokodil's Schwanzschlag) or a special attack (Krallen against a
    # grappled foe, Würgen, Spucken): listed, but it doesn't count as another
    # attack for the 1½ ST / primary-secondary rules.
    alternative: bool = False


def _always_counts(modifier: Modifier) -> bool:
    """Stacks with everything: an always-stacking type, or any penalty."""
    return modifier.type in ALWAYS_STACKS or modifier.value < 0


def stack(modifiers: list[Modifier]) -> int:
    total = 0
    best_by_type: dict[str, int] = {}
    for modifier in modifiers:
        if _always_counts(modifier):
            total += modifier.value
        else:
            best_by_type[modifier.type] = max(best_by_type.get(modifier.type, 0), modifier.value)
    return total + sum(best_by_type.values())


def contributing(modifiers: list[Modifier]) -> list[Modifier]:
    """Same type-cap rule as `stack()` (`ALWAYS_STACKS` types and penalties
    all count; every other type only counts its highest bonus), but returns the
    surviving `Modifier`s themselves instead of collapsing them to a single
    int — for provenance/breakdown display (`sheet.py`'s skill/AC breakdown),
    where the caller needs to know *which* modifiers actually counted toward
    the total, not just the total itself. `sum(m.value for m in
    contributing(mods)) == stack(mods)` always holds."""
    result: list[Modifier] = []
    best_by_type: dict[str, Modifier] = {}
    for modifier in modifiers:
        if _always_counts(modifier):
            result.append(modifier)
        else:
            current = best_by_type.get(modifier.type)
            if current is None or modifier.value > current.value:
                best_by_type[modifier.type] = modifier
    result.extend(best_by_type.values())
    return result


def group_by_target(modifiers: list[Modifier]) -> dict[tuple[ModifierTarget, str | None], list[Modifier]]:
    """Groups every `Modifier` by `(target, target_id)` — the shared first
    step `stack_by_target` (the summed total) and any breakdown/provenance
    caller (the raw list, via `contributing`) both need, factored out so
    `sheet.py` can compute both from the same grouping pass rather than
    grouping twice."""
    by_key: dict[tuple[ModifierTarget, str | None], list[Modifier]] = {}
    for modifier in modifiers:
        by_key.setdefault((modifier.target, modifier.target_id), []).append(modifier)
    return by_key


def stack_by_target(modifiers: list[Modifier]) -> dict[tuple[ModifierTarget, str | None], int]:
    """`readme.md`'s "Request pipeline" step 4 in one call: group every
    `Modifier` by `(target, target_id)` and `stack()` each group, once, up
    front — rather than every consumer re-filtering the same flat list and
    calling `stack()` itself (`sheet.py` used to do this once per save, once
    per skill row, ...). Callers look up their own key; a `(target,
    target_id)` pair with no contributing modifiers simply isn't a key, so
    callers should default to 0 (`dict.get(key, 0)`).

    Callers whose modifiers come from more than one source (e.g. AC: both
    composition-driven modifiers and gear's own armor/shield bonus) must
    combine them into one list *before* calling this — grouping/stacking
    them separately and adding the two results back together would break
    the same-type-cap rule across sources (two "armor"-type bonuses from
    different origins still don't stack)."""
    return {key: stack(group) for key, group in group_by_target(modifiers).items()}
