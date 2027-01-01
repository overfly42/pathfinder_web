"""The unified ability-effect handler registry: one `HANDLERS: dict[UUID,
Callable[[CharacterContext], list[Modifier]]]` covering every ability id this
codebase can actually compute an effect for, regardless of which catalog
it's a row in (`BaseRaceAbility`, `BaseClassAbility`, active-effect source
ids, ...). This is the registry CLAUDE.md describes — "computing what an
ability actually does is always resolved by a Python-side handler function,
looked up by the ability's own UUID" — kept as one dict so every consumer
shares one lookup instead of each subsystem inventing its own handler dict.

Real integration point (2026-08-11, closing the gap the previous revision of
this module left open): every consumer that used to import a per-family
`HANDLERS`/`EFFECT_HANDLERS` slice directly now imports it from here instead
(`routers/races.py`, `models/character.py`, `sheet.py`'s `character_modifiers`
below) — the merged dict is the one every caller actually goes through, not
just documentation of the target shape.

Composition (which ability ids a given character actually has) stays
resolved separately per source — race grants are unconditional
(`routers/races.py`), class grants are level/archetype/option-gated and
repeat-count-aware (`sheet.py`'s `granted_class_ability_ids`, `rules/speed.py`'s
`class_speed_bonus`) — since those gating rules differ by source and have
nothing to do with computing an effect. Only the "what does this ability id
compute" half is shared here.

Each source module authors its own slice of `HANDLERS` locally, for the
same locality/git-blame reason `base_class_abilities.json`/
`base_race_abilities.json` stay separate fixture files rather than one
combined one; this module only merges them. Race-tied content stays split
by mechanic (`race_abilities.py` for ability-score bonuses, `speed.py` for
base land speed) since there are few races and each one's handlers are
trivial one-liners; class-tied content is split by *class* instead
(`rules/classes/`, one file per class, e.g. `barbarian.py` — CLAUDE.md's
"Working Conventions") since PF1e's ~40 classes/archetypes each have many
individually complex features, a very different growth shape than races'.
Non-class-tied active effects (conditions/poisons/diseases) stay in
`effects.py`. Ability ids are globally unique across catalogs (each is its
own hand-frozen UUID, see `race_abilities.py`'s docstring), so the merge can
never silently shadow one source's handler with another's.

Every entry takes the uniform `CharacterContext` signature (`rules/context.py`,
`roadmap.md`'s "Uniform CharacterContext handler signature") as of
2026-08-10/11 — `rules/effects.py`'s `EFFECT_HANDLERS` is folded in here too
now that the signature difference that used to keep it separate is gone (see
that module's docstring).

## `SITUATIONAL_SKILL_HANDLERS` — conditional skill bonuses (2026-08-16)

`HANDLERS`' `Modifier`s are all unconditional: whatever a handler returns
gets stacked and folded straight into a stat's displayed value. Some PF1e
bonuses genuinely aren't unconditional — they only apply in a situation the
sheet has no way to detect on its own (Seeräuber's Wilder Seemann only
applies in water/on ships/at the coast; Akrobatik's jump-specific Volksbonus
only applies to a jump check, not Akrobatik's other uses). Folding one of
these into `value` would silently misrepresent the character (a dry-land
Klettern check shouldn't get Wilder Seemann's bonus). `SITUATIONAL_SKILL_HANDLERS:
dict[UUID, Callable[[CharacterContext], list[SkillNote]]]` is the parallel
registry for exactly this shape — `SkillNote` (`rules/modifiers.py`) instead
of `Modifier`, and `sheet.py`'s `_build_skills` renders every note as that
skill's info `note` rather than adding it to `value`.

Three scopes a conditional bonus's *trigger* can take, and how each is modeled:

1. **Only with a given class** (a granted class ability, gated by level/
   archetype/replacement — e.g. Wilder Seemann): keyed by that ability's own
   id in `SITUATIONAL_SKILL_HANDLERS`, contributed by the owning class's own
   file (`rules/classes/<class>.py`) and merged in via `rules/classes`, same
   pipeline `HANDLERS` already uses. Composition gating (does this character
   actually have the ability right now) is already fully resolved upstream
   by `sheet.py`'s `granted_class_ability_ids` before it ever reaches this
   registry — a handler here only computes magnitude, the same division of
   labor `HANDLERS` keeps.
2. **Only with a specific talent (feat)**: the *same* `SITUATIONAL_SKILL_HANDLERS`
   dict, just keyed by a feat's id instead of a class ability's — catalog ids
   are globally unique across every family (the same guarantee that already
   lets `HANDLERS` merge race/class/effect ids into one dict without
   collision), so a feat-granted entry needs no dict of its own. No feat
   needs this yet, so nothing is registered for it today — the resolution
   loop below already checks `context.feat_ids`/`context.trait_ids` against
   this one merged dict regardless, so the day one does, it's a one-file
   addition with zero changes here or in `sheet.py`, the same promise
   `HANDLERS` already makes for unconditional effects.
3. **For every character, unconditionally** (nothing grants it — e.g. the
   jump bonus, an automatic consequence of resolved speed): NOT a
   `SITUATIONAL_SKILL_HANDLERS` entry, because there's no ability/feat/trait
   id to key a lookup off in the first place (same reasoning `jump_skill_bonus`
   already had for staying out of `HANDLERS`). `rules/speed.py`'s
   `jump_skill_note` stays a small function `sheet.py` calls directly and
   unconditionally for every character — forcing it through an id-keyed
   registry it structurally doesn't have an id for would be a worse fit, not
   a cleaner one. It shares `SkillNote` as its output shape purely so
   `_build_skills` has one rendering path regardless of which scope produced
   a given note.

## `CLASS_SKILL_GRANTS` — "X is always a class skill" (2026-09-05, "Begabt")

Same trigger-id-keyed shape as `SITUATIONAL_SKILL_HANDLERS`, for the other
common trait/feat clause PF1e pairs with a skill bonus: "and this skill is
always a class skill for you." Not a `Modifier` — class-skill status isn't a
stat value, it's membership in `sheet.py`'s `class_skill_ids` set — so this
is `dict[UUID, frozenset[UUID]]` (skill ids granted, not a callable) rather
than reusing `HANDLERS`' `Callable[[CharacterContext], list[Modifier]]`
shape; none of the traits with this clause found so far condition the grant
on any character state, so a plain value needs no `CharacterContext` to
resolve. `granted_class_skill_ids()` below resolves it against
`context.trait_ids` (only traits contribute today; a future feat with the
same clause merges in via `feats.py`'s own slice, same "one merged dict,
zero changes here" promise `SITUATIONAL_SKILL_HANDLERS` already makes)."""

from collections.abc import Callable, Iterable
from uuid import UUID

from .classes import APPLIED_OUTSIDE_HANDLERS_IDS as _CLASS_APPLIED_OUTSIDE_HANDLERS_IDS
from .classes import CLASS_SKILL_GRANTS as _CLASS_CLASS_SKILL_GRANTS
from .classes import CLASS_SKILL_REMOVALS as _CLASS_CLASS_SKILL_REMOVALS
from .classes import COMPANION_EFFECT_IDS as _CLASS_COMPANION_EFFECT_IDS
from .classes import DAILY_LIMIT_UNIT_LABEL as _CLASS_DAILY_LIMIT_UNIT_LABEL
from .classes import DAILY_LIMITS as _CLASS_DAILY_LIMITS
from .classes import EFFECT_OPTION_LIMITS as _CLASS_EFFECT_OPTION_LIMITS
from .classes import FORM_SOURCE_HANDLERS as _CLASS_FORM_SOURCE_HANDLERS
from .forms import FORM_SOURCE_HANDLERS as _SPELL_FORM_SOURCE_HANDLERS
from .forms import FormSource
from .classes import FEATURE_SUMMARY_HANDLERS as _CLASS_FEATURE_SUMMARY_HANDLERS
from .classes import SPELL_LIKE_ABILITY_HANDLERS as _CLASS_SPELL_LIKE_ABILITY_HANDLERS
from .classes import HANDLERS as _CLASS_HANDLERS
from .classes import NATURAL_ATTACK_HANDLERS as _CLASS_NATURAL_ATTACK_HANDLERS
from .classes import ON_END as _CLASS_ON_END
from .classes import PARTIAL_EFFECT_NOTES as _CLASS_PARTIAL_EFFECT_NOTES
from .classes import POOL_COST_AT_ACTIVATION as _CLASS_POOL_COST_AT_ACTIVATION
from .classes import POOL_SOURCE_ID as _CLASS_POOL_SOURCE_ID
from .classes import SAVE_DC_HANDLERS as _CLASS_SAVE_DC_HANDLERS
from .classes import SITUATIONAL_SKILL_HANDLERS as _CLASS_SITUATIONAL_SKILL_HANDLERS
from .classes import SPELL_SLOT_DELTA as _CLASS_SPELL_SLOT_DELTA
from .classes import TEMP_HP_GRANTS as _CLASS_TEMP_HP_GRANTS
from .classes import WEAPON_BONUS_DAMAGE_HANDLERS as _CLASS_WEAPON_BONUS_DAMAGE_HANDLERS
from .classes import WEAPON_ENHANCEMENT_HANDLERS as _CLASS_WEAPON_ENHANCEMENT_HANDLERS
from .classes import WEAPON_PROFICIENCY_HANDLERS as _CLASS_WEAPON_PROFICIENCY_HANDLERS
from .context import CharacterContext
from .effects import EFFECT_HANDLERS as _EFFECT_HANDLERS
from .feats import COMPUTED_OUTSIDE_HANDLERS_FEAT_IDS as _FEAT_APPLIED_OUTSIDE_HANDLERS_IDS
from .feats import DAILY_LIMITS as _FEAT_DAILY_LIMITS
from .feats import DYNAMIC_CLASS_SKILL_GRANT_FEAT_IDS as _FEAT_DYNAMIC_CLASS_SKILL_GRANT_IDS
from .feats import HANDLERS as _FEAT_HANDLERS
from .feats import SAVE_DC_HANDLERS as _FEAT_SAVE_DC_HANDLERS
from .modifiers import Modifier, ModifierTarget, NaturalAttack, SkillNote
from .race_abilities import APPLIED_OUTSIDE_HANDLERS_IDS as _RACE_APPLIED_OUTSIDE_HANDLERS_IDS
from .race_abilities import CLASS_SKILL_GRANTS as _RACE_CLASS_SKILL_GRANTS
from .race_abilities import HANDLERS as _RACE_ABILITY_HANDLERS
from .race_abilities import NATURAL_ATTACK_HANDLERS as _RACE_NATURAL_ATTACK_HANDLERS
from .race_abilities import PARTIAL_EFFECT_NOTES as _RACE_PARTIAL_EFFECT_NOTES
from .race_abilities import SPELL_LIKE_ABILITY_HANDLERS as _RACE_SPELL_LIKE_ABILITY_HANDLERS
from .race_abilities import WEAPON_PROFICIENCY_HANDLERS as _RACE_WEAPON_PROFICIENCY_HANDLERS
from .senses import HANDLERS as _SENSE_HANDLERS
from .size import BASE_SIZE_BY_ABILITY as _BASE_SIZE_BY_ABILITY
from .speed import HANDLERS as _SPEED_HANDLERS
from .traits import CLASS_SKILL_GRANTS as _TRAIT_CLASS_SKILL_GRANTS
from .traits import DYNAMIC_CLASS_SKILL_GRANT_TRAIT_IDS as _TRAIT_DYNAMIC_CLASS_SKILL_GRANT_IDS
from .traits import SKILL_ABILITY_SUBSTITUTIONS as _TRAIT_SKILL_ABILITY_SUBSTITUTIONS
from .traits import HANDLERS as _TRAIT_HANDLERS

HANDLERS: dict[UUID, Callable[[CharacterContext], list[Modifier]]] = {
    **_RACE_ABILITY_HANDLERS,
    **_SPEED_HANDLERS,
    **_SENSE_HANDLERS,
    **_EFFECT_HANDLERS,
    **_CLASS_HANDLERS,
    **_FEAT_HANDLERS,
    **_TRAIT_HANDLERS,
}

# Scopes 1/2 of this module's own "SITUATIONAL_SKILL_HANDLERS" docstring
# section above — only classes contribute today; a future feat-granted entry
# merges in here the same way.
SITUATIONAL_SKILL_HANDLERS: dict[UUID, Callable[[CharacterContext], list[SkillNote]]] = {
    **_CLASS_SITUATIONAL_SKILL_HANDLERS,
}

# This module's own "CLASS_SKILL_GRANTS" docstring section above — traits
# and granted class abilities (the Göttlicher Jäger's Wissen (Religion)); a
# future feat-granted entry merges in here the same way.
CLASS_SKILL_GRANTS: dict[UUID, frozenset[UUID]] = {
    **_TRAIT_CLASS_SKILL_GRANTS,
    **_CLASS_CLASS_SKILL_GRANTS,
    **_RACE_CLASS_SKILL_GRANTS,
}


def granted_class_skill_ids(context: CharacterContext) -> frozenset[UUID]:
    """Every skill id this character's feats/traits make a class skill
    regardless of their actual classes (`CLASS_SKILL_GRANTS` above), unioned
    into `sheet.py`'s own class-list-derived `class_skill_ids`. Same
    `context.feat_ids | context.trait_ids` trigger-id scan
    `situational_skill_notes` already uses, plus granted class abilities
    (`context.granted_ability_ids` — the Göttlicher Jäger's
    "Klassenfertigkeiten", 2026-10-26) and race abilities (Goblinoid).

    Also unions in feats whose grant is the player's own choice rather than
    a fixed set (`DYNAMIC_CLASS_SKILL_GRANT_FEAT_IDS`, e.g. Kosmopolit) —
    read straight off `context.feat_skill_pair_choices` instead of this
    registry, since the granted ids differ per character."""
    trigger_ids = context.feat_ids | context.trait_ids | set(context.granted_ability_ids) | context.race_ability_ids
    granted: set[UUID] = set()
    for trigger_id in trigger_ids:
        granted.update(CLASS_SKILL_GRANTS.get(trigger_id, frozenset()))
    for feat_id in context.feat_ids & _FEAT_DYNAMIC_CLASS_SKILL_GRANT_IDS:
        granted.update(context.feat_skill_pair_choices.get(feat_id, frozenset()))
    # Same for a trait's own chosen skill (Personifizierte Weisheit).
    for trait_id in context.trait_ids & _TRAIT_DYNAMIC_CLASS_SKILL_GRANT_IDS:
        if (skill_id := context.trait_skill_choices.get(trait_id)) is not None:
            granted.add(skill_id)
    return frozenset(granted)


def removed_class_skill_ids(context: CharacterContext) -> dict[UUID, frozenset[UUID]]:
    """Skill ids struck from a class's own class-skill list by a granted
    class ability (the Göttlicher Jäger's Wissen (Gewölbekunde)), keyed by
    that class's root id. `sheet.py` drops them from that class's list
    before unioning the other classes' lists and `granted_class_skill_ids`,
    so a grant from anywhere else still wins."""
    removed: dict[UUID, set[UUID]] = {}
    for ability_id in context.granted_ability_ids:
        if (entry := _CLASS_CLASS_SKILL_REMOVALS.get(ability_id)) is not None:
            root_class_id, skill_ids = entry
            removed.setdefault(root_class_id, set()).update(skill_ids)
    return {root_id: frozenset(ids) for root_id, ids in removed.items()}

# How many rounds/uses per day a daily-limited ability id grants, computed
# per character (`rules/daily_limits.py`'s `CharacterAbilityUsage` tracks
# consumption against whatever this returns). Class abilities and feats
# (2026-09-27, Betäubender Schlag — a character with an actual
# `CharacterFeat` pick, `rules/feats.py`'s own slice) contribute today — a
# future race ability with the same shape would merge in here the same way.
DAILY_LIMITS: dict[UUID, Callable[[CharacterContext], int]] = {
    **_CLASS_DAILY_LIMITS,
    **_FEAT_DAILY_LIMITS,
}

# A daily-limited, discrete-use class ability's own save DC, when it has one
# (e.g. Hexenmeister's Wasserstoß, "SG 10 + halbe Hexenmeisterstufe +
# CH-Modifikator") — mirrors how `sheet.py`'s `_build_prepared_spell_grades`
# already computes a spell's DC (`10 + grade + casting_mod`), just for a
# class ability instead of a spell grade, and only surfaced (`sheet.py`'s
# `_build_actions`) for abilities that actually have one; an ability with no
# entry here shows no `dc` field at all rather than a guessed value. Class
# abilities and feats (2026-09-27, Betäubender Schlag) contribute today.
SAVE_DC_HANDLERS: dict[UUID, Callable[[CharacterContext], int]] = {
    **_CLASS_SAVE_DC_HANDLERS,
    **_FEAT_SAVE_DC_HANDLERS,
}

# How much a granted ability id adjusts a class's base spells-per-day table
# value by (e.g. a Kampfmagus archetype's "Vermindertes Zauberwirken", -1
# per grade) — read by `rules/spells.py`'s `total_spell_slots`, applied
# before the ability-modifier bonus. Only class abilities contribute today.
SPELL_SLOT_DELTAS: dict[UUID, int] = {
    **_CLASS_SPELL_SLOT_DELTA,
}

# Which bite/claw/etc.-style natural weapon attack an ability id grants, or
# `None` if it doesn't currently manifest (e.g. a rage power's claws while
# not raging — see `NaturalAttack`'s own docstring) — `sheet.py`'s
# `_build_natural_attacks`, folded into the same "Waffen" section
# `_build_weapon_attacks` renders. Not part of `HANDLERS` above: a
# `NaturalAttack` (`rules/modifiers.py`), not a `Modifier`.
NATURAL_ATTACK_HANDLERS: dict[UUID, Callable[[CharacterContext], NaturalAttack | list[NaturalAttack] | None]] = {
    **_RACE_NATURAL_ATTACK_HANDLERS,
    **_CLASS_NATURAL_ATTACK_HANDLERS,
}

# Exact `BaseItem` ids a granted ability id makes the character proficient
# with regardless of the item's own `weapon_type` category (e.g. Elf's
# "Elfische Waffenvertrautheit") — `sheet.py`'s `build_character_sheet` folds
# these into `chosen_weapon_ids` for whichever race ability ids the
# character actually has, the same "exact weapon id, not a category" check
# `rules/proficiency.py`'s module docstring already covers for a picked
# single-weapon feat or a Kensai's own free choice. Race abilities and
# class abilities (the Druide's named weapon list) contribute.
WEAPON_PROFICIENCY_HANDLERS: dict[UUID, frozenset[UUID]] = {
    **_RACE_WEAPON_PROFICIENCY_HANDLERS,
    **_CLASS_WEAPON_PROFICIENCY_HANDLERS,
}

# A short computed read-out for a granted class feature whose "effect" is a
# number the player rolls with at the table rather than a stat on the sheet
# (Tierempathie's "1W20 + Druiden-/Waldläuferstufe + CH", Tiergestalt's
# uses/day and unlocked forms) — `sheet.py`'s `_build_class_features` puts
# it into that feature's `summary`. Text, not a `Modifier`: nothing here is
# folded into any stat. Only class abilities contribute today.
FEATURE_SUMMARY_HANDLERS: dict[UUID, Callable[[CharacterContext], str]] = {
    **_CLASS_FEATURE_SUMMARY_HANDLERS,
}

# Which spell ids a race or class ability id makes castable at will, empty
# while its granting condition isn't met (e.g. Lichtbringer's INT >= 10 gate)
# — a set, since one ability can grant several spells, more as levels rise
# (Luftüberlegenheit: Federfall, Schweben from Magier 5th, Fliegen from 10th).
# `sheet.py`'s `_build_activatable_spells` lists the resolved spells in
# `activatableSpells`.
SPELL_LIKE_ABILITY_HANDLERS: dict[UUID, Callable[[CharacterContext], frozenset[UUID]]] = {
    **_RACE_SPELL_LIKE_ABILITY_HANDLERS,
    **_CLASS_SPELL_LIKE_ABILITY_HANDLERS,
}

# An extra (dice, damage-type) pair a granted ability id adds to melee
# weapon damage while active, or `None` if it doesn't currently apply (e.g.
# Elementare Kampfhaltung only while raging) — `sheet.py`'s
# `_build_weapon_attacks`. Not part of `HANDLERS` above, same reasoning as
# `NATURAL_ATTACK_HANDLERS`: a damage die, not a flat int `stack()` can fold
# in. Only class abilities contribute today (`rules/classes`'s own merge) —
# a future race ability or feat with the same shape would merge in here the
# same way.
WEAPON_BONUS_DAMAGE_HANDLERS: dict[UUID, Callable[[CharacterContext], tuple[str, str] | None]] = {
    **_CLASS_WEAPON_BONUS_DAMAGE_HANDLERS,
}

# An ability id's currently active temporary enhancement bonus (the
# `BaseItem` id it applies to, plus the bonus value — same item-id key
# every gear endpoint uses, see `models.effect.CharacterEffect.target_item_id`'s
# docstring) — `None` if the ability isn't currently active, or is active
# with no target item chosen yet. `sheet.py`'s `_build_weapon_attacks` adds
# this on top of whichever gear row's own permanent `enhancement` matches
# the returned item id, capped at the PF1e combined maximum of +5 (e.g.
# Kampfmagus's Arkaner Vorrat, `rules/classes/kampfmagus.py`). Not part of
# `HANDLERS`: a per-item bonus, not a character-wide `Modifier` `stack()`
# can fold in. Only class abilities contribute today.
WEAPON_ENHANCEMENT_HANDLERS: dict[UUID, Callable[[CharacterContext], tuple[UUID, int] | None]] = {
    **_CLASS_WEAPON_ENHANCEMENT_HANDLERS,
}

# Ability ids whose active effect pays its own `DAILY_LIMITS` pool cost once
# at activation (`routers/characters.py`'s `activate_effect`) rather than
# accruing it per round of active duration the way Kampfrausch's rounds/day
# does (`advance_time`) — see `rules/classes/kampfmagus.py`'s
# `ARKANER_VORRAT_ABILITY_ID` docstring for the full reasoning. The int is
# the flat number of pool points one activation costs.
POOL_COST_AT_ACTIVATION: dict[UUID, int] = {
    **_CLASS_POOL_COST_AT_ACTIVATION,
}

# An ability id -> the id of the pool it actually draws from, when it isn't
# its own (`rules/daily_limits.py`'s `remaining_today`/`record_usage`) — an
# id absent here draws from its own pool, same as before this dict existed.
POOL_SOURCE_ID: dict[UUID, UUID] = {
    **_CLASS_POOL_SOURCE_ID,
}

# How many options (`BaseClassAbilityEffectOption`) one activation of an
# ability id may pick (`routers/characters.py`'s `activate_effect`) — e.g.
# the Jäger's Tieraspekt: one aspect, two from 8th. An ability with options
# but no entry here allows one.
EFFECT_OPTION_LIMITS: dict[UUID, Callable[[CharacterContext], int]] = {
    **_CLASS_EFFECT_OPTION_LIMITS,
}

# Form sources (roadmap slice 13, `rules/forms.py`): which form spells and
# creature types a Gestalt activation from this source may use. The cast
# Bestiengestalt spells (`rules/forms.py`) plus the Tiergestalt variants
# (their class files).
FORM_SOURCE_HANDLERS: dict[UUID, Callable[[CharacterContext], FormSource | None]] = {
    **_SPELL_FORM_SOURCE_HANDLERS,
    **_CLASS_FORM_SOURCE_HANDLERS,
}

# Effects a master holds for their companion (the Jäger's "Tieraspekt
# (Tiergefährte)"): no effect on the master's own sheet (no `HANDLERS`
# entry), computed on the companion's (`rules/companions.py`), offered only
# while the master has a companion, a new activation replaces the old one,
# and kept through a rest (they last until changed).
COMPANION_EFFECT_IDS: frozenset[UUID] = _CLASS_COMPANION_EFFECT_IDS

# Display unit ("Runden"/"Punkte"/...) for a `DAILY_LIMITS` id's "X von Y
# ... heute übrig" sheet text (`sheet.py`'s `_build_activatable_class_abilities`)
# — defaults to "Runden" at the call site for any id with no entry here
# (every `DAILY_LIMITS` id before Arkaner Vorrat happened to be a
# rounds/day pool).
DAILY_LIMIT_UNIT_LABEL: dict[UUID, str] = {
    **_CLASS_DAILY_LIMIT_UNIT_LABEL,
}

# How much temporary HP activating an ability id grants
# (`routers/characters.py`'s `activate_effect`), set directly onto
# `Character.temporary_hit_points` rather than through the `Modifier`/
# `stack()` pipeline (not a stat bonus).
TEMP_HP_GRANTS: dict[UUID, Callable[[CharacterContext], int]] = {
    **_CLASS_TEMP_HP_GRANTS,
}

# Which condition (id, duration in rounds) an ability id's active effect
# grants when it ends (`routers/characters.py`'s `_expire_effect`) — e.g.
# Kampfrausch ending into Erschöpft.
ON_END: dict[UUID, Callable[[CharacterContext], tuple[UUID, int]]] = {
    **_CLASS_ON_END,
}

# Ability ids with a real, computed effect that fits none of the typed
# registries above — a per-weapon-slot decision `sheet.py` makes directly
# rather than through any `Callable` lookup at all (Waffenfinesse/
# Waffenfokus, `rules/feats.py`'s own docstrings; Kensai's free weapon
# choice and its free Weapon Focus grant, `rules/classes/kampfmagus.py`'s
# `APPLIED_OUTSIDE_HANDLERS_IDS`). Exists solely so `has_mechanical_effect`
# below has one place to check for "genuinely computed, just not in any of
# the dicts above" — nothing else reads this set directly.
APPLIED_OUTSIDE_HANDLERS_IDS: frozenset[UUID] = (
    _CLASS_APPLIED_OUTSIDE_HANDLERS_IDS | _FEAT_APPLIED_OUTSIDE_HANDLERS_IDS | _RACE_APPLIED_OUTSIDE_HANDLERS_IDS
)


def has_mechanical_effect(ability_id: UUID) -> bool:
    """The single source of truth for the sheet's/catalog's "Nur Text" badge
    (`hasHandler` on the wire): whether *any* registry this module merges
    actually computes `ability_id`'s effect, not just the plain `Modifier`
    half (`HANDLERS`). Every caller used to check `ability_id in HANDLERS`
    directly (or, for feats, that plus its own separate
    `COMPUTED_OUTSIDE_HANDLERS_FEAT_IDS` check) — each such site had to
    independently remember every sibling registry a real effect might live
    in, and every one of them forgot at least one (Waffenfinesse/Waffenfokus
    mislabeled "Nur Text" until 2026-08-25, then Kensai's own weapon choice/
    focus grant and Elf's "Elfische Waffenvertrautheit" found to have the
    identical bug the same day). One function checking every registry at
    once means a new registry only needs adding here, not at every call
    site that renders a "Nur Text" badge."""
    return (
        ability_id in HANDLERS
        or ability_id in NATURAL_ATTACK_HANDLERS
        or ability_id in WEAPON_BONUS_DAMAGE_HANDLERS
        or ability_id in WEAPON_ENHANCEMENT_HANDLERS
        or ability_id in WEAPON_PROFICIENCY_HANDLERS
        or ability_id in SPELL_LIKE_ABILITY_HANDLERS
        or ability_id in SITUATIONAL_SKILL_HANDLERS
        or ability_id in CLASS_SKILL_GRANTS
        or ability_id in _FEAT_DYNAMIC_CLASS_SKILL_GRANT_IDS
        or ability_id in _TRAIT_DYNAMIC_CLASS_SKILL_GRANT_IDS
        or ability_id in _TRAIT_SKILL_ABILITY_SUBSTITUTIONS
        or ability_id in SPELL_SLOT_DELTAS
        or ability_id in DAILY_LIMITS
        or ability_id in FEATURE_SUMMARY_HANDLERS
        or ability_id in TEMP_HP_GRANTS
        or ability_id in ON_END
        or ability_id in APPLIED_OUTSIDE_HANDLERS_IDS
        or ability_id in _BASE_SIZE_BY_ABILITY
    )


# Abilities `has_mechanical_effect` reports as computed although only some
# of their clauses are — each family owns its own slice, same pattern as
# every registry above. Value: what isn't computed, shown to the player.
PARTIAL_EFFECT_NOTES: dict[UUID, str] = {
    **_RACE_PARTIAL_EFFECT_NOTES,
    **_CLASS_PARTIAL_EFFECT_NOTES,
}


def partial_effect_note(ability_id: UUID) -> str | None:
    """The sheet's "Teilweise" badge (`partialNote` on the wire, next to
    `hasHandler`): `None` both for a fully computed ability and for one with
    no computed effect at all (that's `hasHandler: false`'s "Nur Text")."""
    if not has_mechanical_effect(ability_id):
        return None
    return PARTIAL_EFFECT_NOTES.get(ability_id)


def resolve_ids(ability_ids: Iterable[UUID], context: CharacterContext) -> list[Modifier]:
    """`readme.md`'s "Request pipeline" step 3: every id resolved exactly
    once, against the same raw `context`, via this single merged registry.
    An id with no handler (flavor text, or a race's size
    trait today) just passes through with no computed effect."""
    modifiers: list[Modifier] = []
    for ability_id in ability_ids:
        handler = HANDLERS.get(ability_id)
        if handler is not None:
            modifiers.extend(handler(context))
    return modifiers


def character_modifiers(context: CharacterContext) -> list[Modifier]:
    """Every `Modifier` produced by composition sources that don't already
    have their own dedicated, repeat-count-aware resolution pipeline: feats,
    traits, and active effects (`context.feat_ids`/`trait_ids`/
    `active_effects`).

    Deliberately excludes `context.granted_ability_ids` (race + class
    granted abilities): a race's ability-score bonuses are already resolved
    into `context.ability_scores` itself before this ever runs
    (`rules/effective_scores.py`), and a class ability's other effects go
    through `rules/speed.py`'s `race_speed`/`class_speed_bonus`, which call
    a handler once *per qualifying grant*, not once per distinct id — a
    class ability shared by two grants on a multiclassed character (e.g.
    Barbar/Entfesselter Barbar's shared "Schnelle Bewegung" id, see
    `sheet.py`'s `granted_class_ability_ids` docstring) must stack twice.
    This function's `ability_ids` are a plain deduplicated `set`, so routing
    `granted_ability_ids` through it too would silently drop that
    per-grant repetition. Once a granted-ability id needs a non-SCORE/
    non-SPEED effect, its resolution should move to a repeat-count-aware
    caller of `resolve_ids` alongside `class_speed_bonus` — see
    `granted_ability_modifiers` below, its generalization to any other
    single target."""
    ids = context.feat_ids | context.trait_ids | {effect.source_id for effect in context.active_effects}
    return resolve_ids(ids, context)


def granted_ability_modifiers(context: CharacterContext, *, target: ModifierTarget) -> list[Modifier]:
    """The non-SCORE/non-SPEED counterpart `character_modifiers`'s own
    docstring points to: same repeat-count-aware per-grant resolution
    `rules/speed.py`'s `class_speed_bonus` already does for SPEED (a
    handler called once per qualifying grant, not once per distinct id, so
    a granted ability shared by two grants on a multiclassed character
    stacks correctly), generalized to any other single `target` a granted
    class ability might affect — e.g. `rules/classes/barbarian.py`'s
    Bestientotem (AC). Callers filter to one `target` at a time (rather
    than this returning every target at once) so each caller can fold the
    result into that target's own existing `Modifier` list before a single
    `stack()` pass, same "combine before stacking, not stack separately and
    add" reasoning `sheet.py`'s `_build_sheet` docstring gives for
    `gear_ac_modifiers` — not called for SPEED itself, which already has
    its own dedicated `class_speed_bonus` path.

    Skips any id also present among `context.active_effects`' own source
    ids: an ability that's both a granted class ability *and* directly
    activatable (e.g. Kampfrausch itself, granted at level 1 and then
    toggled on/off) is already resolved once by `character_modifiers`'s
    active-effects branch — resolving it again here via
    `granted_ability_ids` would double its Modifiers (e.g. Kampfrausch's
    -2 AC counted twice). Bestientotem-style abilities that merely *read*
    `context.active_effects` to gate their own output (rather than being
    an active-effect source themselves) are unaffected by this skip — they
    instead rely on `context.requirement_met`, checked next: a granted
    ability whose `BaseClassAbility.requires_active_ability_id` isn't
    currently satisfied (e.g. Bestientotem while not raging) is skipped
    here too, so its own handler never needs to re-check that itself."""
    active_effect_ids = {effect.source_id for effect in context.active_effects}
    modifiers: list[Modifier] = []
    for ability_id, count in context.granted_ability_ids.items():
        if ability_id in active_effect_ids:
            continue
        if not context.requirement_met(ability_id):
            continue
        handler = HANDLERS.get(ability_id)
        if handler is None:
            continue
        for _ in range(count):
            modifiers.extend(m for m in handler(context) if m.target == target)
    return modifiers


def situational_skill_notes(context: CharacterContext) -> list[SkillNote]:
    """Resolves scopes 1 and 2 of `SITUATIONAL_SKILL_HANDLERS`'s model
    (this module's own docstring) against everything the character actually
    has that could trigger one: granted class abilities (`context.granted_ability_ids`,
    already gated by level/archetype/replacement) and feats/traits
    (`context.feat_ids`/`trait_ids`, presence-only — a feat/trait isn't
    scaled by a repeat count the way a class ability grant can be). Scope 3
    (universal, e.g. `rules/speed.py`'s `jump_skill_note`) isn't resolved
    here — it has no id to look up, `sheet.py`'s `_build_skills` calls it
    directly instead.

    A trigger id with no entry (the overwhelming majority — most granted
    abilities/feats/traits don't grant a situational skill bonus at all)
    simply contributes nothing, same "id with no handler just passes
    through" convention `resolve_ids` already documents."""
    trigger_ids: set[UUID] = set(context.granted_ability_ids) | context.feat_ids | context.trait_ids
    notes: list[SkillNote] = []
    for trigger_id in trigger_ids:
        if not context.requirement_met(trigger_id):
            continue
        handler = SITUATIONAL_SKILL_HANDLERS.get(trigger_id)
        if handler is not None:
            notes.extend(handler(context))
    return notes
