"""Serializes a database-backed `Character` into the frontend's full sheet
shape (`frontend/src/types/character.ts`'s `Character` interface) — the
"thick" read-side counterpart to `create_character`'s persistence
(`routers/characters.py`). Composition (which feats/traits/spells/etc. a
character has) is already resolved by `Character`'s own properties
(`feat_ids`, `trait_ids`, ...); this module's job is purely the display
computation — joining those ids to their catalog rows and formatting values
— the same composition-vs-computation split as everywhere else (CLAUDE.md).

Subsystems that genuinely don't exist yet are left as honest empty defaults,
not fabricated placeholder content:
- `equipmentSlots`: armor/shield (roadmap slice 4) are real — equip state and
  AC contribution come from `CharacterGear`/`BaseItem.ac_bonus`. The other 12
  wondrous-item slots (rings, belts, ...) have no real catalog content yet,
  so they're listed (for the paperdoll's fixed layout) with empty options.
- `actions` catalog (roadmap slice 6, thin cut): only the subset of
  already-activatable data a character has (persistent-effect spells known,
  persistent-effect class abilities granted, activatable gear — see
  `_build_actions`). No action-cost/type field exists anywhere in the schema
  (`BaseSpell`/`BaseFeat`/`BaseItem`), so every entry's `tag` is `None`
  rather than a guessed value, and there's no usable-now/legality filtering
  yet — a thick-pass follow-up. `effectsActive` stays a hardcoded `[]`, but
  only because it's the older mock seal system's field (icon/amount/variant,
  `/api/effects`) — real active effects (roadmap slice 5) are now served
  separately as `activeEffects`/`activatableSpells`/
  `activatableClassAbilities`/`externalClassAbilities`, see
  `_build_active_effects` below.
- Per-day spell prepare/cast tracking (roadmap slice 6) is real for arcane-,
  divine-prepared, and spontaneous classes (`_build_prepared_spell_grades`).
  Spontaneous casters (Barde/Hexenmeister/Mystiker) have no per-spell
  "prepared" step at all in PF1e RAW — every known spell of an accessible
  grade counts as constantly prepared, and only a shared per-grade slot
  pool (`CharacterSpellSlotUsage`, `rules/spells.py`'s
  `remaining_spontaneous_slots_by_grade`) limits how often it's actually
  cast, so `usedCount` is derived live from that pool rather than stored
  per spell — see `_build_prepared_spell_grades`'s own docstring.

Size (roadmap slice 10 step 2a, `rules/size.py`) is resolved from the
race's own size ability plus active size-changing effects and fed into the
ordinary stacking as `Modifier`s (AC, every attack, CMB/CMD, Heimlichkeit,
Fliegen); weapon and natural-attack damage dice are stepped to it."""

from collections import Counter, defaultdict
from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from .models import (
    BaseClass,
    BaseCompanionLevelSource,
    BaseClassAbility,
    BaseClassAbilityEffectOption,
    BaseClassAbilityGrant,
    BaseClassAbilityReplacement,
    BaseClassOptionChoice,
    BaseClassOptionGroup,
    BaseClassSkill,
    BaseClassSpell,
    BaseClassSpellsKnown,
    BaseCondition,
    BaseFeat,
    BaseItem,
    BaseItemGrantedSpell,
    BaseRace,
    BaseRaceAbility,
    BaseSkill,
    BaseSkillSpecialization,
    BaseSpell,
    BaseSpellComponent,
    BaseTrait,
    BaseWeaponSpecialAbility,
    Character,
    CharacterClassOption,
    CharacterGear,
    CharacterSpellPreparation,
)
from .routers.characters import _class_def
from .routers.races import (
    effective_race_ability_ids,
    race_ability_score_mods,
    race_sense_modifiers,
    race_skill_modifiers,
)
from .rules.class_options import favored_class_bonus_race_choices
from .forms import active_form, form_choices
from .rules.forms import FormState
from .read_once import preload_characters, read_once
from .creatures import creature_state
from .stat_blocks import correction_modifiers, stat_block_of
from .companions import (
    allowed_skill_ids,
    companion_class,
    companion_context_fields,
    companion_intelligence,
    archetypes_payload,
    companion_payload,
    companion_slots,
    companion_state,
    familiar_species_ids,
    has_companion,
    teamwork_partners,
    is_first_feat_level,
    pending_levels,
    tricks_payload,
    slots_payload,
)
from .rules.companions import (
    FAMILIAR_CLASS_SKILL_IDS,
    TRACK_LABELS,
    TRACKS,
    familiar_master_modifiers,
    familiar_master_skill_notes,
    master_companion_modifiers,
    master_effective_level,
)
from .rules.armor import (
    SLOWING_ARMOR,
    SPEED_UNAFFECTED_BY_ARMOR_ABILITY_IDS,
    armor_modifiers,
    armored_speed,
)
from .rules.size import (
    SIZE_TABLE,
    SIZES,
    armor_bonus_for_size,
    base_size,
    format_meters,
    resolve_size,
    size_modifiers,
    step_damage,
    weapon_damage,
)
from .rules.ability_damage import ability_damage_amount
from .rules.context import CharacterContext
from .rules.daily_limits import remaining_today
from .rules.effective_scores import ability_damage_totals, full_effective_ability_scores
from .rules.effects import FLAT_FOOTED_EFFECT_IDS
from .rules.equipment_slots import SLOT_CATEGORY, SLOT_DEFINITIONS, SLOT_TO_ITEM_SLOT
from .rules.favored_class_bonuses import HANDLERS as FAVORED_CLASS_BONUS_HANDLERS
from .rules.favored_class_bonuses import SHORT_LABELS as FAVORED_CLASS_BONUS_SHORT_LABELS
from .rules.favored_class_bonuses import pick_counts as favored_class_bonus_pick_counts
from .rules.classes.kampfmagus import (
    KAMPFZAUBEREI_ABILITY_ID,
    KENSAI_WEAPON_CHOICE_ABILITY_ID,
    KENSAI_WEAPON_FOCUS_ABILITY_ID,
)
from .rules.classes.tiergefaehrte import has_multiattack_bonus_feat
from .rules.feats import (
    DERWISCHTANZ,
    DERWISCHTANZ_WEAPON_ID,
    HEFTIGER_ANGRIFF,
    MEHRFACHANGRIFF,
    VERBESSERTER_NATUERLICHER_ANGRIFF,
    WAFFENFINESSE,
    WAFFENFOKUS,
    WAFFENFOKUS_ATTACK_BONUS,
    power_attack_bonus,
    teamwork_melee_attack_notes,
)
from .rules.handlers import (
    COMPANION_EFFECT_IDS,
    DAILY_LIMIT_UNIT_LABEL,
    DAILY_LIMITS,
    EFFECT_OPTION_LIMITS,
    FEATURE_SUMMARY_HANDLERS,
    NATURAL_ATTACK_HANDLERS,
    POOL_COST_AT_ACTIVATION,
    SAVE_DC_HANDLERS,
    SPELL_LIKE_ABILITY_HANDLERS,
    WEAPON_BONUS_DAMAGE_HANDLERS,
    WEAPON_ENHANCEMENT_HANDLERS,
    WEAPON_PROFICIENCY_HANDLERS,
    character_modifiers,
    granted_ability_modifiers,
    granted_class_skill_ids,
    has_mechanical_effect,
    partial_effect_note,
    removed_class_skill_ids,
    situational_skill_notes,
)
from .rules.items import WAFFENLOSER_SCHLAG_ITEM_ID, equipped_item_modifiers
from .rules.modifiers import (
    TOUCH_IGNORED_AC_TYPES,
    Modifier,
    ModifierTarget,
    NaturalAttack,
    SkillNote,
    contributing,
    group_by_target,
    stack,
)
from .rules.proficiency import (
    DUAL_NATURE_WEAPON_FEAT_IDS,
    NOT_PROFICIENT_ATTACK_PENALTY,
    class_granted_proficiency_feat_ids,
    known_weapon_types,
)
from .rules.feat_slots import SECONDARY_CLASS_FEATURE_LEVELS
from .rules.secondary_class import secondary_granted_ability_ids_and_levels
from .rules.defenses import build_defenses
from .rules.maneuvers import cmb_notes
from .rules.item_value import coins_to_cp, gear_value, wand_value_cp
from .rules.materials import (
    armor_material_modifiers,
    effective_weight_class,
    is_masterwork as material_is_masterwork,
    item_kind as material_item_kind,
    material_summary,
    max_dex_bonus as material_max_dex_bonus,
    weapon_damage_adjustment as material_damage_adjustment,
    weapon_notes as material_weapon_notes,
)
from .rules.save_notes import save_notes
from .rules.senses import SENSE_LABELS, SENSE_TARGETS
from .rules.speed import (
    class_speed_bonus,
    jump_skill_note,
    maneuverability_rank,
    movement_mode_skill_modifiers,
    race_climb_speed,
    race_speed,
)
from .rules.progression import ability_mod, max_hit_points
from .rules.spells import (
    find_open_spontaneous_grade,
    granted_spell_grades,
    granted_spell_ids_for_choices,
    known_grades,
    remaining_spontaneous_slots_by_grade,
    total_spell_slots,
)
from .rules.traits import skill_ability_substitutions
from .rules.weapon_abilities import resolve as resolve_weapon_ability

ABILITY_LABELS = {"ST": "STÄ", "GE": "GES", "KO": "KON", "IN": "INT", "WE": "WEI", "CH": "CHA"}
SAVE_LABELS = {"fort": "Zähigkeit", "ref": "Reflex", "will": "Willen"}
# Which ability modifier each save adds on top of Character.saves' base
# class-progression bonus (`rules/progression.py`'s `class_save_bonus`) —
# that property has no DB access for race/flex-adjusted scores, so the
# ability-mod addition happens here, alongside this module's other
# `effective_ability_scores`-dependent display math.
SAVE_ABILITY = {"fort": "KO", "ref": "GE", "will": "WE"}
SAVE_TARGET = {"fort": ModifierTarget.SAVE_FORT, "ref": ModifierTarget.SAVE_REF, "will": ModifierTarget.SAVE_WILL}

def _fmt(mod: int) -> str:
    return ("+" if mod >= 0 else "") + str(mod)


def build_character_sheet(character: Character, db: Session) -> dict:
    with read_once(db) as results:
        # A familiar's sheet needs its master's, which an overview shows too.
        key = ("sheet", character.id, character.occurrence_id)
        if key not in results:
            preload_characters(db, [character.id, character.master_character_id])
            results[key] = _character_sheet(character, db)
        return results[key]


def _character_sheet(character: Character, db: Session) -> dict:
    race = db.get(BaseRace, character.race_id)
    classes = character.classes
    favored = next((c for c in classes if c["is_favored"]), classes[0] if classes else None)
    class_name = favored["class_name"] if favored else ""
    archetype = ", ".join(favored["archetypes"]) if favored and favored["archetypes"] else "Keiner"
    favored_membership = next((m for m in character.class_memberships if m.is_favored), None)
    favored_root_id = favored_membership.base_class_id if favored_membership else None

    race_mods = race_ability_score_mods(db, character.race_id)
    effective_scores = full_effective_ability_scores(db, character, race_mods)
    ability_damage = ability_damage_totals(character)

    level_counts_by_root_id: dict[UUID, int] = {}
    for lvl in character.levels:
        level_counts_by_root_id[lvl.base_class_id] = level_counts_by_root_id.get(lvl.base_class_id, 0) + 1
    granted_ability_ids, granting_root_ids_by_ability = granted_class_ability_ids_with_roots(
        db, character, level_counts_by_root_id
    )
    # Sekundärklasse alternate rule (`rules/secondary_class.py`) — merged
    # straight into the same structures real class levels populate above, so
    # every downstream consumer (skills, speed, daily limits, ...) sees a
    # Sekundärklasse-granted ability exactly like a real one, with no
    # separate code path. `secondary_ability_ids` is kept aside only for
    # `_build_class_features`'s "Sekundärklassenmerkmal" tag below.
    secondary_ability_ids, secondary_level_counts_by_root_id = secondary_granted_ability_ids_and_levels(db, character)
    granted_ability_ids.update(secondary_ability_ids)
    level_counts_by_root_id.update(secondary_level_counts_by_root_id)
    if character.secondary_base_class_id is not None:
        for ability_id in secondary_ability_ids:
            granting_root_ids_by_ability[ability_id] = granting_root_ids_by_ability.get(
                ability_id, frozenset()
            ) | {character.secondary_base_class_id}
    # Resolved ahead of `chosen_weapon_ids` below (not just where
    # `_build_natural_attacks` needs it further down) so a race ability like
    # Elf's "Elfische Waffenvertrautheit" can fold its named weapons into
    # that same set.
    race_ability_ids = effective_race_ability_ids(
        db, character.race_id, {choice.ability_id for choice in character.racial_choices}
    )
    # A companion (roadmap slice 10 step 2b, `app/companions.py`): its species
    # stage's special abilities stand in for race abilities, its progression's
    # class abilities join the granted ones, and size/speeds/natural armor/
    # ability deltas/natural attacks come from the species and progression.
    companion = companion_state(db, character)
    # A monster with racial hit dice (`app/creatures.py`) takes the same from
    # its creature.
    creature = creature_state(db, character) if companion is None else None
    species = companion or creature
    if species is not None:
        race_ability_ids = set(race_ability_ids) | species.species_ability_ids
    if companion is not None:
        granted_ability_ids.update(companion.progression_ability_ids)
    class_granted_weapon_feat_ids = class_granted_proficiency_feat_ids(db, granted_ability_ids)
    # Weapon a class ability's own one-off choice named (`CharacterClassAbilityWeaponChoice`,
    # e.g. Kensai's kensai weapon) — keyed by ability id, read once here for
    # both the proficiency and Weapon-Focus folding right below.
    weapon_choice_by_ability_id = {
        choice.ability_id: choice.weapon_id for choice in character.class_ability_weapon_choices
    }
    # A picked "Umgang mit exotischen Waffen" names one specific weapon
    # rather than the whole category (`rules/proficiency.py`'s module
    # docstring); Kensai's own weapon choice is a proficiency for that exact
    # weapon the same way. Gathered here, once, the same way `character.feat_ids`
    # itself is flattened across every level's picks. A race ability's own
    # fixed named-weapon list (`rules/handlers.py`'s `WEAPON_PROFICIENCY_HANDLERS`,
    # e.g. Elf's "Elfische Waffenvertrautheit") folds in the same way, for
    # every race ability id this character actually has — and a class
    # ability's named list (the Druide's) for every granted class ability id.
    chosen_weapon_ids = (
        frozenset(
            entry.chosen_weapon_id
            for level in character.levels
            for entry in level.feats
            if entry.feat_id in DUAL_NATURE_WEAPON_FEAT_IDS and entry.chosen_weapon_id is not None
        )
        | ({weapon_choice_by_ability_id[KENSAI_WEAPON_CHOICE_ABILITY_ID]}
           if KENSAI_WEAPON_CHOICE_ABILITY_ID in weapon_choice_by_ability_id else set())
        | frozenset(
            item_id
            for ability_id in (*race_ability_ids, *granted_ability_ids)
            for item_id in WEAPON_PROFICIENCY_HANDLERS.get(ability_id, ())
        )
    )
    # Weapon Focus's +1 attack bonus applies to a player's own ordinary
    # Waffenfokus pick (`CharacterFeat.chosen_weapon_id`) and, for free, to a
    # Kensai's kensai weapon via their separate "Waffenfokus (Kensai)"
    # ability grant (`rules/classes/kampfmagus.py`'s module docstring) —
    # folded into one set so `_build_weapon_attacks` has a single check
    # regardless of source.
    weapon_focus_weapon_ids = frozenset(
        entry.chosen_weapon_id
        for level in character.levels
        for entry in level.feats
        if entry.feat_id == WAFFENFOKUS and entry.chosen_weapon_id is not None
    ) | (
        {weapon_choice_by_ability_id[KENSAI_WEAPON_CHOICE_ABILITY_ID]}
        if KENSAI_WEAPON_FOCUS_ABILITY_ID in granted_ability_ids
        and KENSAI_WEAPON_CHOICE_ABILITY_ID in weapon_choice_by_ability_id
        else set()
    )

    # `requires_active_ability_id` for whichever of this character's granted
    # abilities actually have it set (most don't — `.is_not(None)` keeps this
    # dict small) — feeds `CharacterContext.requirement_met`, the one query
    # every rage-power-shaped ability (Erneuerte Lebenskraft, Bestientotem,
    # ...) needs instead of each handler hardcoding what gates it.
    requires_active_ability_id: dict[UUID, UUID] = {}
    if granted_ability_ids:
        requires_active_ability_id = {
            row.id: row.requires_active_ability_id
            for row in db.scalars(
                select(BaseClassAbility).where(
                    BaseClassAbility.id.in_(list(granted_ability_ids)),
                    BaseClassAbility.requires_active_ability_id.is_not(None),
                )
            ).all()
        }

    # Fetched here, ahead of `context` below, so its two AC-gate fields
    # (`equipped_armor_weight_class`/`has_shield_equipped`) can be populated
    # from the same lookup the AC computation further down already needs —
    # see `_gear_ac_modifiers`'s own call further below, which reuses these
    # same `items`/`gear_by_slot` rather than re-querying.
    items, gear_by_slot = _gear_lookup(db, character)
    armor_gear_row = gear_by_slot.get("ruestung")
    armor_item = items.get(armor_gear_row.item_id) if armor_gear_row else None
    shield_gear_row = gear_by_slot.get("schild")
    equipped_weapon_ids = frozenset(
        gear_row.item_id
        for slot_key in ("hauptwaffe", "nebenwaffe")
        if (gear_row := gear_by_slot.get(slot_key)) is not None
    )

    # A familiar (roadmap slice 10 step 4) has no levels: its level, GAB,
    # base saves, HP and skill ranks come from its master, its feats from
    # its species (`app/companions.py`'s `FamiliarDerived`).
    familiar = companion.familiar if companion else None
    species_feat_ids = [UUID(feat["feat_id"]) for feat in familiar.feats] if familiar else []
    skill_rank_details = familiar.skill_rank_details if familiar else character.skill_rank_details
    skill_ranks: dict[UUID, int] = defaultdict(int)
    for entry in skill_rank_details:
        skill_ranks[entry["skill_id"]] += entry["ranks"]

    # The character's raw `CharacterContext` (`rules/context.py`) — built
    # once here, fully populated, and threaded into every handler family
    # below rather than each one re-deriving its own slice of character
    # state, per `readme.md`'s "Request pipeline" step 2. `ability_scores`
    # is the already-fully-resolved effective scores (race/flex/gear/damage,
    # `rules/effective_scores.py`), not raw base scores — a handler reading
    # it (e.g. a future Skill-Focus-style threshold) sees the same total the
    # sheet itself displays.
    context = CharacterContext(
        ability_scores=effective_scores,
        character_level=familiar.level if familiar else character.level,
        skill_ranks=dict(skill_ranks),
        feat_ids=frozenset([*character.feat_ids, *species_feat_ids]),
        trait_ids=frozenset(character.trait_ids),
        trait_skill_choices=character.trait_skill_choices,
        feat_skill_pair_choices=character.feat_skill_pair_choices,
        feat_skill_choices=_feat_skill_choices(character, familiar.feats if familiar else []),
        feat_manifestation_choices=character.feat_manifestation_choices,
        feat_pick_counts=Counter([*character.feat_ids, *species_feat_ids]),
        feat_manifestation_picks=_feat_manifestation_picks(character),
        granted_ability_ids=granted_ability_ids,
        race_ability_ids=frozenset(race_ability_ids),
        granting_root_ids_by_ability=granting_root_ids_by_ability,
        active_effects=character.effects,
        gear_item_ids=frozenset(g.item_id for g in character.gear),
        level_counts_by_root_id=level_counts_by_root_id,
        favored_class_bonus_pick_counts=favored_class_bonus_pick_counts(character),
        requires_active_ability_id=requires_active_ability_id,
        class_granted_proficiency_feat_ids=class_granted_weapon_feat_ids,
        chosen_weapon_ids=chosen_weapon_ids,
        weapon_focus_weapon_ids=weapon_focus_weapon_ids,
        # Mithral counts one class lighter for class limits (`rules/materials.py`).
        equipped_armor_weight_class=effective_weight_class(armor_item, armor_gear_row) if armor_item else None,
        has_shield_equipped=shield_gear_row is not None and items.get(shield_gear_row.item_id) is not None,
        equipped_weapon_ids=equipped_weapon_ids,
        kensai_chosen_weapon_id=weapon_choice_by_ability_id.get(KENSAI_WEAPON_CHOICE_ABILITY_ID),
        # A companion's master/species inputs (roadmap slice 10 step 3).
        **(companion_context_fields(companion) if companion else {}),
        **({"natural_attack_count": creature.natural_attack_count} if creature else {}),
        # A master's familiars (step 4) — what they give the master.
        familiar_species_ids=frozenset() if companion else familiar_species_ids(db, character),
    )
    # Every Modifier from a composition source that doesn't already have its
    # own dedicated, repeat-count-aware resolution pipeline — feats, traits,
    # active effects (`rules/handlers.py`'s `character_modifiers`; race/class
    # granted-ability ids are deliberately excluded there, see its
    # docstring) — plus this character's actual race abilities' own
    # SKILL-target grants (`race_skill_modifiers(race_ability_ids)`, e.g.
    # Halb-Ork's Einschüchternd or a chosen Kluge Katze/Kletterer alt-trait —
    # SCORE/SPEED already have their own dedicated path, see that function's
    # docstring), granted class
    # abilities' own AC-/CMD-/SWIM_SPEED-/SKILL-target grants (`granted_ability_modifiers`,
    # e.g. Bestientotem's natural armor bonus, Hexenmeister's Aquatische
    # Anpassung swim speed or the Druide's Naturgespür skill bonus — the same per-grant path `class_speed_bonus` uses
    # for SPEED, generalized), and gear's own AC bonus (armor/shield
    # `ac_bonus`, any slot's `enhancement`). Combined
    # into one raw list *before* stacking, not stacked separately per source
    # and added: two same-type bonuses (e.g. a composition "armor" bonus and
    # a gear "armor" bonus) must not both apply, and `stack()` can only
    # enforce that within a single call (`rules/modifiers.py`'s
    # `stack_by_target` docstring). Grouped by target once here and threaded
    # into AC/saves/speed/skills below as plain dict lookups rather than
    # each one re-filtering/re-stacking. `items`/`gear_by_slot` were already
    # fetched above, ahead of `context`.
    # Resolved here, not stored and not on `context` (computed, not raw):
    # the race's size ability shifted by active size-changing effects.
    # A form (Gestalt, roadmap slice 13, `rules/forms.py`) sets the size
    # itself; size-changing effects don't work during one. Its gear melds
    # for animal-like forms: armor and shield bonuses stop (also their max
    # Dex, armor check penalty and slowing), weapons can't be wielded —
    # items with constant bonuses keep working.
    form = active_form(db, context)
    stat_block = stat_block_of(db, character)
    melded = form is not None and form.melds_gear
    ac_gear_by_slot = (
        {slot: row for slot, row in gear_by_slot.items() if slot not in ("ruestung", "schild")} if melded else gear_by_slot
    )
    size = form.size if form else resolve_size(species.size if species else base_size(race_ability_ids), context)
    gear_ac_modifiers, max_dex_bonus = _gear_ac_modifiers(items, ac_gear_by_slot, size)
    gear_ac_modifiers += equipped_item_modifiers(list(gear_by_slot.values()))
    # Rüstungsmalus on ST/GE skills, and on attacks with armor/shield the
    # character isn't proficient with (`rules/armor.py`).
    equipped_armor = [
        (items[row.item_id], row)
        for slot_key in ("ruestung", "schild")
        if (row := ac_gear_by_slot.get(slot_key)) is not None and row.item_id in items
    ]
    gear_ac_modifiers += armor_modifiers(
        equipped_armor,
        context.feat_ids | context.class_granted_proficiency_feat_ids,
        (str(skill_id) for skill_id in db.scalars(select(BaseSkill.id).where(BaseSkill.ability.in_(("ST", "GE"))))),
    )
    # SR/resistances and skill bonuses of the armor's/shield's special material.
    gear_ac_modifiers += armor_material_modifiers(equipped_armor)
    all_modifiers = (
        character_modifiers(context)
        + race_skill_modifiers(race_ability_ids)
        # Dunkelsicht/Dämmersicht/Geruchssinn from race and companion species
        # abilities, plus any a granted class ability adds (`rules/senses.py`).
        # A form replaces the race's own senses with the ones it transfers.
        + race_sense_modifiers(form.abilities if form else race_ability_ids)
        + (form.modifiers if form else [])
        + [m for target in SENSE_TARGETS for m in granted_ability_modifiers(context, target=target)]
        + granted_ability_modifiers(context, target=ModifierTarget.AC)
        + granted_ability_modifiers(context, target=ModifierTarget.CMD)
        + granted_ability_modifiers(context, target=ModifierTarget.SWIM_SPEED)
        + granted_ability_modifiers(context, target=ModifierTarget.SKILL)
        + granted_ability_modifiers(context, target=ModifierTarget.SAVE_FORT)
        + granted_ability_modifiers(context, target=ModifierTarget.SAVE_REF)
        + granted_ability_modifiers(context, target=ModifierTarget.SAVE_WILL)
        + granted_ability_modifiers(context, target=ModifierTarget.CLIMB_SPEED)
        + granted_ability_modifiers(context, target=ModifierTarget.FLY_SPEED)
        + granted_ability_modifiers(context, target=ModifierTarget.BURROW_SPEED)
        + granted_ability_modifiers(context, target=ModifierTarget.ENERGY_RESISTANCE)
        + size_modifiers(size)
        + familiar_master_modifiers(context)
        + (species.modifiers if species else [])
        + correction_modifiers(stat_block)
        # What the master gives its animal companion/mount (favored class
        # bonuses, Tieraspekt, ...) — never a familiar, which has its own rules.
        + (master_companion_modifiers(context) if companion and companion.link.track == "animal_companion" else [])
    )
    # Grouped once here (`rules/modifiers.py`'s `group_by_target`), rather
    # than each consumer below re-filtering the same flat list — `stacked`
    # (the summed total per target, what AC/saves/speed/skills actually add
    # up) and `groups` (the raw per-target Modifier list, what the AC/skill
    # breakdowns below read `contributing()` off of) both come from this one
    # pass.
    groups = group_by_target(all_modifiers + gear_ac_modifiers)
    stacked = {key: stack(group) for key, group in groups.items()}

    # A SCORE-target Modifier (e.g. Erschöpft's -2 ST/GE, `rules/effects.py`)
    # only reaches `stacked` above, not `effective_scores` itself — race/flex/
    # gear/ability-damage adjustments are already baked into `effective_scores`
    # before `context` is even built (`rules/effective_scores.py`), so an
    # active-effect penalty needs its own fold-in step here, applied before
    # `ability_mods`/HP/str_mod/dex_mod are derived from it below so every
    # downstream consumer (saves, skills, attacks, CMB/CMD, HP) sees the
    # penalized score, not the pre-effect one.
    #
    # `pre_effect_scores` is captured *before* that fold-in purely so the
    # "abilities" section below can show a value-origin tooltip for whichever
    # penalty/bonus actually moved the score (same `breakdown`/`formatBreakdown`
    # pattern `armorClassBreakdown`/`SkillEntry.breakdown` already use) — race/
    # gear/ability-damage stay a single opaque "Basis" line (not itemized
    # further, since `full_effective_ability_scores` doesn't expose those
    # separately either) while feat/trait/active-effect contributions
    # (`contributing()` on the SCORE group) get their own labeled line.
    pre_effect_scores = dict(effective_scores)
    ability_score_breakdowns: dict[str, list[dict]] = {}
    for ability in effective_scores:
        contributing_score_mods = contributing(groups.get((ModifierTarget.SCORE, ability), []))
        if contributing_score_mods:
            ability_score_breakdowns[ability] = [
                {"label": "Basis", "value": pre_effect_scores[ability]},
                *({"label": m.source, "value": m.value} for m in contributing_score_mods),
            ]
        bonus = stacked.get((ModifierTarget.SCORE, ability), 0)
        if bonus:
            effective_scores[ability] += bonus
    ability_mods = {ability: ability_mod(score) for ability, score in effective_scores.items()}

    total_level = familiar.level if familiar else character.level
    hp_max = (
        familiar.hp_max
        if familiar
        else max_hit_points([lvl.hit_points for lvl in character.levels], ability_mods["KO"], total_level)
    ) + stacked.get((ModifierTarget.HIT_POINTS, None), 0)
    # Legacy characters created before HP was computed at all may still have
    # a null damage_taken (see Character.damage_taken's docstring) — treated
    # as undamaged. `hp.current` (remaining HP) is derived here, not stored;
    # only damage is persisted.
    damage_taken = character.damage_taken if character.damage_taken is not None else 0
    hp_current = hp_max - damage_taken

    str_mod = ability_mods["ST"]
    dex_mod = ability_mods["GE"]
    bab = familiar.bab if familiar else character.bab
    base_saves = familiar.base_saves if familiar else creature.base_saves if creature else character.saves

    capped_dex_mod = dex_mod if max_dex_bonus is None else min(dex_mod, max_dex_bonus)
    ac_dex_mod = capped_dex_mod
    ac_modifiers = groups.get((ModifierTarget.AC, None), [])
    non_dodge_ac_modifiers = [m for m in groups.get((ModifierTarget.AC, None), []) if m.type != "dodge"]
    armor_class_flat_footed = 10 + stack(non_dodge_ac_modifiers)
    armor_class_flat_footed_breakdown = _ac_breakdown_flat_footed(groups)
    if any(context.has_active(effect_id) for effect_id in FLAT_FOOTED_EFFECT_IDS):
        # Counts as flat-footed right now, so the regular AC loses the Dex
        # and dodge bonuses too — a Dex penalty stays.
        ac_dex_mod = min(capped_dex_mod, 0)
        ac_modifiers = non_dodge_ac_modifiers
    armor_class = 10 + ac_dex_mod + stack(ac_modifiers)
    armor_class_breakdown = _ac_breakdown(ac_dex_mod, ac_modifiers)
    # Berührungs-RK: what a touch attack has to hit.
    touch_ac_modifiers = [m for m in ac_modifiers if m.type not in TOUCH_IGNORED_AC_TYPES]
    armor_class_touch = 10 + ac_dex_mod + stack(touch_ac_modifiers)
    armor_class_touch_breakdown = _ac_breakdown(ac_dex_mod, touch_ac_modifiers)
    equipment_slots = _build_equipment(character, items, gear_by_slot)

    if form is not None:
        # The form's base speed replaces the own one — 0 for a creature
        # without a land speed (Hai).
        base_speed = form.speeds["land"]
    else:
        base_speed = (species.land_speed if species else None) or race_speed(db, character.race_id) or 9
    # Medium/heavy armor slows its wearer (`rules/armor.py`); a companion's
    # armor is barding, which also grounds a flyer.
    slowed_by_armor = (
        not melded
        and armor_item is not None
        and effective_weight_class(armor_item, armor_gear_row) in SLOWING_ARMOR
        and not set(race_ability_ids) & SPEED_UNAFFECTED_BY_ARMOR_ABILITY_IDS
    )
    # A class's fast movement counts before the armor ("Dieser Bonus wird
    # angewandt, noch bevor die Bewegungsrate … durch … Rüstungen modifiziert
    # wird"), other speed bonuses after it.
    land_speed = base_speed + class_speed_bonus(context)
    if slowed_by_armor:
        land_speed = armored_speed(land_speed)
    heavy_barding = companion is not None and slowed_by_armor
    total_speed = land_speed + stacked.get((ModifierTarget.SPEED, None), 0)
    climb_speed = max(race_climb_speed(race_ability_ids) or 0, stacked.get((ModifierTarget.CLIMB_SPEED, None), 0)) or None
    burrow_speed = stacked.get((ModifierTarget.BURROW_SPEED, None), 0) or None
    swim_speed = stacked.get((ModifierTarget.SWIM_SPEED, None), 0) or None
    fly_speed = None if heavy_barding else stacked.get((ModifierTarget.FLY_SPEED, None), 0) or None
    fly_modifiers = contributing(groups.get((ModifierTarget.FLY_SPEED, None), []))
    # The fastest fly speed's maneuverability; at equal speed the better one
    # (a Luft-Elementargefährte improving its species' own flight).
    fly_maneuverability = (
        max(fly_modifiers, key=lambda m: (m.value, maneuverability_rank(m.detail))).detail if fly_modifiers else None
    )
    if form is not None:
        # The own movement modes are lost; only what the form spell passes
        # on, capped at its ranges and with its maneuverability.
        climb_speed = form.speeds.get("climb")
        burrow_speed = form.speeds.get("burrow")
        swim_speed = form.speeds.get("swim")
        fly_speed = form.speeds.get("fly")
        fly_maneuverability = form.fly_maneuverability
    # A climb/swim speed from any source carries a +8 Volksbonus on the
    # matching skill (`movement_mode_skill_modifiers`). Folded into
    # `groups` here, after the speeds are known but before
    # `_build_skills` reads them below.
    for modifier in movement_mode_skill_modifiers(climb_speed=climb_speed, swim_speed=swim_speed):
        groups.setdefault((modifier.target, modifier.target_id), []).append(modifier)
    gear = _build_gear(db, character)
    wands = _build_wands(db, character)
    # Melee *and* ranged (`ModifierTarget.ANY_ATTACK`'s docstring) — added to
    # every weapon below; natural attacks are melee, so they just get it
    # folded into their melee bonus.
    any_attack_bonus = stacked.get((ModifierTarget.ANY_ATTACK, None), 0)
    any_damage_bonus = stacked.get((ModifierTarget.ANY_DAMAGE, None), 0)
    # What melee gets *on top of* those: stacked together with them, so a
    # same-type bonus from both (Kampfrausch's and Feste Hoffnung's morale)
    # only counts once.
    attack_modifiers = groups.get((ModifierTarget.ATTACK, None), [])
    melee_attack_bonus = stack(attack_modifiers + groups.get((ModifierTarget.ANY_ATTACK, None), [])) - any_attack_bonus
    melee_damage_bonus = (
        stack(groups.get((ModifierTarget.DAMAGE, None), []) + groups.get((ModifierTarget.ANY_DAMAGE, None), []))
        - any_damage_bonus
    )
    # Amulett/Armschienen der mächtigen Fäuste: natural attacks and unarmed
    # strikes only.
    natural_enhancement = stacked.get((ModifierTarget.NATURAL_ENHANCEMENT, None), 0)
    # Teamwork-feat reminders on every melee attack (Genauer Schlag), naming
    # the master/companions who have the same feat.
    melee_attack_notes = teamwork_melee_attack_notes(*teamwork_partners(db, character, context))
    # In a melding form, weapons can't be wielded and the own natural
    # attacks are lost: only the creature's attacks remain.
    weapon_attacks = (
        (
            []
            if melded
            else _build_weapon_attacks(
                items, gear_by_slot, gear, bab, str_mod, dex_mod, melee_attack_bonus, melee_damage_bonus, context,
                granted_ability_ids, any_attack_bonus=any_attack_bonus, any_damage_bonus=any_damage_bonus, size=size,
                melee_attack_notes=melee_attack_notes, unarmed_enhancement=natural_enhancement,
            )
        )
        + _build_natural_attacks(
            items,
            {} if melded else gear_by_slot,
            set() if form else race_ability_ids,
            Counter() if form else granted_ability_ids,
            context,
            bab,
            str_mod,
            dex_mod,
            melee_attack_bonus + any_attack_bonus + natural_enhancement,
            melee_damage_bonus + any_damage_bonus + natural_enhancement,
            size=size,
            extra_attacks=form.natural_attacks if form else species.natural_attacks if species else (),
            natural_damage_bonus=stacked.get((ModifierTarget.NATURAL_DAMAGE, None), 0),
            melee_attack_notes=melee_attack_notes,
        )
        + _build_spell_touch_attacks(db, character, bab, str_mod, dex_mod, context, any_attack_bonus)
    )
    spellbook, spells_known = _build_prepared_spell_grades(
        db, character, level_counts_by_root_id, ability_mods, granted_ability_ids, items
    )
    concentration = _build_concentration(db, level_counts_by_root_id, ability_mods, stacked)
    cmb = bab + str_mod + stack(attack_modifiers + groups.get((ModifierTarget.CMB, None), []))
    notes_by_save = save_notes(granted_ability_ids)

    return {
        "id": str(character.id),
        "name": character.name,
        "race": race.name if race else "",
        "className": class_name,
        # Structured per-class breakdown behind the combined `className` display string above —
        # lets the spellbook "add" picker (`Spellbook.tsx`) resolve a spell grade's `baseClassId`
        # back to a class name for `GET /api/spells-by-class` (keyed by name, not id). `classes`
        # local var already computed above for `favored`/`class_name`, just reshaped here.
        "classes": [{"id": c["id"], "className": c["class_name"]} for c in classes],
        "archetype": archetype,
        # `Character.alignment` code (LG … CE) or `None` — labelled by the frontend.
        "alignment": character.alignment,
        "level": total_level,
        "hp": {"current": hp_current, "max": hp_max, "temporary": character.temporary_hit_points},
        "armorClass": armor_class,
        "armorClassBreakdown": armor_class_breakdown,
        "armorClassTouch": armor_class_touch,
        "armorClassTouchBreakdown": armor_class_touch_breakdown,
        "armorClassFlatFooted": armor_class_flat_footed,
        "armorClassFlatFootedBreakdown": armor_class_flat_footed_breakdown,
        "initiative": _fmt(dex_mod + stacked.get((ModifierTarget.INITIATIVE, None), 0)),
        "speed": format_meters(total_speed),
        "climbSpeed": format_meters(climb_speed) if climb_speed else None,
        "swimSpeed": format_meters(swim_speed) if swim_speed else None,
        "flySpeed": format_meters(fly_speed) if fly_speed else None,
        "burrowSpeed": format_meters(burrow_speed) if burrow_speed else None,
        "flyManeuverability": fly_maneuverability if fly_speed else None,
        "senses": _build_senses(groups),
        "defenses": build_defenses(groups),
        "roundLabel": "Runde 1",
        "abilities": [
            {
                "key": ability,
                "label": ABILITY_LABELS[ability],
                "score": effective_scores[ability],
                "mod": _fmt(ability_mods[ability]),
                "damage": ability_damage.get(ability, 0),
                "damageByKind": {
                    kind: ability_damage_amount(character, ability, kind) for kind in ("damage", "drain")
                },
                **({"breakdown": ability_score_breakdowns[ability]} if ability in ability_score_breakdowns else {}),
            }
            for ability in ("ST", "GE", "KO", "IN", "WE", "CH")
        ],
        "saves": [
            {
                "key": key,
                "label": label,
                "value": _fmt(
                    base_saves[key]
                    + ability_mods[SAVE_ABILITY[key]]
                    + stacked.get((SAVE_TARGET[key], None), 0)
                ),
                # Entrinnen/Verbessertes Entrinnen, `rules/save_notes.py`.
                **({"note": " · ".join(notes_by_save[key])} if key in notes_by_save else {}),
            }
            for key, label in SAVE_LABELS.items()
        ],
        "combat": [
            {"key": "bab", "label": "Grundangriffsbonus (GAB)", "value": _fmt(bab)},
            {
                "key": "cmb",
                "label": "Kampfmanöverbonus (KMB)",
                "value": _fmt(cmb),
                # Situational maneuver bonuses (Ergreifen), `rules/maneuvers.py`.
                **({"note": " · ".join(notes)} if (notes := cmb_notes(
                    [*(form.abilities if form else race_ability_ids), *granted_ability_ids], context, cmb
                )) else {}),
            },
            {
                "key": "cmd",
                "label": "Kampfmanöverabwehr (KMD)",
                "value": str(10 + bab + str_mod + dex_mod + stacked.get((ModifierTarget.CMD, None), 0)),
            },
            *concentration,
            # Size with space / natural reach, e.g. "Klein (1,5 m / 1,5 m)".
            {
                "key": "size",
                "label": "Größe",
                "value": (
                    f"{size} ({format_meters(SIZE_TABLE[size].space)} / "
                    f"{format_meters(SIZE_TABLE[size].reach_tall)})"
                ),
            },
        ],
        "skills": _build_skills(
            db,
            character,
            level_counts_by_root_id,
            ability_mods,
            total_speed,
            groups,
            context,
            skill_rank_details=skill_rank_details,
            extra_class_skill_ids=FAMILIAR_CLASS_SKILL_IDS if familiar else frozenset(),
        ),
        "feats": _build_feats(db, character) + (_species_feats(db, familiar.feats) if familiar else []),
        "traits": _build_traits(db, character),
        "classFeatures": _build_class_features(db, granted_ability_ids, context, frozenset(secondary_ability_ids)),
        "companionLevels": [] if companion else _build_companion_levels(db, character, context),
        # "character" | "companion" — the frontend hides what a companion
        # doesn't have (spells, favored class, level-up) by this.
        "kind": "companion" if companion else "character",
        # "player" | "npc" | "monster" (`Character.role`).
        "role": character.role,
        # Its hit dice aren't class levels, so it has no level-up.
        "racialHitDice": creature is not None,
        "companion": (
            {
                **companion_payload(companion, character, context),
                # Tricks (roadmap slice 10 step 5) and archetypes — animal companions only.
                **(
                    tricks_payload(db, companion, character, effective_scores["IN"])
                    if companion.link.track != "familiar"
                    else {"tricks": [], "trickPurpose": None, "trickLimits": None}
                ),
                "archetypeOptions": archetypes_payload(db) if companion.link.track != "familiar" else [],
            }
            if companion
            else None
        ),
        "raceAbilities": _build_race_abilities(db, race_ability_ids),
        # The active form (Gestalt), `None` outside one.
        "form": _form_payload(db, form),
        "favoredClassBonusOptions": _favored_class_bonus_options(db, favored_root_id, character.race_id),
        "favoredClassBonuses": _build_favored_class_bonuses(db, character),
        "spellsKnown": spells_known,
        "gear": gear,
        "wands": wands,
        "coins": {
            "pp": character.coins_pp,
            "gp": character.coins_gp,
            "sp": character.coins_sp,
            "cp": character.coins_cp,
        },
        # Sums in KM (`rules/item_value.py`): coins at 10:1 per step, gear and
        # wands at market value.
        "wealth": {
            "coinsCp": coins_to_cp(character.coins_pp, character.coins_gp, character.coins_sp, character.coins_cp),
            "itemsCp": sum(g["valueCp"] for g in gear) + sum(w["valueCp"] for w in wands),
            "itemsIncomplete": any(g.get("valueIncomplete") for g in gear),
        },
        "weaponAttacks": weapon_attacks,
        "equipmentSlots": equipment_slots,
        "spellbook": spellbook,
        "actions": _build_actions(db, character, granted_ability_ids, gear, context),
        "effectsActive": [],
        "activeEffects": _build_active_effects(db, character, context)
        + _build_item_granted_effects(db, items, gear_by_slot),
        "activatableSpells": _build_activatable_spells(db, context, {*race_ability_ids, *granted_ability_ids}),
        "activatableClassAbilities": _build_activatable_class_abilities(db, character, context, granted_ability_ids),
        "activatableFeats": _build_activatable_feats(db, character),
        "externalClassAbilities": _build_external_class_abilities(db),
        "externalSpells": _build_external_spells(db),
    }


def _form_payload(db: Session, form: FormState | None) -> dict | None:
    """The active form for the sheet: what was taken under which spell's
    rules, and the abilities it passes on (with range where it has one)."""
    if form is None:
        return None
    names = {
        row.id: row.name
        for row in db.scalars(select(BaseRaceAbility).where(BaseRaceAbility.id.in_(list(form.abilities))))
    }
    return {
        "creature": form.creature_name,
        "spell": form.spell_name,
        "size": form.size,
        "meldsGear": form.melds_gear,
        "abilities": sorted(
            (
                {"name": names[ability_id], "rangeM": range_m}
                for ability_id, range_m in form.abilities.items()
                if ability_id in names
            ),
            key=lambda entry: entry["name"],
        ),
    }


def _species_feats(db: Session, feats: list[dict]) -> list[dict]:
    """A familiar species' own feats (step 4), shaped like `_build_feats`'s
    rows, the chosen skill in parentheses ("Fertigkeitsfokus (Wahrnehmung)")."""
    rows = []
    for entry in feats:
        feat = db.get(BaseFeat, UUID(entry["feat_id"]))
        if feat is None:
            continue
        name = feat.name
        if entry.get("chosen_skill_id"):
            skill = db.get(BaseSkill, UUID(entry["chosen_skill_id"]))
            name = f"{feat.name} ({skill.name})" if skill else name
        rows.append(
            {
                "key": f"species-{feat.id}",
                "name": name,
                "description": feat.description,
                "hasHandler": has_mechanical_effect(feat.id),
                "partialNote": partial_effect_note(feat.id),
            }
        )
    return rows


def _feat_skill_choices(character: Character, species_feats: list[dict]) -> dict[UUID, frozenset[UUID]]:
    """`CharacterContext.feat_skill_choices`: every single-skill pick per
    feat, the character's own plus a familiar species' (`[{feat_id,
    chosen_skill_id}]`, string ids). Skill-pair feats (Kosmopolit) are
    `feat_skill_pair_choices`' job, so their first pick is left out here."""
    picks: dict[UUID, set[UUID]] = {}
    for level in character.levels:
        for entry in level.feats:
            if entry.chosen_skill_id is not None and entry.chosen_skill_id_2 is None:
                picks.setdefault(entry.feat_id, set()).add(entry.chosen_skill_id)
    for entry in species_feats:
        if entry.get("chosen_skill_id"):
            picks.setdefault(UUID(entry["feat_id"]), set()).add(UUID(entry["chosen_skill_id"]))
    return {feat_id: frozenset(skill_ids) for feat_id, skill_ids in picks.items()}


def _feat_manifestation_picks(character: Character) -> dict[UUID, tuple[str, ...]]:
    """`CharacterContext.feat_manifestation_picks`: every named pick per feat."""
    picks: dict[UUID, list[str]] = {}
    for level in character.levels:
        for entry in level.feats:
            if entry.chosen_manifestation is not None:
                picks.setdefault(entry.feat_id, []).append(entry.chosen_manifestation)
    return {feat_id: tuple(names) for feat_id, names in picks.items()}


def build_character_progression(character: Character, db: Session) -> dict:
    """The level-up wizard's baseline view of a character
    (`frontend/src/types/characterProgression.ts`'s `CharacterProgression`) —
    plain names/keys the wizard steps already expect (the same shape the mock
    `progression_1.json`/`progression_2.json` fixtures used before a real
    character could be leveled), not the sheet's fuller computed/display
    shape (`build_character_sheet`)."""
    race = db.get(BaseRace, character.race_id)

    level_by_root_id = {UUID(entry["id"]): entry["level"] for entry in character.classes}

    spells_known: dict[str, list[str]] = {}
    # Spell names known automatically via a chosen class option (Mystiker's
    # heilfokus/mystery/curse grants, Hexe's Schutzherr, ...) rather than a
    # real known-spell pick — a subset of `spells_known` the level-up
    # wizard's budget math must exclude (`LevelSpellStep.tsx`'s
    # `alreadyKnownByGrade`/`alreadyKnownNonGrade0`), same reasoning as
    # `level_up_character`'s own `already_known_non_granted_spells`
    # (`routers/characters.py`) — a granted spell never drew on that budget
    # to begin with, so counting it as "already known" against it would
    # silently eat a real known-spell slot.
    granted_spell_names: dict[str, list[str]] = {}
    for base_class_id_str, spell_ids in character.spell_ids.items():
        root = db.get(BaseClass, UUID(base_class_id_str))
        if root is None or not spell_ids:
            continue
        spells_known[root.name] = list(db.scalars(select(BaseSpell.name).where(BaseSpell.id.in_(spell_ids))).all())

        chosen_choice_ids = set(
            db.scalars(
                select(CharacterClassOption.choice_id).where(
                    CharacterClassOption.character_id == character.id,
                    CharacterClassOption.base_class_id == root.id,
                    CharacterClassOption.choice_id.is_not(None),
                )
            ).all()
        )
        granted_ids = granted_spell_ids_for_choices(
            db, root.id, chosen_choice_ids, level_by_root_id.get(root.id, 0)
        )
        if granted_ids:
            granted_spell_names[root.name] = list(
                db.scalars(select(BaseSpell.name).where(BaseSpell.id.in_(granted_ids))).all()
            )

    favored_membership = next((m for m in character.class_memberships if m.is_favored), None)
    favored_root_id = favored_membership.base_class_id if favored_membership else None

    # `featureLevels` rides along here (rather than the wizard hardcoding
    # `SECONDARY_CLASS_FEATURE_LEVELS` a second time) so the fixed Sekundärklasse
    # milestone levels (3/7/11/15/19, `rules/feat_slots.py`) have exactly one
    # source of truth — the level-up wizard just checks membership against
    # what the server actually sends.
    secondary_class = None
    if character.secondary_base_class_id is not None:
        secondary_root = db.get(BaseClass, character.secondary_base_class_id)
        if secondary_root is not None:
            secondary_class = {"name": secondary_root.name, "featureLevels": list(SECONDARY_CLASS_FEATURE_LEVELS)}

    return {
        "name": character.name,
        "race": race.name if race is not None else "",
        "classes": [
            {
                "id": entry["id"],
                "className": entry["class_name"],
                "level": entry["level"],
                "archetypes": entry["archetypes"],
                "options": entry["options"],
                "isFavored": entry["is_favored"],
            }
            for entry in character.classes
        ],
        # Full effective score (race/flex/equipped-gear/ability-damage), not
        # the raw `character.ability_scores` column — the same computation
        # `build_character_sheet`'s own "abilities" display and the level-up
        # endpoint's own budget check (`routers/characters.py`) use, so the
        # wizard's skill/spell-point budgets and ability-mod previews agree
        # with what the character sheet shows and what the backend actually
        # enforces. A level's own permanent ability-score increase is
        # already folded in here too (level-up persists it straight onto
        # the base column, `routers/characters.py`'s `ability_increase`
        # handling) — only *this* level-up's own pending pick isn't, which
        # the frontend's `effectiveAbilityTotal` adds on top of this value.
        "abilityScores": full_effective_ability_scores(db, character, race_ability_score_mods(db, character.race_id)),
        "feats": [entry["name"] for entry in _build_feats(db, character)],
        "traits": [row["name"] for row in _build_traits(db, character)],
        # Alternate-trait names (not the flex ability-score pick) - needed by
        # the level-up wizard to tell whether a race's skill-point-per-level
        # bonus (e.g. Human's Geschult) was traded away, same "replaces"
        # check creation's own skillPointsTotal does.
        "altTraits": character.alt_traits,
        "useBackgroundSkills": character.use_background_skills,
        # The level-up wizard offers NPC classes only to an NPC or monster.
        "role": character.role,
        "skillRanks": character.skill_ranks,
        # Per-(skill, specialization) breakdown, so the level-up wizard can
        # pre-seed an existing Handwerk/Beruf/Auftreten specialization
        # ("bereits N Ränge") as its own addable-to row instead of collapsing
        # every specialization of a skill into one number the way
        # `skillRanks` above does.
        "skillRankDetails": [
            {
                "skillId": str(entry["skill_id"]),
                "specializationId": str(entry["specialization_id"]) if entry["specialization_id"] else None,
                "customSpecialization": entry["custom_specialization"],
                "ranks": entry["ranks"],
            }
            for entry in character.skill_rank_details
        ],
        "spellsKnown": spells_known,
        "grantedSpellNames": granted_spell_names,
        "favoredClassBonusOptions": _favored_class_bonus_options(db, favored_root_id, character.race_id),
        "favoredClassBonusDescriptions": _favored_class_bonus_descriptions(db, favored_root_id, character.race_id),
        "favoredClassBonusShortLabels": _favored_class_bonus_short_labels(db, favored_root_id, character.race_id),
        "secondaryClass": secondary_class,
        "history": build_character_history(character, db),
        **(_companion_progression(db, character) if character.master_character_id is not None else {}),
    }


def _companion_progression(db: Session, companion: Character) -> dict:
    """The level-up wizard's companion mode (roadmap slice 10 step 3): the
    wizard fills in the lowest open HD, so `classes` reports the HD *before*
    it (the wizard's "new level" is then exactly that HD, and its budgets —
    skill points, feat at odd HD, ability increase every 4th — line up
    without a second code path), and `companion` carries what's different:
    the pseudo class as a `ClassDef` (it isn't on `/api/classes`), whether
    the HD still needs its HP roll, the skills allowed while IN < 3 and the
    PRD's recommended feats."""
    pseudo_class = companion_class(db)
    pending = pending_levels(companion)
    open_hit_die = pending[0] if pending else None
    completed = open_hit_die.level - 1 if open_hit_die else companion.level
    class_skill_ids = [
        str(skill_id)
        for skill_id in db.scalars(
            select(BaseClassSkill.skill_id).where(
                BaseClassSkill.base_class_id == pseudo_class.id, BaseClassSkill.option_choice_id.is_(None)
            )
        )
    ]
    allowed = allowed_skill_ids(pseudo_class, companion_intelligence(db, companion))
    return {
        "classes": [
            {
                "id": str(pseudo_class.id),
                "className": pseudo_class.name,
                "level": completed,
                "archetypes": [],
                "options": {},
                "isFavored": False,
            }
        ],
        "companion": {
            "openHitDie": open_hit_die.level if open_hit_die else None,
            "openHitDice": len(pending),
            "hitPointsOpen": open_hit_die is not None and open_hit_die.hit_points is None,
            "firstFeat": open_hit_die is not None and is_first_feat_level(open_hit_die.level),
            "allowedSkillIds": sorted(str(skill_id) for skill_id in allowed) if allowed is not None else None,
            "recommendedFeatIds": pseudo_class.recommended_feat_ids or [],
            "classDef": {
                "id": str(pseudo_class.id),
                "name": pseudo_class.name,
                "archetypes": ["Keiner"],
                "skillPointsBase": pseudo_class.skill_points_base,
                "spellType": "none",
                "allowedAlignments": None,
                "classSkills": class_skill_ids,
                "optionGroups": [],
                "archetypeOptionOverrides": {},
                "archetypeCastingAbility": {},
                "archetypeDescriptions": {},
                "bonusFeatLevels": [],
                "bonusFeatOptionsByLevel": {},
                "archetypeBonusFeatOptionsByLevel": {},
                "archetypeBonusFeatLevels": {},
                "archetypeWeaponChoiceAbilityId": {},
                "castingAbility": None,
                "spellTradition": None,
                "spellsKnownByLevel": {},
                "babProgression": pseudo_class.bab_progression,
                "hitDice": pseudo_class.hit_dice,
                "fortSave": pseudo_class.fort_save,
                "refSave": pseudo_class.ref_save,
                "willSave": pseudo_class.wil_save,
            },
        },
    }


def build_character_history(character: Character, db: Session) -> list[dict]:
    """Reconstructs a level-up history log purely from `CharacterLevel` audit
    rows (level 1 is character creation, not a level-up event, so it's
    skipped) — no separate `history` table (roadmap.md slice 7's "thick"
    item); everything here was already written by `routers/characters.py`'s
    level-up endpoint, this just formats it. Shared by
    `build_character_progression`'s `history` field and the standalone
    `GET /api/characters/{id}/history` endpoint (`main.py`)."""
    level_ids = {level.base_class_id for level in character.levels}
    roots_by_id = {root.id: root for root in db.scalars(select(BaseClass).where(BaseClass.id.in_(level_ids))).all()}

    # Favored-class-bonus pick per level, keyed by `level_id` - "hp"/"skill"
    # included, now that they're real `CharacterClassOption` rows too
    # (`add_generic_favored_class_bonus_choices.py`) instead of vanishing
    # into `hit_points`/the skill-point budget with no trace.
    favored_bonus_by_level_id = {
        option.level_id: option.choice
        for option in character.class_options
        if option.group_key == "favored_class_bonus"
    }

    entries = []
    for level in character.levels:
        if level.level == 1:
            continue
        root = roots_by_id.get(level.base_class_id)
        parts = [f"{root.name if root is not None else '?'} Stufe {level.level}"]

        favored_bonus = favored_bonus_by_level_id.get(level.id)
        if favored_bonus == "hp":
            parts.append("Bevorzugte Klasse: +1 TP")
        elif favored_bonus == "skill":
            parts.append("Bevorzugte Klasse: +1 Fertigkeitsrang")
        elif favored_bonus is not None:
            parts.append(f"Bevorzugte Klasse: {favored_bonus}")

        for feat_entry in level.feats:
            feat = db.get(BaseFeat, feat_entry.feat_id)
            if feat is not None:
                parts.append(f"Talent: {feat.name}")
        if level.ability_increase:
            parts.append(f"Attribut +1: {level.ability_increase}")
        skill_names = []
        for entry in level.skill_ranks:
            skill = db.get(BaseSkill, entry.skill_id)
            if skill is None:
                continue
            specialization_label = entry.custom_specialization
            if entry.specialization_id is not None:
                specialization = db.get(BaseSkillSpecialization, entry.specialization_id)
                specialization_label = specialization.name if specialization is not None else None
            skill_names.append(f"{skill.name} ({specialization_label})" if specialization_label else skill.name)
        if skill_names:
            parts.append(f"Fertigkeiten: {', '.join(skill_names)}")
        for spell_entry in level.spells:
            spell = db.get(BaseSpell, spell_entry.spell_id)
            if spell is not None:
                parts.append(f"Neuer Zauber: {spell.name}")

        entries.append(
            {
                "id": str(level.id),
                "date": level.created_at.date().isoformat() if level.created_at else "",
                "description": f"Stufe {level.level - 1} → {level.level}: {' · '.join(parts)}",
            }
        )
    return entries


def _described(db: Session, model: type, ids: list[UUID]) -> list[dict]:
    if not ids:
        return []
    rows = db.scalars(select(model).where(model.id.in_(ids))).all()
    return [
        {
            "key": str(row.id),
            "name": row.name,
            "description": row.description,
            "hasHandler": has_mechanical_effect(row.id),
            "partialNote": partial_effect_note(row.id),
        }
        for row in rows
    ]


def _build_feats(db: Session, character: Character) -> list[dict]:
    """Like `_described`, but one row per `CharacterFeat` pick rather than
    per distinct feat id — an open-choice feat (Waffenfokus, Fertigkeitsfokus,
    Zauberfokus, ...; see `BaseFeat.sub_choice_type`) can legitimately be
    taken more than once for different weapons/skills/schools, so `_described`'s
    dedup-by-id would otherwise collapse those into a single row and drop the
    sub-choice display entirely. The chosen weapon/skill/school is appended
    to the feat's name for display (e.g. "Waffenfokus (Langschwert)") — there's
    no separate structured field for it in the frontend's `Character` type."""
    entries = [entry for level in character.levels for entry in level.feats]
    if not entries:
        return []

    feats_by_id = {
        feat.id: feat
        for feat in db.scalars(select(BaseFeat).where(BaseFeat.id.in_({e.feat_id for e in entries}))).all()
    }
    weapon_ids = {e.chosen_weapon_id for e in entries if e.chosen_weapon_id is not None}
    weapons_by_id = (
        {item.id: item for item in db.scalars(select(BaseItem).where(BaseItem.id.in_(weapon_ids))).all()}
        if weapon_ids
        else {}
    )
    skill_ids = {e.chosen_skill_id for e in entries if e.chosen_skill_id is not None}
    skills_by_id = (
        {skill.id: skill for skill in db.scalars(select(BaseSkill).where(BaseSkill.id.in_(skill_ids))).all()}
        if skill_ids
        else {}
    )

    result = []
    for entry in entries:
        feat = feats_by_id.get(entry.feat_id)
        if feat is None:
            continue
        sub_choice_label = None
        if entry.chosen_weapon_id is not None:
            weapon = weapons_by_id.get(entry.chosen_weapon_id)
            sub_choice_label = weapon.name if weapon is not None else None
        elif entry.chosen_skill_id is not None:
            skill = skills_by_id.get(entry.chosen_skill_id)
            sub_choice_label = skill.name if skill is not None else None
        elif entry.chosen_spell_school is not None:
            sub_choice_label = entry.chosen_spell_school
        elif entry.chosen_manifestation is not None:
            sub_choice_label = entry.chosen_manifestation
        name = f"{feat.name} ({sub_choice_label})" if sub_choice_label else feat.name
        result.append(
            {
                "key": str(entry.id),
                "name": name,
                "description": feat.description,
                "hasHandler": has_mechanical_effect(feat.id),
                "partialNote": partial_effect_note(feat.id),
            }
        )
    return result


def _build_traits(db: Session, character: Character) -> list[dict]:
    """Like `_described`, but appends the chosen skill to a trait's name for
    display (e.g. "Gewitztes Wortspiel (Bluffen)") when `CharacterTrait.
    chosen_skill_id` is set — same reasoning and shape as `_build_feats`'s
    own sub-choice label, sized for traits' one sub-choice kind."""
    entries = [entry for level in character.levels for entry in level.traits]
    if not entries:
        return []

    traits_by_id = {
        trait.id: trait
        for trait in db.scalars(select(BaseTrait).where(BaseTrait.id.in_({e.trait_id for e in entries}))).all()
    }
    skill_ids = {e.chosen_skill_id for e in entries if e.chosen_skill_id is not None}
    skills_by_id = (
        {skill.id: skill for skill in db.scalars(select(BaseSkill).where(BaseSkill.id.in_(skill_ids))).all()}
        if skill_ids
        else {}
    )

    result = []
    for entry in entries:
        trait = traits_by_id.get(entry.trait_id)
        if trait is None:
            continue
        skill = skills_by_id.get(entry.chosen_skill_id) if entry.chosen_skill_id is not None else None
        name = f"{trait.name} ({skill.name})" if skill is not None else trait.name
        # "key" stays the trait's own id (unlike `_build_feats`'s per-pick
        # `CharacterFeat.id`) — a trait can never be taken twice, so there's
        # no ambiguity forcing a per-instance key, and `BaseTrait.id` is what
        # every existing caller (`test_character_sheet.py`'s
        # `{t["key"] for t in body["traits"]} == {trait_id}`,
        # `buildSearchIndex.ts`) already expects.
        result.append(
            {
                "key": str(trait.id),
                "name": name,
                "description": trait.description,
                "hasHandler": has_mechanical_effect(trait.id),
                "partialNote": partial_effect_note(trait.id),
            }
        )
    return result


def _ac_breakdown(dex_mod: int, ac_modifiers: list[Modifier]) -> list[dict]:
    """Ordered `{label, value}` line items that sum to `armor_class` (or the
    touch AC, given its modifiers) exactly
    (`10 + dex_mod + stack(ac_modifiers)`) — the frontend's
    value-origin tooltip. Only the `contributing()`-filtered survivors of the
    AC group are listed (`rules/modifiers.py`'s `contributing` docstring):
    PF1e's same-type-doesn't-stack rule means a suppressed same-type
    modifier never actually counted toward `armor_class`, so listing it here
    too would make the breakdown sum to more than the displayed total."""
    entries = [
        {"label": "Basis", "value": 10},
        {"label": "Geschicklichkeit", "value": dex_mod},
    ]
    entries.extend(
        {"label": modifier.source, "value": modifier.value}
        for modifier in contributing(ac_modifiers)
    )
    return entries


def _ac_breakdown_flat_footed(groups: dict[tuple[ModifierTarget, str | None], list[Modifier]]) -> list[dict]:
    """Same shape as `_ac_breakdown`, for the RK a character has while
    denied their Dexterity bonus to AC ("auf dem falschen Fuß") — PF1e RAW
    drops both the Dex bonus and any dodge-type bonus in that case (e.g.
    Ausweichen, or a future Gewitzte-Verteidigung handler), so unlike
    `_ac_breakdown` there is no "Geschicklichkeit" line at all, and
    `type == "dodge"` modifiers are excluded before `contributing()` picks
    the survivors. Sums to `armor_class_flat_footed` exactly, same
    `contributing()`-only-lists-what-counted reasoning as `_ac_breakdown`."""
    non_dodge = [m for m in groups.get((ModifierTarget.AC, None), []) if m.type != "dodge"]
    entries = [{"label": "Basis", "value": 10}]
    entries.extend({"label": modifier.source, "value": modifier.value} for modifier in contributing(non_dodge))
    return entries


def _build_skills(
    db: Session,
    character: Character,
    level_counts_by_root_id: dict[UUID, int],
    ability_mods: dict[str, int],
    total_speed: int,
    groups: dict[tuple[ModifierTarget, str | None], list[Modifier]],
    context: CharacterContext,
    *,
    skill_rank_details: list[dict] | None = None,
    extra_class_skill_ids: frozenset[UUID] = frozenset(),
) -> list[dict]:
    # `skill_rank_details`/`extra_class_skill_ids`: a familiar's ranks are
    # its master's and its class skills the familiar ones (step 4).
    #
    # Per-(skill, specialization) ranks, grouped by base skill id — a
    # `has_specialization` skill (Handwerk/Beruf/Auftreten) fans out into one
    # row per specialization the character actually has; every other skill
    # still gets at most one row, same as before.
    ranks_by_skill: dict[UUID, list[dict]] = defaultdict(list)
    for entry in skill_rank_details if skill_rank_details is not None else character.skill_rank_details:
        if entry["ranks"] > 0:
            ranks_by_skill[entry["skill_id"]].append(entry)

    specialization_ids = {
        entry["specialization_id"]
        for rows in ranks_by_skill.values()
        for entry in rows
        if entry["specialization_id"] is not None
    }
    specialization_names = {
        row.id: row.name
        for row in db.scalars(
            select(BaseSkillSpecialization).where(BaseSkillSpecialization.id.in_(specialization_ids))
        ).all()
    }

    # Every situational (never-folded-into-`value`) skill bonus this
    # character currently has, grouped by which skill it targets — scopes 1
    # (granted class ability) and 2 (feat) resolved generically via
    # `rules/handlers.py`'s `SITUATIONAL_SKILL_HANDLERS`, scope 3
    # (universal — currently just the jump bonus) called directly since it
    # has no id to look up (see that module's docstring for the full model).
    # Computed once, up front, rather than each skill row re-deriving it.
    notes_by_skill: dict[UUID, list[SkillNote]] = defaultdict(list)
    for note in [jump_skill_note(total_speed), *situational_skill_notes(context), *familiar_master_skill_notes(context)]:
        notes_by_skill[note.skill_id].append(note)

    class_skill_ids: set[UUID] = set()
    if level_counts_by_root_id:
        # option_choice_id IS NULL only: unconditional class skills. Mystery-
        # conditional additions (Mystiker/Oracle) exist in the table but
        # aren't cross-referenced against this character's actual
        # CharacterClassOption picks yet - composition is real data, this
        # computation is still open (same "not yet enforced" state as every
        # other option-gated pool in this codebase, see todos.md).
        # A class ability can strike a skill from its own class's list
        # (Göttlicher Jäger: Wissen (Gewölbekunde)) — only that class's
        # row is dropped, another class listing the skill still counts.
        removed_by_root_id = removed_class_skill_ids(context)
        class_skill_ids = {
            skill_id
            for base_class_id, skill_id in db.execute(
                select(BaseClassSkill.base_class_id, BaseClassSkill.skill_id).where(
                    BaseClassSkill.base_class_id.in_(level_counts_by_root_id),
                    BaseClassSkill.option_choice_id.is_(None),
                )
            ).all()
            if skill_id not in removed_by_root_id.get(base_class_id, frozenset())
        }
    # A trait/feat can make a skill a class skill regardless of the
    # character's actual classes (e.g. "Begabt" and Auftreten) — folded in
    # unconditionally, not gated behind `level_counts_by_root_id` above.
    class_skill_ids |= granted_class_skill_ids(context) | extra_class_skill_ids
    # A trait replacing a skill's ability (Personifizierte Weisheit: WE).
    substituted_abilities = skill_ability_substitutions(context)

    def _skill_entry(skill: BaseSkill, ranks: int, label: str, key: str) -> dict:
        ability = substituted_abilities.get(skill.id, skill.ability)
        ab_mod = ability_mods.get(ability, 0)
        # PF1e RAW: the +3 class-skill bonus only applies once at least 1 rank
        # is invested — a class skill with 0 ranks is still untrained/no
        # better than a cross-class skill.
        class_bonus = 3 if ranks and skill.id in class_skill_ids else 0
        # Unconditional feat/race/class-ability skill bonuses (e.g.
        # Einschüchternde Kraft's ST modifier on Einschüchtern,
        # `rules/feats.py`; Halb-Ork's Einschüchternd, `race_skill_modifiers`
        # above) — 0 for every skill without such a handler, same "wired
        # ahead of the first producer" convention `ModifierTarget.SKILL` was
        # declared under. Keyed by the base skill id, not this row's specific
        # specialization — no handler targets one specialization yet (see
        # roadmap.md's deferred follow-up for the Wilder Seemann note below).
        # Modifiers without a `target_id` apply to every skill (Feste Hoffnung).
        skill_modifiers = groups.get((ModifierTarget.SKILL, str(skill.id)), []) + groups.get(
            (ModifierTarget.SKILL, None), []
        )
        handler_bonus = stack(skill_modifiers)
        base_value = ranks + ab_mod + class_bonus + handler_bonus
        entry = {"key": key, "label": label, "value": _fmt(base_value)}
        # Value-origin tooltip: only the fixed components that actually
        # contributed (0-value ones dropped — a skill row is shown for every
        # untrained/non-class skill too, so most rows would otherwise carry
        # 2-3 always-zero lines) plus every `contributing()`-surviving
        # handler `Modifier` for this skill (feat/race bonuses, e.g.
        # Einschüchternde Kraft/Halb-Orks Einschüchternd). Sums to
        # `base_value` exactly, same reasoning as `_ac_breakdown`. Deliberately
        # excludes `notes_by_skill` (Wilder Seemann/jump) — those are
        # situational and never folded into `base_value` in the first place.
        breakdown = []
        if ranks:
            breakdown.append({"label": "Ränge", "value": ranks})
        if ab_mod:
            breakdown.append({"label": f"Attributsbonus ({ABILITY_LABELS[ability]})", "value": ab_mod})
        if class_bonus:
            breakdown.append({"label": "Klassenfertigkeit", "value": class_bonus})
        breakdown.extend(
            {"label": modifier.source, "value": modifier.value}
            for modifier in contributing(skill_modifiers)
        )
        if breakdown:
            entry["breakdown"] = breakdown
        # The note shows the full ready-to-roll total (this skill's base
        # value + the situational bonus), not just the isolated bonus — a
        # player wants one usable number, not a formula piece to add up
        # themselves. Carried over onto every specialization row of a
        # `has_specialization` skill (e.g. every Beruf specialization the
        # character has gets the Wilder Seemann note, not just "Beruf
        # (Seemann)" specifically) — same imprecision `notes_by_skill`
        # already had before specializations existed, since no handler
        # targets one specific specialization yet.
        notes = [
            f"{note.title}: {_fmt(base_value + note.value)} gesamt "
            f"({label} {_fmt(base_value)} + {note.modifier_label} {_fmt(note.value)}{note.detail})"
            for note in notes_by_skill.get(skill.id, [])
        ]
        if notes:
            entry["note"] = "; ".join(notes)
        return entry

    result = []
    for skill in db.scalars(select(BaseSkill).order_by(BaseSkill.name)).all():
        if skill.has_specialization:
            # No generic/"ungeübt" fallback row — a Handwerk/Beruf/Auftreten
            # row only exists once a specialization has been picked and has
            # at least 1 rank.
            for row in ranks_by_skill.get(skill.id, []):
                specialization_label = (
                    specialization_names.get(row["specialization_id"])
                    if row["specialization_id"] is not None
                    else row["custom_specialization"]
                )
                # Ranks recorded before this feature existed have neither
                # field set — show them plainly (no dangling "(None)") rather
                # than losing the character's invested ranks off the sheet.
                label = f"{skill.name} ({specialization_label})" if specialization_label else skill.name
                key = f"{skill.id}#{row['specialization_id'] or row['custom_specialization'] or ''}"
                result.append(_skill_entry(skill, row["ranks"], label, key))
        else:
            # Every skill usable untrained belongs on the sheet even at 0
            # ranks (PF1e core's "Trained Only" column,
            # `BaseSkill.trained_only`) — a trained-only skill only shows up
            # once ranks are actually invested.
            rows = ranks_by_skill.get(skill.id, [])
            ranks = rows[0]["ranks"] if rows else 0
            if skill.trained_only and not ranks:
                continue
            result.append(_skill_entry(skill, ranks, skill.name, str(skill.id)))
    return result


def granted_class_ability_ids(
    db: Session, character: Character, level_counts_by_root_id: dict[UUID, int]
) -> Counter[UUID]:
    """See `granted_class_ability_ids_with_roots` — this is its first half,
    for every caller that doesn't care which class granted an ability."""
    return granted_class_ability_ids_with_roots(db, character, level_counts_by_root_id)[0]


def granted_class_ability_ids_with_roots(
    db: Session, character: Character, level_counts_by_root_id: dict[UUID, int]
) -> tuple[Counter[UUID], dict[UUID, frozenset[UUID]]]:
    """Which `BaseClassAbility` ids this character actually has, resolved
    against their level count/archetype/option picks — shared by
    `_build_class_features` (display, only cares which ids are present) and
    `rules/speed.py`'s class-granted speed bonus (computation), so the two
    can never drift on what counts as "granted".

    A `Counter`, not a `set`: some abilities are one `BaseClassAbility` row
    with several level-gated `BaseClassAbilityGrant`s — a single feature
    whose description covers its own scaling in prose (e.g. Barbar's
    Schadensreduzierung, granted again at 10./13./16./19. Stufe to say "+1
    each time"), but occasionally a genuinely repeating flat bonus instead
    (e.g. Mönch's Schnelligkeit, +3 m at 3./6./9./12./15./18. Stufe, each
    repetition really is another +3 m). A plain set can't tell those apart;
    the count can — `_build_class_features` still just needs presence
    (`list(counter)`), but a speed-bonus handler keyed by ability id can
    multiply its per-grant value by how many of that ability's grants are
    currently met, so a repeating class feature is only computed once
    (here) rather than every consumer re-deriving it.

    Second element (2026-10-17, roadmap slice 10 step 1): which root
    class(es) actually granted each ability — the raw input
    `rules/companions.py` needs when one ability counts a different class's
    level depending on who granted it (the Kleriker's Tier-Domäne taken by a
    Druide via "Bund mit der Natur", `CharacterContext.granting_root_ids_by_ability`)."""
    if not level_counts_by_root_id:
        return Counter(), {}

    # Archetypes don't have independent levels — an archetype's own grants
    # (`BaseClassAbilityGrant.base_class_id` = the archetype's id, see that
    # model's docstring) are gated against the level count of the root class
    # they're taken with, same as the root's own grants.
    root_id_by_class_id: dict[UUID, UUID] = {root_id: root_id for root_id in level_counts_by_root_id}
    archetype_ids: set[UUID] = set()
    for membership in character.class_memberships:
        base_class = membership.base_class
        if base_class.arch_class_of in level_counts_by_root_id:
            root_id_by_class_id[base_class.id] = base_class.arch_class_of
            archetype_ids.add(base_class.id)

    chosen_option_ids: set[UUID] = set()
    picks = {(option.base_class_id, option.group_key, option.choice) for option in character.class_options}
    if picks:
        chosen_option_ids = set(
            db.scalars(
                select(BaseClassOptionChoice.id)
                .join(BaseClassOptionGroup, BaseClassOptionGroup.id == BaseClassOptionChoice.group_id)
                .where(
                    tuple_(
                        BaseClassOptionGroup.base_class_id, BaseClassOptionGroup.key, BaseClassOptionChoice.name
                    ).in_(sorted(picks))
                )
            )
        )

    grants = db.scalars(
        select(BaseClassAbilityGrant).where(BaseClassAbilityGrant.base_class_id.in_(root_id_by_class_id))
    ).all()

    replaced_grant_ids: set[UUID] = set()
    if archetype_ids:
        replaced_grant_ids = set(
            db.scalars(
                select(BaseClassAbilityReplacement.replaces_grant_id).where(
                    BaseClassAbilityReplacement.archetype_class_id.in_(archetype_ids)
                )
            ).all()
        )

    ability_counts: Counter[UUID] = Counter()
    granting_roots: dict[UUID, set[UUID]] = {}
    for grant in grants:
        if grant.id in replaced_grant_ids:
            continue
        root_id = root_id_by_class_id[grant.base_class_id]
        if grant.level > level_counts_by_root_id[root_id]:
            continue
        if grant.option_choice_id is not None and grant.option_choice_id not in chosen_option_ids:
            continue
        ability_counts[grant.ability_id] += 1
        granting_roots.setdefault(grant.ability_id, set()).add(root_id)

    return ability_counts, {ability_id: frozenset(roots) for ability_id, roots in granting_roots.items()}


def _build_class_features(
    db: Session,
    granted_ability_ids: Counter[UUID],
    context: CharacterContext,
    secondary_ability_ids: frozenset[UUID] = frozenset(),
) -> list[dict]:
    """`secondary_ability_ids` (`rules/secondary_class.py`) tags which of
    these were granted by the Sekundärklasse alternate rule rather than a
    real class level, so the sheet can badge them distinctly (e.g.
    "Sekundärklassenmerkmal") — same "computed flag on the described row"
    shape as `_described`'s own `hasHandler`. `summary` is the feature's
    computed read-out (`rules/handlers.py`'s `FEATURE_SUMMARY_HANDLERS`, e.g.
    Tierempathie's "1W20 + 7"), `None` for every feature without one."""
    entries = _described(db, BaseClassAbility, list(granted_ability_ids))
    for entry in entries:
        ability_id = UUID(entry["key"])
        entry["isSecondary"] = ability_id in secondary_ability_ids
        entry["summary"] = _feature_summary(ability_id, context)
    return entries


def _build_companion_levels(db: Session, character: Character, context: CharacterContext) -> list[dict]:
    """Effective master level per companion track (roadmap slice 10 step 1,
    `rules/companions.py`) with its breakdown, so wrong source data is
    visible on the sheet ("Druide 4 + Waldläufer 6 − 3 + Stallmeister +1").
    Only tracks the character actually has a companion source for."""
    sources = db.scalars(select(BaseCompanionLevelSource)).all()
    if not sources:
        return []
    class_names = {row.id: row.name for row in db.scalars(select(BaseClass).where(BaseClass.arch_class_of.is_(None)))}
    slots = slots_payload(db, companion_slots(db, character, context))
    result = []
    for track in TRACKS:
        track_level = master_effective_level(track, sources, context, class_names)
        if track_level is None:
            continue
        result.append(
            {
                "track": track,
                "label": TRACK_LABELS[track],
                "level": track_level.level,
                "uncapped": track_level.uncapped,
                "breakdown": [
                    {"label": c.label, "value": c.value, "detail": c.detail} for c in track_level.contributions
                ],
                # Entitlements of this track (roadmap slice 10 step 2b): allowed
                # species and the companion filling each, if any.
                "slots": [slot for slot in slots if slot["track"] == track],
            }
        )
    return result


def _build_senses(groups: dict[tuple[ModifierTarget, str | None], list[Modifier]]) -> list[dict]:
    """The sheet's "Sinne" line (`rules/senses.py`): one entry per sense the
    character has, longest range per `stack()`'s type cap, `range` `None`
    for a sense without one (Dämmersicht). `note` joins the drawbacks of
    the counting sources (lichtempfindlich), `sources` names them."""
    senses = []
    for target, label in SENSE_LABELS.items():
        group = groups.get((target, None))
        if not group:
            continue
        counted = contributing(group)
        range_m = stack(group)
        details = sorted({m.detail for m in counted if m.detail})
        senses.append(
            {
                "key": target.value,
                "label": label,
                "range": format_meters(range_m) if range_m > 0 else None,
                "note": ", ".join(details) or None,
                "sources": sorted({m.source for m in counted}),
            }
        )
    return senses


def _build_race_abilities(db: Session, race_ability_ids: set[UUID]) -> list[dict]:
    """`race_ability_ids` is `build_character_sheet`'s own
    `effective_race_ability_ids(...)` result — the character's *actual*
    trait set (base grants minus whichever a chosen alternate swapped away,
    plus the chosen alternates themselves), not every base grant
    unconditionally. Fixes a pre-existing gap: this used to query
    `RaceAbilityGrant` directly by `race_id` alone, so a chosen alt-trait
    (e.g. Halb-Ork's Reißzähne) never showed here and the trait it replaced
    (Orkische Wildheit) incorrectly still did."""
    return _described(db, BaseRaceAbility, list(race_ability_ids))


def _favored_class_bonus_options(db: Session, favored_root_id: UUID | None, race_id: UUID) -> list[str]:
    """Which values are currently legal for `LevelUp.favored_class_bonus`
    for this character's one favored class — "hp"/"skill" (now real,
    race-independent `BaseClassOptionChoice` rows every class offers, same
    as any other favored-class-bonus value, see
    `add_generic_favored_class_bonus_choices.py`) plus this class's own
    race-scoped alternates (`favored_class_bonus_race_choices`, shared with
    `routers/characters.py`'s creation-time validation). Sorted with "hp"/
    "skill" first, then the alternates, so the picker's chip order doesn't
    depend on DB insertion order now that they're all one query result. The
    level-up wizard renders this list directly — no client-side race
    filtering needed, same reasoning `race_skill_modifiers`'s docstring
    gives for keeping composition-vs-character-scoped filtering
    server-side."""
    choices = favored_class_bonus_race_choices(db, favored_root_id, race_id)
    order = {"hp": 0, "skill": 1}
    return sorted((choice.name for choice in choices), key=lambda name: (order.get(name, 2), name))


def _favored_class_bonus_descriptions(db: Session, favored_root_id: UUID | None, race_id: UUID) -> dict[str, str]:
    """Choice name -> full rules text, for this class's own race-scoped
    favored-class-bonus alternates only ("hp"/"skill" excluded — the
    level-up wizard already has fixed, friendly text for those two, and
    neither has a matching `BaseClassAbilityGrant` to look a description up
    from anyway). Lets the wizard's summary step ("Zusammenfassung",
    2026-08-16 — a player picking e.g. "Halb-Ork (Barbar)" saw no indication
    anywhere of what that choice actually does) show the real rules text
    instead of just the bare catalog name."""
    choices = [c for c in favored_class_bonus_race_choices(db, favored_root_id, race_id) if c.name not in ("hp", "skill")]
    descriptions_by_choice_id = _ability_descriptions_by_choice_id(db, [choice.id for choice in choices])
    return {choice.name: descriptions_by_choice_id.get(choice.id, "") for choice in choices}


def _favored_class_bonus_short_labels(db: Session, favored_root_id: UUID | None, race_id: UUID) -> dict[str, str]:
    """Choice name -> short, button-sized label (`rules/favored_class_bonuses.py`'s
    `SHORT_LABELS`, e.g. "+1 Rd. Kampfrausch/Tag") for this class's own
    race-scoped alternates only ("hp"/"skill" excluded, same reasoning as
    `_favored_class_bonus_descriptions` above) — the level-up wizard's
    picker chips show this instead of the bare catalog name, so a player
    doesn't need to hover to understand what a chip does (2026-08-16).
    Falls back to the catalog name itself for a choice with no short label
    yet, so a future race's alternates still render *something* before this
    dict is filled in for them."""
    choices = [c for c in favored_class_bonus_race_choices(db, favored_root_id, race_id) if c.name not in ("hp", "skill")]
    return {choice.name: FAVORED_CLASS_BONUS_SHORT_LABELS.get(choice.id, choice.name) for choice in choices}


def build_favored_class_bonus_options(db: Session, base_class_id: UUID, race_id: UUID) -> dict:
    """Public entry point for `GET /api/favored-class-bonus-options` — the
    creation wizard's equivalent of `build_character_progression`'s
    `favoredClassBonusOptions`/`favoredClassBonusShortLabels`, keyed by an
    explicit base_class_id + race_id instead of an existing `Character` row,
    since creation has neither yet. Lets `ClassStep.tsx` offer the very same
    hp/skill/race-scoped-alternate picker `HitPointsStep.tsx` already uses
    at level-up, for the character's 1st-level favored-class bonus."""
    return {
        "options": _favored_class_bonus_options(db, base_class_id, race_id),
        "shortLabels": _favored_class_bonus_short_labels(db, base_class_id, race_id),
    }


def _ability_descriptions_by_choice_id(db: Session, choice_ids: list[UUID]) -> dict[UUID, str]:
    """A `BaseClassOptionChoice.id` -> its matching `BaseClassAbility`'s
    description text, via the `BaseClassAbilityGrant(option_choice_id=...)`
    link every option-group choice's description goes through (choices have
    no description column of their own, see `BaseClassOptionChoice`'s
    docstring). A choice with no matching grant is simply absent from the
    result."""
    if not choice_ids:
        return {}
    grants = db.scalars(
        select(BaseClassAbilityGrant).where(BaseClassAbilityGrant.option_choice_id.in_(choice_ids))
    ).all()
    ability_id_by_choice_id = {grant.option_choice_id: grant.ability_id for grant in grants}
    abilities = {
        ability.id: ability
        for ability in db.scalars(
            select(BaseClassAbility).where(BaseClassAbility.id.in_(ability_id_by_choice_id.values()))
        ).all()
    }
    return {
        choice_id: abilities[ability_id].description
        for choice_id, ability_id in ability_id_by_choice_id.items()
        if ability_id in abilities
    }


def _build_favored_class_bonuses(db: Session, character: Character) -> list[dict]:
    """Accumulated read-out for every race-scoped favored-class-bonus choice
    this character has ever picked (any favored class over their career,
    not just the current one) — mirrors `rules/progression.py`'s
    `max_hit_points`: `CharacterClassOption` rows are the one raw value per
    level, summed/derived here at read time, nothing pre-aggregated stored.
    "hp"/"skill" picks never appear here — they're not `BaseClassOptionChoice`
    rows at all (folded directly into `armorClass`.../HP/skill ranks
    already), so there's nothing extra to surface for them."""
    pick_counts = favored_class_bonus_pick_counts(character)
    if not pick_counts:
        return []

    choices = {
        choice.id: choice
        for choice in db.scalars(
            select(BaseClassOptionChoice).where(BaseClassOptionChoice.id.in_(pick_counts))
        ).all()
    }
    descriptions_by_choice_id = _ability_descriptions_by_choice_id(db, list(pick_counts))

    result = []
    for choice_id, count in pick_counts.items():
        choice = choices.get(choice_id)
        if choice is None:
            continue
        handler = FAVORED_CLASS_BONUS_HANDLERS.get(choice_id)
        result.append(
            {
                "key": str(choice_id),
                "name": choice.name,
                "description": descriptions_by_choice_id.get(choice_id, ""),
                "pickCount": count,
                # Absent handler (e.g. Mönch's two-effects-per-pick, Mystiker's
                # "+1 known spell") means there's no single accumulating
                # number - the description is the whole answer, see
                # `rules/favored_class_bonuses.py`'s own docstring.
                "currentBonus": handler(count) if handler is not None else None,
                "hasHandler": handler is not None,
            }
        )
    return result


def _build_concentration(
    db: Session,
    level_counts_by_root_id: dict[UUID, int],
    ability_mods: dict[str, int],
    stacked: dict[tuple[ModifierTarget, str | None], int],
) -> list[dict]:
    """PF1e's Konzentrationswurf (GRW S. 156): 1W20 + Zaubererstufe +
    Fähigkeitsmodifikator der Zauberklasse + jeder unbedingte
    `ModifierTarget.CONCENTRATION`-Bonus (e.g. Fokussierter Verstand's flat
    +2 trait bonus, `rules/traits.py`) — one `combat` entry per casting root
    class the character actually has levels in (`BaseClass.
    effective_casting_ability` set, the same field `_build_prepared_spell_grades`'s
    `casting_mod` already reads), so a multiclassed dual-caster (e.g. Magier/
    Kleriker) gets one labeled value per class instead of one conflated
    number — labels stay plain "Konzentration" for the overwhelmingly common
    single-caster-class case, only gaining a "(Klassenname)" suffix once
    there's more than one entry to tell apart. Applies to every casting
    class regardless of `spellType` (arcane-prepared/divine-prepared/
    spontaneous) — unlike `_build_prepared_spell_grades`, which only builds
    spellbook/known-spell display for prepared casters, a Konzentrationswurf
    applies identically to a spontaneous caster (Barde/Hexenmeister/
    Mystiker) too, and `casting_ability` alone already answers "is this
    class a caster at all" without needing that distinction.

    Caster level is simply that class's own `CharacterLevel` count — no
    class in this codebase's data reduces caster level itself (only spell
    slots, e.g. Kampfmagus's Kensai, `rules/classes/kampfmagus.py`), so class
    level doubles as caster level here, the same assumption
    `total_spell_slots` already makes. `stacked` (already folded/type-capped
    by `build_character_sheet`'s one shared `character_modifiers`/`stack()`
    pass, same source `saves`/`cmb` read their own targets from) is the
    *only* input for any bonus on top of that base — no separate lookup
    here, per CLAUDE.md's composition/computation split: a trait/feat with
    an unconditional bonus is a completely ordinary `HANDLERS` entry
    targeting `ModifierTarget.CONCENTRATION`, nothing about "concentration"
    as a stat needs its own special-cased pipeline.

    Doesn't fold in the *situational* Konzentration bonuses seeded as
    flavor text so far (Zäher Zauberer's defensive-cast +4, Arkane
    Konzentration's underwater +2, ...) — each only applies under one
    specific circumstance this sheet has no way to detect, the same "no
    trigger to hang a flat number on" reasoning `rules/handlers.py`'s
    `SITUATIONAL_SKILL_HANDLERS` docstring gives for Wilder Seemann — so
    they stay text-only on their own feat/trait entry rather than being
    silently baked into a number that would overstate every ordinary
    (non-defensive, non-underwater) cast. That's a genuine conditional-
    trigger problem, not a reason to bypass `HANDLERS`/`Modifier` in
    general — Fokussierter Verstand above needs none of that."""
    roots = []
    for base_class_id, class_level in level_counts_by_root_id.items():
        root = db.get(BaseClass, base_class_id)
        if root is not None and root.effective_casting_ability is not None:
            roots.append((root, class_level))
    bonus = stacked.get((ModifierTarget.CONCENTRATION, None), 0)
    return [
        {
            "key": f"concentration-{root.id}",
            "label": f"Konzentration ({root.name})" if len(roots) > 1 else "Konzentration",
            "value": _fmt(class_level + ability_mods.get(root.effective_casting_ability, 0) + bonus),
        }
        for root, class_level in roots
    ]


def _build_prepared_spell_grades(
    db: Session,
    character: Character,
    level_counts_by_root_id: dict[UUID, int],
    ability_mods: dict[str, int],
    granted_ability_ids: Counter[UUID],
    items: dict[UUID, BaseItem],
) -> tuple[list[dict], list[dict]]:
    """Real prepared-spellcasting state (roadmap slice 6) for every arcane-,
    divine-prepared, or spontaneous class the character has — replaces the
    old `_build_spell_grades` placeholder (both `used`/`prepared` hardcoded
    `False`, no persistence, no slot cap, and silently skipped divine-
    prepared classes entirely). Returns `(spellbook, spellsKnown)`:
    `spellbook` is the full candidate list per grade (arcane-prepared/
    spontaneous: the character's known spell list, `CharacterSpell`;
    divine-prepared: the class's whole spell list, `BaseClassSpell`, at
    accessible grades — no known-spell list, `requirements_v2.md` §2.2)
    with `preparedCount`/`usedCount` per spell, driving the "Zauberbuch"
    prepare UI (arcane-/divine-prepared only — see below for why
    spontaneous never renders that stepper despite carrying the same
    fields); `spellsKnown` is the same grades with `spells` filtered to
    `preparedCount > 0`, driving the "Zauber" cast bar — one query pass
    feeds both. `perDay` already reflects any archetype spell-slot
    reduction the character has granted (e.g. Kampfmagus's Kensai,
    `rules/classes/kampfmagus.py`), via `granted_ability_ids` ->
    `total_spell_slots`. `dc` (`10 + grade + casting_mod`) is attached both
    on the grade entry and on every spell in it — same value either way,
    since a grade entry never mixes classes (see below) — so the frontend
    can show it next to the grade label and again in the per-spell cast
    popup without threading class context through separately. Doesn't yet
    account for a school-specific DC feat (Zauberfokus/Mächtiger
    Zauberfokus) — `CharacterFeat.chosen_spell_school` is stored
    (`routers/characters.py`) but not yet computed into any bonus, see
    `roadmap.md`. `baseClassId`/`spellType` are attached to every grade entry
    (not just the spells in it) so the frontend's "add to spellbook" picker
    (`Spellbook.tsx`) can gate itself to arcane-prepared grades — the only
    caster type `POST .../spellbook` (`routers/characters.py`) accepts,
    since spontaneous casters only learn spells at level-up and
    divine-prepared casters already have their whole class list available.

    Spontaneous casters (Barde/Hexenmeister/Mystiker) have no preparation
    step at all in PF1e RAW — every known spell of an accessible grade is
    always "ready," and what's actually limited per day is a pool of slots
    shared across the whole grade, not any one spell. This function models
    that by giving every known spontaneous spell a constant `preparedCount:
    1` (never a player action, never persisted — this is what "declare
    every spell prepared" means here) and computing `usedCount` fresh on
    every call from `CharacterSpellSlotUsage` via
    `remaining_spontaneous_slots_by_grade`/`find_open_spontaneous_grade`
    (`rules/spells.py`): free (`0`) as long as this spell's own grade *or
    any higher one* still has an unspent slot today (PF1e's universal
    "a higher slot can cast a lower-grade spell" rule), exhausted (`1`)
    only once every grade from here up is spent. Because nothing per-spell
    is ever stored, there's no reset step anywhere when a slot frees back
    up (there's nothing to reset) — the frontend's cast bar just re-renders
    from whatever this returns. Grade 0 is always free, same "cantrips are
    never expended" rule `cast_spell` already enforces for prepared
    casters.

    Locked (not-yet-accessible) grades are still included in `spellbook`
    (`locked: True`, `availableAtLevel` the earliest future level a
    `base_class_spells_known` row exists for that grade) so the prepare UI
    can show what's coming, same shape the mock fixtures always used.

    Every spell entry now carries its own `grade` (`BaseClassSpell.grade`)
    separately from the grade row it's shown in — for an arcane-/divine-
    prepared spell prepared into a higher-than-own-grade slot (roadmap
    "Zauber in einem höheren Slot vorbereiten" concept, `prepare_spell`'s
    `slot_grade`), those two differ: the entry appears a second time, in
    the *slot*'s grade row (that's whose `perDay` cap it counts against),
    but keeps its own real `grade` for `dc` and any other spell-intrinsic
    computation — never the slot grade, which changes nothing about the
    spell itself.

    Doesn't merge across multiple simultaneously-prepared-caster classes on
    the same character (a real but rare multiclass shape, e.g. Magier/
    Kleriker) — each class's grades are appended independently, so two
    classes sharing a grade number produce two separate entries rather than
    one merged/conflicting `perDay`. Good enough for every single-
    prepared-caster character this app has seeded so far; revisit if a real
    dual-prepared-caster character needs it.

    `items` is the same `BaseItem`-by-id map `_gear_lookup` already built for
    the caller (armor/weapon lookups) — reused here, not re-queried, to
    resolve `pearlsAvailable`/`pearlsTotal` per grade: the sum of
    `CharacterGear.uses_remaining_today`/`BaseItem.uses_per_day` across every
    owned Perle-der-Macht-family item (`BaseItem.restores_spell_grade`)
    matching that grade. Plain data sum, no `HANDLERS` dispatch needed (see
    `BaseItem.restores_spell_grade`'s docstring) — attached only when the
    character owns at least one such item for that grade, so every other
    grade's dict stays exactly as before. Drives both the "Zauber"
    cast-bar's per-grade pearl counter and, per spell chip, whether an
    already-cast copy can be tapped again to restore it (`SheetTabs.tsx`)."""
    spellbook: list[dict] = []
    pearls_by_grade: dict[int, tuple[int, int]] = {}
    for gear_row in character.gear:
        item = items.get(gear_row.item_id)
        if item is None or item.restores_spell_grade is None:
            continue
        available, total = pearls_by_grade.get(item.restores_spell_grade, (0, 0))
        pearls_by_grade[item.restores_spell_grade] = (
            available + (gear_row.uses_remaining_today or 0),
            total + (item.uses_per_day or 0) * gear_row.quantity,
        )

    for base_class_id, class_level in level_counts_by_root_id.items():
        root = db.get(BaseClass, base_class_id)
        if root is None:
            continue
        class_def = _class_def(root.name) or {}
        spell_type = class_def.get("spellType")
        if spell_type not in ("arcane-prepared", "divine-prepared", "spontaneous"):
            continue

        # `effective_spell_list_class_id`, not `root.id`: a class whose spell
        # *selection* is drawn from another class's list wholesale (Mystiker
        # -> Kleriker, see that property's docstring) owns zero
        # `BaseClassSpell` rows of its own for "which spells exist to pick
        # from" purposes — matches how creation/level-up spell validation
        # already resolves grade (`routers/characters.py`) and how
        # `/api/spells-by-class` groups its picker.
        #
        # `root.id`'s own rows are merged in too (own-class rows winning on
        # a hypothetical id collision) purely to resolve *this* character's
        # already-granted spells' grade — Mystiker's Heimgesucht curse
        # grants four genuinely foreign spells (Magierhand/Geisterhaftes
        # Geräusch/Telekinese/Schwerkraft umkehren) that aren't on Kleriker's
        # list at all (`base_class.py`'s `spell_list_source_id` docstring).
        # Without this, `grade_by_spell_id.get(spell_id, 0)` below would
        # silently default every one of them to grade 0.
        class_spell_rows = list(
            db.scalars(
                select(BaseClassSpell).where(BaseClassSpell.base_class_id == root.effective_spell_list_class_id)
            ).all()
        )
        if root.spell_list_source_id is not None:
            class_spell_rows += db.scalars(select(BaseClassSpell).where(BaseClassSpell.base_class_id == root.id)).all()
        grade_by_spell_id = {row.spell_id: row.grade for row in class_spell_rows}
        # A grant that fixes its own grade (the Göttlicher Jäger's domain
        # spells, mostly off the Jäger's list) wins over the list's grade.
        chosen_choice_ids = {
            option.choice_id
            for option in character.class_options
            if option.base_class_id == root.id and option.choice_id is not None
        }
        grade_by_spell_id.update(granted_spell_grades(db, root.id, chosen_choice_ids))
        all_grades = sorted({row.grade for row in class_spell_rows})
        accessible_grades = known_grades(db, root.id, class_level)
        casting_mod = ability_mods.get(root.effective_casting_ability or "", 0)

        if spell_type in ("arcane-prepared", "spontaneous"):
            candidate_ids = character.spell_ids.get(str(root.id), [])
        else:
            candidate_ids = [row.spell_id for row in class_spell_rows if row.grade in accessible_grades]
        spells_by_id = {
            spell.id: spell for spell in db.scalars(select(BaseSpell).where(BaseSpell.id.in_(candidate_ids))).all()
        }
        if spell_type == "spontaneous":
            # No preparation step for this caster type at all — every known
            # spell of an accessible grade counts as permanently "prepared"
            # (see this function's own docstring); what's actually
            # slot-limited is the shared per-grade pool below, not any
            # individual spell.
            remaining_by_grade = remaining_spontaneous_slots_by_grade(
                db, character, root.id, class_level, casting_mod, granted_ability_ids
            )
        else:
            # A spell can now have more than one row here — `prepare_spell` allows preparing into
            # a slot of a *higher* grade than the spell's own (roadmap "Zauber in einem höheren
            # Slot vorbereiten" concept), each such choice its own `CharacterSpellPreparation` row
            # (unique per `slot_grade`, see that model's docstring) — hence grouping into a list
            # per spell rather than assuming exactly one row.
            prep_rows_by_spell_id: dict[UUID, list[CharacterSpellPreparation]] = defaultdict(list)
            for row in character.spell_preparations:
                if row.base_class_id == root.id:
                    prep_rows_by_spell_id[row.spell_id].append(row)
            remaining_by_grade = {}
        components_by_spell_id = (
            {
                row.spell_id: row
                for row in db.scalars(
                    select(BaseSpellComponent).where(
                        BaseSpellComponent.spell_id.in_(candidate_ids),
                        BaseSpellComponent.tradition == root.effective_spell_tradition,
                    )
                ).all()
            }
            if candidate_ids
            else {}
        )

        def _spell_entry(spell: BaseSpell, grade: int, prepared_count: int, used_count: int) -> dict:
            # `grade` here is always the spell's *own* grade (`BaseClassSpell.grade`), never the
            # slot-grade row this entry ends up displayed under — a spell borrowed into a higher
            # slot still has its own real grade and save DC, PF1e RAW doesn't change either just
            # because of which slot pool held it.
            return {
                "key": str(spell.id),
                "name": spell.name,
                "baseClassId": str(root.id),
                "grade": grade,
                "preparedCount": prepared_count,
                "usedCount": used_count,
                "description": spell.description,
                "components": _spell_components_payload(components_by_spell_id.get(spell.id)),
                "school": spell.school,
                "castingTime": spell.casting_time,
                "range": spell.range,
                "target": spell.target_or_area,
                "duration": spell.duration,
                "savingThrow": spell.saving_throw,
                "spellResistance": spell.spell_resistance,
                "dc": 10 + grade + casting_mod,
            }

        by_grade: dict[int, list[dict]] = defaultdict(list)
        for spell_id in candidate_ids:
            spell = spells_by_id.get(spell_id)
            if spell is None:
                continue
            grade = grade_by_spell_id.get(spell_id, 0)
            if spell_type == "spontaneous":
                # `usedCount` is derived fresh from the shared grade pool on
                # every read, never stored per spell — see
                # `CharacterSpellSlotUsage`'s docstring for why that means
                # no explicit "reset" step is ever needed here.
                prepared_count = 1
                used_count = 0 if grade == 0 or find_open_spontaneous_grade(remaining_by_grade, grade) is not None else 1
                by_grade[grade].append(_spell_entry(spell, grade, prepared_count, used_count))
                continue

            # Arcane-/divine-prepared: the "natural" row (`slot_grade == grade`, this spell's own
            # slot) always shows in its own grade's row, prepared or not (0/0 if never prepared) —
            # same as before this feature existed. Any *other* row for this spell (a higher
            # `slot_grade` it's been borrow-prepared into) becomes a second, separate entry in
            # that higher grade's row instead — same spell/key, its own prepared/used count.
            rows = prep_rows_by_spell_id.get(spell_id, [])
            natural_row = next((r for r in rows if r.slot_grade == grade), None)
            by_grade[grade].append(
                _spell_entry(
                    spell,
                    grade,
                    natural_row.prepared_count if natural_row else 0,
                    natural_row.used_count if natural_row else 0,
                )
            )
            for row in rows:
                if row.slot_grade == grade:
                    continue
                by_grade[row.slot_grade].append(_spell_entry(spell, grade, row.prepared_count, row.used_count))

        unlock_level_by_grade: dict[int, int] = {}
        for row in db.scalars(
            select(BaseClassSpellsKnown).where(
                BaseClassSpellsKnown.base_class_id == root.id, BaseClassSpellsKnown.grade.in_(all_grades)
            )
        ).all():
            current = unlock_level_by_grade.get(row.grade)
            if current is None or row.level < current:
                unlock_level_by_grade[row.grade] = row.level

        # Highest grade currently *accessible* (not the class's theoretical
        # max) — any ability-modifier bonus spell for a higher, still-locked
        # grade folds down into this one instead of being discarded (house
        # rule, `rules/spells.py`'s `folded_bonus_spells`).
        max_accessible_grade = max((g for g in accessible_grades if g >= 1), default=None)
        for grade in all_grades:
            locked = grade not in accessible_grades
            spells = sorted(by_grade.get(grade, []), key=lambda s: s["name"])
            grade_entry: dict = {
                "grade": grade,
                "locked": locked,
                "spells": spells,
                "baseClassId": str(root.id),
                "spellType": spell_type,
            }
            if locked:
                grade_entry["availableAtLevel"] = unlock_level_by_grade.get(grade)
            else:
                grade_entry["dc"] = 10 + grade + casting_mod
                grade_entry["perDay"] = total_spell_slots(
                    db,
                    root.id,
                    class_level,
                    grade,
                    casting_mod,
                    granted_ability_ids,
                    fold_higher_grades_into_this_one=(grade == max_accessible_grade),
                )
                if grade in pearls_by_grade:
                    grade_entry["pearlsAvailable"], grade_entry["pearlsTotal"] = pearls_by_grade[grade]
                if spell_type == "spontaneous" and grade >= 1:
                    # Real shared-pool countdown for a spontaneous caster
                    # (Barde/Hexenmeister/Mystiker) — per-spell usedCount is
                    # only a binary "does *any* grade have room" flag (see
                    # this function's own docstring), so without this the
                    # cast bar has no way to show today's actual remaining
                    # count and every known spell looks equally "available"
                    # right up until the whole pool is spent at once.
                    grade_entry["slotsAvailable"] = remaining_by_grade.get(grade, 0)
            spellbook.append(grade_entry)

    spellbook.sort(key=lambda g: g["grade"])
    spells_known = []
    for grade_entry in spellbook:
        if grade_entry["locked"]:
            continue
        prepared_spells = [s for s in grade_entry["spells"] if s["preparedCount"] > 0]
        if prepared_spells:
            spells_known.append({**grade_entry, "spells": prepared_spells})
    return spellbook, spells_known


def _spell_components_payload(component: BaseSpellComponent | None) -> dict | None:
    """Structured component flags for the cast-confirmation popup — the
    frontend turns them into the language-specific abbreviation string
    ("V, G, M (...)" vs. "V, S, M (...)", "GF" vs. "DF"; see
    `frontend/src/lib/spellComponents.ts`), so the label choice never needs a
    backend round-trip when the user flips the language dropdown. `None` (no
    `BaseSpellComponent` row for this spell/tradition — not every PRD spell
    page restates its own component line) lets the popup render an explicit
    "—", so it can't be mistaken for "no components" vs. "not seeded".
    `descriptive text` fields stay German until content translation exists."""
    if component is None:
        return None
    # `scripts/build_spell_components_seed.py` stores a plain Göttlicher
    # Fokus as `focus_description == "Göttlicher Fokus"`; expose that as its
    # own flag instead of a misleading "F (...)".
    divine_focus = component.focus and component.focus_description == "Göttlicher Fokus"
    return {
        "verbal": component.verbal,
        "somatic": component.somatic,
        "material": component.material,
        "materialDescription": component.material_description,
        "focus": component.focus and not divine_focus,
        "focusDescription": None if divine_focus else component.focus_description,
        "divineFocus": divine_focus,
    }


def _build_activatable_spells(db: Session, context: CharacterContext, ability_ids: set[UUID]) -> list[dict]:
    """Spells a race or class ability grants at will
    (`rules/handlers.py`'s `SPELL_LIKE_ABILITY_HANDLERS`, e.g. Elf's
    Lichtbringer, gated on INT >= 10, or Luftüberlegenheit's Federfall/
    Schweben/Fliegen), flagged `is_persistent_effect` — the
    subset a player can freely activate as a tracked `CharacterEffect` via
    `POST .../effects` with no slot/preparation cost, since a spell-like
    ability isn't cast from a spellbook/known-spell list at all and has
    nothing to spend.

    Deliberately does *not* also include the character's own known/prepared
    spells (2026-09-05, dropped a prior version of this docstring's own
    inclusion) — those already have a proper cast action, `POST
    .../spells/{id}/cast` (`routers/characters.py`'s `cast_spell`), which as
    of the same date also creates this same `CharacterEffect` row on a
    successful cast. Listing them here too used to offer a second,
    disconnected activation path with no slot cost at all — exactly the
    "activating via Verfügbare Optionen doesn't spend a daily slot, casting
    from the spell list doesn't apply the effect" confusion two entirely
    separate code paths caused. See `_build_external_spells` for the
    still-legitimate non-ownership-gated counterpart (someone *else's*
    caster targeting this character spends a slot on their own sheet, not
    this one's).

    A granted spell-like ability is at-will by nature — no `DAILY_LIMITS`
    entry exists for this shape, and the activation endpoint enforces no
    daily cap for any spell — so it needs no remaining-today bookkeeping the
    way a class ability's own activatable list does.

    `durationRoundsPerLevel` (`BaseSpell.duration_rounds_per_level`, e.g.
    Magierrüstung's 600) lets the activation popup recompute the duration
    field live as the player types a caster level, for a spell whose PRD
    duration is "X/Stufe" rather than a flat constant
    (`BaseClassAbility.default_duration_rounds`'s own docstring explains why
    those two need separate fields)."""
    all_spell_ids: set[UUID] = set()
    for ability_id in ability_ids:
        handler = SPELL_LIKE_ABILITY_HANDLERS.get(ability_id)
        if handler is not None:
            all_spell_ids |= handler(context)
    if not all_spell_ids:
        return []
    spells = db.scalars(
        select(BaseSpell).where(BaseSpell.id.in_(all_spell_ids), BaseSpell.is_persistent_effect.is_(True))
    ).all()
    return [
        {"key": str(spell.id), "name": spell.name, "durationRoundsPerLevel": spell.duration_rounds_per_level}
        for spell in spells
    ]


def _build_activatable_feats(db: Session, character: Character) -> list[dict]:
    """Known feats flagged `is_persistent_effect` (2026-08-16, same idea as
    `_build_activatable_spells`/`_build_activatable_class_abilities`) — the
    subset a player can activate as a tracked `CharacterEffect` via
    `POST .../effects` (e.g. Heftiger Angriff). `defaultDurationRounds`
    pre-fills the frontend's activation-form duration field from
    `BaseFeat.default_duration_rounds`, same role `ConditionCatalogEntry`'s
    own default fields play for conditions/poisons/diseases — the player can
    still override it."""
    feat_ids = set(character.feat_ids)
    if not feat_ids:
        return []
    feats = db.scalars(
        select(BaseFeat).where(BaseFeat.id.in_(feat_ids), BaseFeat.is_persistent_effect.is_(True))
    ).all()
    return [
        {"key": str(feat.id), "name": feat.name, "defaultDurationRounds": feat.default_duration_rounds}
        for feat in feats
    ]


def _activatable_class_abilities(
    db: Session, character: Character, context: CharacterContext, granted_ability_ids: Counter[UUID]
) -> list[BaseClassAbility]:
    """Granted, persistent-effect, self/both-scope class abilities — the
    shared base of the Effekte picker and the Aktionen panel. A
    `COMPANION_EFFECT_IDS` ability (the Jäger's "Tieraspekt (Tiergefährte)")
    only while this character has a companion."""
    if not granted_ability_ids:
        return []
    abilities = db.scalars(
        select(BaseClassAbility).where(
            BaseClassAbility.id.in_(list(granted_ability_ids)),
            BaseClassAbility.is_persistent_effect.is_(True),
            BaseClassAbility.activation_scope.in_(["self", "both"]),
        )
    ).all()
    if any(a.id in COMPANION_EFFECT_IDS for a in abilities) and not has_companion(db, character):
        abilities = [a for a in abilities if a.id not in COMPANION_EFFECT_IDS]
    return list(abilities)


def _effect_options(db: Session, ability_ids: list[UUID], context: CharacterContext) -> dict[UUID, dict]:
    """`options`/`optionLimit` for each of `ability_ids` whose effect is
    "pick N of these" (`BaseClassAbilityEffectOption`, the Jäger's
    Tieraspekt) — what the activation modal's picker shows. An option's
    display name drops its family prefix ("Tieraspekt: Bär" → "Bär")."""
    rows = db.execute(
        select(BaseClassAbilityEffectOption.parent_ability_id, BaseClassAbility)
        .join(BaseClassAbility, BaseClassAbility.id == BaseClassAbilityEffectOption.option_ability_id)
        .where(BaseClassAbilityEffectOption.parent_ability_id.in_(ability_ids))
    ).all()
    options: dict[UUID, list[BaseClassAbility]] = {}
    for parent_id, option in rows:
        options.setdefault(parent_id, []).append(option)
    return {
        parent_id: {
            "options": [
                {
                    "key": str(option.id),
                    "name": option.name.split(": ", 1)[-1],
                    "description": option.description,
                    "hasHandler": has_mechanical_effect(option.id),
                    "partialNote": partial_effect_note(option.id),
                }
                for option in sorted(parent_options, key=lambda o: o.name)
            ],
            "optionLimit": EFFECT_OPTION_LIMITS.get(parent_id, lambda _context: 1)(context),
        }
        for parent_id, parent_options in options.items()
    }


def _build_activatable_class_abilities(
    db: Session, character: Character, context: CharacterContext, granted_ability_ids: Counter[UUID]
) -> list[dict]:
    """Granted class abilities flagged `is_persistent_effect` — same idea as
    `_build_activatable_spells`, kept separate from `classFeatures` (display
    only) for the same reason. Filtered to `activation_scope` `"self"`/`"both"`
    (`BaseClassAbility`'s docstring) — an `"external"`-only ability like
    Barde's Lied des Erfolgs explicitly can't target its own owner, so it has
    no business in this character's own activation list even though they
    have it granted; see `_build_external_class_abilities` for that half.

    For an ability registered in `rules/handlers.py`'s `DAILY_LIMITS` (e.g.
    Kampfrausch), `description` carries the remaining-today count
    (`rules/daily_limits.py`'s `remaining_today`) — reuses
    `AvailableEntry.description`, already rendered as a tooltip in
    `RealEffectsPanel.tsx`, rather than adding a dedicated field for what's
    still only ever one ability. `options`/`optionLimit` — `_effect_options`."""
    abilities = _activatable_class_abilities(db, character, context, granted_ability_ids)
    options = _effect_options(db, [a.id for a in abilities], context)
    results = []
    for ability in abilities:
        remaining = remaining_today(db, character, context, ability.id)
        description = None
        if remaining is not None:
            total = DAILY_LIMITS[ability.id](context)
            unit = DAILY_LIMIT_UNIT_LABEL.get(ability.id, "Runden")
            description = f"{max(0, remaining)} von {total} {unit} heute übrig"
        results.append(
            {
                "key": str(ability.id),
                "name": ability.name,
                "description": description,
                "defaultDurationRounds": ability.default_duration_rounds,
                "formChoices": form_choices(db, context, ability.id),
                **options.get(ability.id, {}),
            }
        )
    return results


def _feature_summary(ability_id: UUID, context: CharacterContext) -> str | None:
    """The same computed read-out `_build_class_features` shows on the
    feature (`FEATURE_SUMMARY_HANDLERS`, e.g. Blendender Blitz's "1W6+3
    Elektrizität ..."), repeated on the ability's action card, where it's
    needed at the table."""
    handler = FEATURE_SUMMARY_HANDLERS.get(ability_id)
    return handler(context) if handler is not None else None


def _build_actions(
    db: Session, character: Character, granted_ability_ids: Counter[UUID], gear: list[dict], context: CharacterContext
) -> list[dict]:
    """Aktionen panel (roadmap slice 6, thin cut) — only the subset of
    already-activatable data this character has: persistent-effect class
    abilities granted (self/both scope only — `externalClassAbilities`
    represents what *other* characters can receive from this one, not this
    character's own action), persistent-effect feats (2026-08-16, e.g.
    Heftiger Angriff), discrete once-a-day class abilities/feats with no
    duration to track (2026-08-20, e.g. Erneuerte Lebenskraft — see below),
    and activatable gear. No action-cost data exists anywhere in the
    schema, so `tag` is always `None` rather than a guessed value; no
    usable-now/legality filtering either (a thick-pass follow-up) — every
    activatable-flagged entry is listed, with remaining charges/uses folded
    honestly into its description text instead of hidden.

    Deliberately excludes the character's own known/prepared spells
    (2026-09-27, Schild des Glaubens) — same reasoning
    `_build_activatable_spells`'s own docstring already gives for dropping
    them there (2026-09-05): a known spell already has a proper, slot-
    consuming cast action (`POST .../spells/{id}/cast`, `cast_spell`),
    which resolves the correct granting class's own caster level itself and
    creates this same `CharacterEffect` row on a successful cast. Offering
    it a second time here, as a generic `sourceType: "spell"` card feeding
    straight into `POST .../effects`, silently reintroduced exactly the bug
    that fix closed elsewhere: no spell slot gets consumed, and the
    `ActivateEffectModal`'s "Stufe" field has no per-class caster level to
    pre-fill from, so it fell back to the character's *total* level across
    every class — wrong for any multiclassed spellcaster (a Mystiker/Mönch
    character's Mystiker spells should scale off her Mystiker levels alone,
    not Mystiker+Mönch combined).

    `sourceType`/`sourceId` (and, for gear, `gearActionKind`) let the
    frontend route a click without re-deriving what an entry is: class_ability/
    feat entries feed the same `POST .../effects` activation flow the
    Effekte panel's own picker already uses (same `sourceType`/`sourceId`
    shape as `EffectActivate`; a feat entry's `defaultDurationRounds`
    additionally pre-fills that flow's duration field, same as
    `_build_activatable_feats`); gear entries route to `PATCH .../gear/{id}/use`
    or `/toggle` depending on `gearActionKind`, decided once here rather than
    re-derived per click — `"use"` whenever the item has any consumable
    uses/charges (even if it's also toggleable, e.g. a wand), `"toggle"` only
    for a pure on/off item."""
    actions: list[dict] = []

    if granted_ability_ids:
        abilities = _activatable_class_abilities(db, character, context, granted_ability_ids)
        # `requires_active_ability_id` (e.g. a Kampfrauschkraft only usable while
        # Kampfrausch is active) hides the action entirely rather than showing it
        # disabled — same reasoning as the daily-limited block below.
        abilities = [
            a for a in abilities if a.requires_active_ability_id is None or context.has_active(a.requires_active_ability_id)
        ]
        options = _effect_options(db, [a.id for a in abilities], context)
        for ability in abilities:
            # `dailyLimitRemaining`/`dailyLimitTotal` (not `usesRemainingToday`/`usesPerDay`
            # below — that pair also tells `CharacterSheetPage.tsx`'s `handleActionClick` to
            # route the click through the simple "/use" endpoint instead of opening the full
            # activation modal, which would be wrong here: an ability in *this* block still
            # needs the modal to set a duration/target item, e.g. Kampfrausch, Arkaner Vorrat).
            # Same numbers `_build_active_effects`/`_build_activatable_class_abilities` already
            # expose for this ability, just also surfaced on its Aktionen-panel card.
            remaining = remaining_today(db, character, context, ability.id)
            actions.append(
                {
                    "id": f"ability-{ability.id}",
                    "icon": "⚔️",
                    "name": ability.name,
                    "tag": None,
                    "description": ability.description,
                    "sourceType": "class_ability",
                    "sourceId": str(ability.id),
                    "defaultDurationRounds": ability.default_duration_rounds,
                    "dailyLimitRemaining": max(0, remaining) if remaining is not None else None,
                    "dailyLimitTotal": DAILY_LIMITS[ability.id](context) if remaining is not None else None,
                    "summary": _feature_summary(ability.id, context),
                    "formChoices": form_choices(db, context, ability.id),
                    **options.get(ability.id, {}),
                }
            )

    feat_ids = set(character.feat_ids)
    if feat_ids:
        feats = db.scalars(
            select(BaseFeat).where(BaseFeat.id.in_(feat_ids), BaseFeat.is_persistent_effect.is_(True))
        ).all()
        actions += [
            {
                "id": f"feat-{feat.id}",
                "icon": "🎯",
                "name": feat.name,
                "tag": None,
                "description": feat.description,
                "sourceType": "feat",
                "sourceId": str(feat.id),
                "defaultDurationRounds": feat.default_duration_rounds,
            }
            for feat in feats
        ]

    # Discrete once-a-day class abilities with no duration to track as a `CharacterEffect`
    # (`ERNEUERTE_LEBENSKRAFT_ABILITY_ID`'s docstring) — a granted ability id registered in
    # `DAILY_LIMITS` but *not* flagged `is_persistent_effect` (that flag already covers Kampfrausch
    # above). `usesRemainingToday`/`usesPerDay` mirror the gear loop's own fields below so the
    # frontend can disable the card the same way once the daily use is spent, resetting with
    # everything else in `DAILY_LIMITS` on the next `advance-time`/`rest` call.
    daily_limited_granted_ids = [ability_id for ability_id in granted_ability_ids if ability_id in DAILY_LIMITS]
    if daily_limited_granted_ids:
        instant_abilities = db.scalars(
            select(BaseClassAbility).where(
                BaseClassAbility.id.in_(daily_limited_granted_ids),
                BaseClassAbility.is_persistent_effect.is_(False),
            )
        ).all()
        # Same `requires_active_ability_id` gate as the persistent-effect block above —
        # e.g. Erneuerte Lebenskraft only appears while Kampfrausch is active.
        instant_abilities = [
            a
            for a in instant_abilities
            if a.requires_active_ability_id is None or context.has_active(a.requires_active_ability_id)
        ]
        actions += [
            {
                "id": f"ability-use-{ability.id}",
                "icon": "⚔️",
                "name": ability.name,
                "tag": None,
                "description": ability.description,
                "sourceType": "class_ability",
                "sourceId": str(ability.id),
                # Counted in uses of *this* ability, so one costing several
                # points of a shared pool (`POOL_COST_AT_ACTIVATION`, e.g. the
                # Paladin's Positive Energie fokussieren = 2 Handauflegen)
                # shows how often it can still be used, and its card disables
                # once fewer points than one use costs are left.
                "usesRemainingToday": max(0, remaining_today(db, character, context, ability.id) or 0)
                // POOL_COST_AT_ACTIVATION.get(ability.id, 1),
                "usesPerDay": DAILY_LIMITS[ability.id](context) // POOL_COST_AT_ACTIVATION.get(ability.id, 1),
                # Same idea as `_build_prepared_spell_grades`'s own `dc`
                # (`10 + grade + casting_mod`) — computed only for an
                # ability actually registered in `SAVE_DC_HANDLERS`
                # (`rules/handlers.py`'s own docstring); `None` for every
                # other daily-limited ability rather than a guessed value.
                "dc": SAVE_DC_HANDLERS[ability.id](context) if ability.id in SAVE_DC_HANDLERS else None,
                "summary": _feature_summary(ability.id, context),
            }
            for ability in instant_abilities
        ]

    # Same shape as the discrete once-a-day class-ability block just above,
    # for a feat registered in `DAILY_LIMITS` instead (2026-09-27,
    # Betäubender Schlag — a character with an actual `CharacterFeat` pick;
    # a monk's own no-pick grant surfaces through the class-ability block
    # above instead, keyed by its own wrapper ability id, `rules/classes/
    # moench.py`'s own `DAILY_LIMITS` entry). `PATCH .../class-abilities/
    # {id}/use` (`routers/characters.py`'s `use_class_ability`) accepts a
    # feat id here too, keyed off the same globally-unique-id guarantee
    # every other merged registry in this app relies on.
    daily_limited_feat_ids = [feat_id for feat_id in feat_ids if feat_id in DAILY_LIMITS]
    if daily_limited_feat_ids:
        instant_feats = db.scalars(
            select(BaseFeat).where(
                BaseFeat.id.in_(daily_limited_feat_ids),
                BaseFeat.is_persistent_effect.is_(False),
            )
        ).all()
        actions += [
            {
                "id": f"feat-use-{feat.id}",
                "icon": "🎯",
                "name": feat.name,
                "tag": None,
                "description": feat.description,
                "sourceType": "feat",
                "sourceId": str(feat.id),
                "usesRemainingToday": max(
                    0, remaining_today(db, character, context, feat.id, source_type="feat") or 0
                ),
                "usesPerDay": DAILY_LIMITS[feat.id](context),
                "dc": SAVE_DC_HANDLERS[feat.id](context) if feat.id in SAVE_DC_HANDLERS else None,
            }
            for feat in instant_feats
        ]

    for entry in gear:
        if entry.get("activation") != "activatable":
            continue
        description = entry["name"]
        if "usesRemainingToday" in entry:
            description += f" ({entry['usesRemainingToday']}/{entry['usesPerDay']} Anwendungen heute übrig)"
        if "chargesRemaining" in entry:
            description += f" ({entry['chargesRemaining']}/{entry['maxCharges']} Ladungen übrig)"
        # An item can have both consumable uses/charges and be toggleable at once (a wand: charges +
        # activation="activatable") — "use" wins in that case, since consuming a charge is the
        # dominant real intent; no seeded item needs a separate toggle affordance alongside it today.
        gear_action_kind = "use" if ("usesRemainingToday" in entry or "chargesRemaining" in entry) else "toggle"
        actions.append(
            {
                "id": f"gear-{entry['id']}",
                "icon": "🎒",
                "name": entry["name"],
                "tag": None,
                "description": description,
                "sourceType": "gear",
                "sourceId": entry["id"],
                "gearActionKind": gear_action_kind,
                # Guaranteed present: `_build_gear` sets it whenever `activation == "activatable"`,
                # the same condition already filtered on above. Surfaced so a toggle click has some
                # visible confirmation on the card itself — toggling doesn't create a `CharacterEffect`
                # row (gear active-state is deliberately its own thing, not routed through the
                # Effects system), so "Aktive Effekte" is the wrong place to look for it.
                "isActive": entry["isActive"],
            }
        )

    return actions


def _build_external_class_abilities(db: Session) -> list[dict]:
    """The catalog-wide counterpart to `_build_activatable_class_abilities`:
    persistent-effect class abilities whose `activation_scope` is
    `"external"`/`"both"` (`BaseClassAbility`'s docstring) — effects a
    character can receive from someone *else's* ability (Barde's Lied des
    Mutes on an ally who has no Barde levels at all). Not gated by this
    character's own granted abilities, same reasoning `conditionsCatalog` is
    offered to every character regardless of what they know."""
    abilities = db.scalars(
        select(BaseClassAbility).where(
            BaseClassAbility.is_persistent_effect.is_(True),
            BaseClassAbility.activation_scope.in_(["external", "both"]),
        )
    ).all()
    return [{"key": str(ability.id), "name": ability.name} for ability in abilities]


def _build_external_spells(db: Session) -> list[dict]:
    """The spell counterpart to `_build_external_class_abilities`: persistent-
    effect spells whose `range` isn't `"Persönlich"` — a touch/close/medium/
    long-range spell (e.g. Magierrüstung, "Berührung") can be cast on a
    character by *someone else's* caster, not only by the character
    themselves, so it's offered to every character regardless of whether
    they personally know it (same reasoning `conditionsCatalog` and
    `_build_external_class_abilities` already use). `range` "Persönlich"
    (self-only by definition, e.g. a Barde's own bardic performance-shaped
    spells) or unset/unparsed `range` data stays excluded here — a self-only
    persistent-effect spell has no business being cast *on* someone else in
    the first place; the character's own casting of it (via `POST
    .../spells/{id}/cast`, `routers/characters.py`'s `cast_spell`) is what
    creates its `CharacterEffect` instead, not any "activatable" list."""
    spells = db.scalars(
        select(BaseSpell).where(
            BaseSpell.is_persistent_effect.is_(True),
            BaseSpell.range.is_not(None),
            BaseSpell.range != "Persönlich",
        )
    ).all()
    return [
        {"key": str(spell.id), "name": spell.name, "durationRoundsPerLevel": spell.duration_rounds_per_level}
        for spell in spells
    ]


def _build_active_effects(db: Session, character: Character, context: CharacterContext) -> list[dict]:
    """This character's active `CharacterEffect` rows (roadmap slice 5),
    resolved against whichever catalog `source_type` points at for a display
    name. Real backend-driven data — distinct from the older mock
    `effectsActive`/`/api/effects` seal system (icon/amount/variant) that
    predates this slice and still exists for the frontend's fixture
    characters; this key intentionally differs (`activeEffects`) so the two
    don't collide.

    `dailyLimitRemaining`/`dailyLimitTotal` (2026-08-12) are the one thing
    here not read straight off the `CharacterEffect` row — a `DAILY_LIMITS`
    ability (e.g. Kampfrausch) deliberately leaves `duration_remaining`
    unset (its pool lives in `CharacterAbilityUsage`, not the effect row, see
    `rules/classes/barbarian.py`), so without this the frontend's active-
    effect seal would show a bare "bis Entfernen" while raging instead of
    how many rounds are actually left today."""
    if not character.effects:
        return []

    ids_by_source: dict[str, set[UUID]] = {"condition": set(), "spell": set(), "class_ability": set(), "feat": set()}
    for effect in character.effects:
        if effect.source_type != "custom":  # carries its own data, no catalog row
            ids_by_source[effect.source_type].add(effect.source_id)

    catalogs: dict[str, dict[UUID, object]] = {
        "condition": {
            row.id: row
            for row in db.scalars(select(BaseCondition).where(BaseCondition.id.in_(ids_by_source["condition"]))).all()
        }
        if ids_by_source["condition"]
        else {},
        "spell": (
            {row.id: row for row in db.scalars(select(BaseSpell).where(BaseSpell.id.in_(ids_by_source["spell"]))).all()}
            if ids_by_source["spell"]
            else {}
        ),
        "class_ability": (
            {
                row.id: row
                for row in db.scalars(
                    select(BaseClassAbility).where(BaseClassAbility.id.in_(ids_by_source["class_ability"]))
                ).all()
            }
            if ids_by_source["class_ability"]
            else {}
        ),
        "feat": (
            {row.id: row for row in db.scalars(select(BaseFeat).where(BaseFeat.id.in_(ids_by_source["feat"]))).all()}
            if ids_by_source["feat"]
            else {}
        ),
    }

    result = []
    for effect in character.effects:
        is_custom = effect.source_type == "custom"
        source = None if is_custom else catalogs[effect.source_type].get(effect.source_id)
        if source is None and not is_custom:
            continue
        source_name = effect.custom_name if is_custom else source.name
        remaining = remaining_today(db, character, context, effect.source_id)
        # A "pick N" effect names its picks ("Tieraspekt: Bär, Falke"), a
        # form its creature ("Tiergestalt (Wilder Jäger): Leopard").
        option_names = [option.option.name.split(": ", 1)[-1] for option in effect.options]
        if effect.creature is not None:
            option_names.append(effect.creature.name)
        result.append(
            {
                "id": str(effect.id),
                "sourceType": effect.source_type,
                "sourceId": str(effect.source_id),
                "name": f"{source_name}: {', '.join(option_names)}" if option_names else source_name,
                "optionIds": [str(option_id) for option_id in effect.option_ids],
                # Only conditions (and custom afflictions) carry a type
                # ("condition"/"poison"/"disease") — spells/class
                # abilities have no equivalent subcategory, so this is the one field on this
                # dict that's frequently null. Lets the frontend pick a per-type icon without
                # a second round trip to the conditions catalog.
                "conditionType": (
                    effect.custom_type if is_custom else source.type if effect.source_type == "condition" else None
                ),
                "affliction": (
                    {
                        "saveType": effect.save_type,
                        "saveDc": effect.save_dc,
                        "ability": effect.damage_ability,
                        "damageKind": effect.damage_kind,
                        "damageDice": effect.damage_dice,
                        "savesRemaining": effect.saves_remaining,
                    }
                    if is_custom
                    else None
                ),
                "level": effect.level,
                "targetItemId": str(effect.target_item_id) if effect.target_item_id else None,
                "incubationRemaining": effect.incubation_remaining,
                "durationRemaining": effect.duration_remaining,
                "frequencyRounds": effect.frequency_rounds,
                "nextCheckIn": effect.next_check_in,
                "successesCurrent": effect.successes_current,
                "successesRequired": effect.successes_required,
                "dailyLimitRemaining": max(0, remaining) if remaining is not None else None,
                "dailyLimitTotal": DAILY_LIMITS[effect.source_id](context) if remaining is not None else None,
                # Every real `CharacterEffect` was itself put there by a player action (cast,
                # activated, applied), so it can always be taken away the same way — `False` is
                # reserved for `_build_item_granted_effects`' synthetic entries below, which have
                # no row to delete in the first place.
                "removable": True,
            }
        )
    return result


def _build_item_granted_effects(db: Session, items: dict[UUID, BaseItem], gear_by_slot: dict[str, CharacterGear]) -> list[dict]:
    """Synthesizes an `activeEffects`-shaped entry (see `_build_active_effects`)
    for every equipped item that permanently keeps its wearer under a spell's
    effect (`BaseItemGrantedSpell`, e.g. Brustplatte des Freibeuters ->
    permanently "Auf Wasser gehen") — derived fresh from the equipped-gear
    set on every sheet build rather than stored as a `CharacterEffect` row:
    unlike every other active effect, this one has no duration to count down
    and can't be independently canceled while the item stays equipped, so
    there is nothing for a stored row to actually track (see
    `BaseItemGrantedSpell`'s own docstring). `removable: False` is the
    frontend's cue to hide the seal's remove button for these.

    `id` is the `BaseItemGrantedSpell` catalog row's own id — stable across
    sheet builds (unlike a freshly minted id per call), and there is at most
    one equipped item per slot, so no per-character collision risk."""
    if not items:
        return []
    equipped_item_ids = {gear_row.item_id for gear_row in gear_by_slot.values()}
    if not equipped_item_ids:
        return []
    grants = db.scalars(
        select(BaseItemGrantedSpell).where(BaseItemGrantedSpell.item_id.in_(equipped_item_ids))
    ).all()
    if not grants:
        return []
    spells = {
        row.id: row for row in db.scalars(select(BaseSpell).where(BaseSpell.id.in_({g.spell_id for g in grants}))).all()
    }
    result = []
    for grant in grants:
        spell = spells.get(grant.spell_id)
        item = items.get(grant.item_id)
        if spell is None or item is None:
            continue
        result.append(
            {
                "id": str(grant.id),
                "sourceType": "spell",
                "sourceId": str(spell.id),
                "name": f"{spell.name} ({item.name})",
                "conditionType": None,
                "level": None,
                "incubationRemaining": None,
                "durationRemaining": None,
                "frequencyRounds": None,
                "nextCheckIn": None,
                "successesCurrent": 0,
                "successesRequired": None,
                "dailyLimitRemaining": None,
                "dailyLimitTotal": None,
                "removable": False,
            }
        )
    return result


def _build_gear(db: Session, character: Character) -> list[dict]:
    if not character.gear:
        return []
    items = {item.id: item for item in db.scalars(select(BaseItem).where(BaseItem.id.in_(
        [g.item_id for g in character.gear]
    ))).all()}
    ability_ids = {link.ability_id for gear_row in character.gear for link in gear_row.special_abilities}
    abilities = (
        {
            ability.id: ability
            for ability in db.scalars(
                select(BaseWeaponSpecialAbility).where(BaseWeaponSpecialAbility.id.in_(ability_ids))
            ).all()
        }
        if ability_ids
        else {}
    )
    spell_ids = {g.stored_spell_id for g in character.gear if g.stored_spell_id}
    spells = (
        {spell.id: spell for spell in db.scalars(select(BaseSpell).where(BaseSpell.id.in_(spell_ids))).all()}
        if spell_ids
        else {}
    )
    result = []
    for gear_row in character.gear:
        item = items.get(gear_row.item_id)
        if item is None:
            continue
        # id is the item's own id, not the CharacterGear row's — matches
        # PATCH/DELETE .../gear/{item_id}'s path param (item_id is already a
        # stable per-character key, `CharacterGear.character_id`+`item_id` is
        # unique), so the frontend can call those endpoints directly.
        value = gear_value(item, gear_row, abilities)
        entry = {
            "id": str(gear_row.item_id),
            "name": item.name,
            "qty": gear_row.quantity,
            # Market value in KM (`rules/item_value.py`); `valueIncomplete`
            # when part of it (material, flat-price abilities) isn't priced.
            "unitValueCp": value.unit_cp,
            "valueCp": value.total_cp,
        }
        if value.incomplete:
            entry["valueIncomplete"] = True
        if gear_row.enhancement:
            entry["enhancement"] = f"+{gear_row.enhancement}"
        if gear_row.is_masterwork:
            entry["isMasterwork"] = True
        # Which special materials the item can be made of (`BaseMaterial.applies_to`),
        # and the one it is (`rules/materials.py`).
        if (kind := material_item_kind(item)) is not None:
            entry["materialKind"] = kind
        if gear_row.material is not None:
            entry["material"] = {
                "id": str(gear_row.material.id),
                "name": gear_row.material.name,
                "countsAsMasterwork": gear_row.material.counts_as_masterwork,
                "effects": material_summary(item, gear_row),
                "description": gear_row.material.description,
            }
        if gear_row.properties:
            entry["properties"] = gear_row.properties
        # Structured abilities (roadmap.md's "Magische Verzauberung/Material
        # als Berechnung statt Freitext") — resolved through the same
        # HANDLERS mechanism as every other ability/effect (CLAUDE.md),
        # distinct from `properties` above, which stays freetext for
        # anything not (yet) in the `BaseWeaponSpecialAbility` catalog.
        special_abilities = [
            resolve_weapon_ability(abilities[link.ability_id])
            for link in gear_row.special_abilities
            if link.ability_id in abilities
        ]
        if special_abilities:
            entry["specialAbilities"] = special_abilities
        # Usage/charge state (roadmap.md's "Wondrous-Item-Katalog mit echter
        # Attributsboni-Wirkung", decided 2026-08-04) — `chargesRemaining`/
        # `usesRemainingToday` only appear when the catalog item actually has
        # that kind of counter; `isActive` only for "aktivierbar" items.
        if item.activation is not None:
            entry["activation"] = item.activation
        if item.max_charges is not None:
            entry["chargesRemaining"] = gear_row.charges_remaining
            entry["maxCharges"] = item.max_charges
        if item.uses_per_day is not None:
            entry["usesRemainingToday"] = gear_row.uses_remaining_today
            # Pooled across every physical instance the row's `quantity`
            # represents (`CharacterGear.uses_remaining_today`'s docstring) —
            # two Perlen der Macht show ".../2 heute", not ".../1".
            entry["usesPerDay"] = item.uses_per_day * gear_row.quantity
        if item.activation == "activatable":
            entry["isActive"] = gear_row.is_active
        if gear_row.stored_spell_id is not None:
            spell = spells.get(gear_row.stored_spell_id)
            if spell is not None:
                entry["storedSpell"] = spell.name
        result.append(entry)
    return result


def _build_wands(db: Session, character: Character) -> list[dict]:
    """One entry per `CharacterWand`, each with its own charge counter. The
    wand's minimum spell grade is the lowest grade any class has the stored
    spell at, and its caster level is the minimum needed to cast that grade
    (`2 * grade - 1`, at least 1) — PF1e RAW's default wand caster level.
    Approximated with the full-caster progression for every class."""
    if not character.wands:
        return []
    spell_ids = {w.spell_id for w in character.wands}
    spells = {s.id: s for s in db.scalars(select(BaseSpell).where(BaseSpell.id.in_(spell_ids))).all()}
    min_grades = dict(
        db.execute(
            select(BaseClassSpell.spell_id, func.min(BaseClassSpell.grade))
            .where(BaseClassSpell.spell_id.in_(spell_ids))
            .group_by(BaseClassSpell.spell_id)
        ).all()
    )
    result = []
    for wand in character.wands:
        spell = spells[wand.spell_id]
        grade = min_grades.get(wand.spell_id, 0)
        result.append(
            {
                "id": str(wand.id),
                "spellId": str(wand.spell_id),
                "spellName": spell.name,
                "spellGrade": grade,
                "casterLevel": max(1, 2 * grade - 1),
                "chargesRemaining": wand.charges_remaining,
                "maxCharges": wand.max_charges,
                "valueCp": wand_value_cp(grade, max(1, 2 * grade - 1), wand.charges_remaining),
            }
        )
    return result


def _gear_lookup(db: Session, character: Character) -> tuple[dict[UUID, BaseItem], dict[str, CharacterGear]]:
    """Shared prep step for `_gear_ac_modifiers`/`_build_equipment`: every
    equipped item's catalog row, and equipped gear keyed by slot — one query
    for both, computed once in `build_character_sheet` rather than each
    function re-fetching it."""
    if not character.gear:
        return {}, {}
    items = {
        item.id: item
        for item in db.scalars(select(BaseItem).where(BaseItem.id.in_([g.item_id for g in character.gear]))).all()
    }
    gear_by_slot = {g.equipped_slot: g for g in character.gear if g.equipped_slot}
    return items, gear_by_slot


def _gear_ac_modifiers(
    items: dict[UUID, BaseItem], gear_by_slot: dict[str, CharacterGear], size: str = "Mittelgroß"
) -> tuple[list[Modifier], int | None]:
    """Raw AC `Modifier`s from equipped gear (armor/shield's real
    `BaseItem.ac_bonus` + `enhancement`), plus armor's
    `max_dex_bonus` cap. Returns the raw list, not a stacked total: the
    caller (`build_character_sheet`) combines it with composition-driven AC
    modifiers *before* stacking, so a same-type bonus from either source
    still only counts once (`rules/modifiers.py`'s `stack_by_target`
    docstring). Only armor ("ruestung") and shield ("schild") have real
    `ac_bonus` data (`rules/equipment_slots.SLOT_CATEGORY`); other slots'
    effects are `rules/items.py`'s job, merged by the caller. A wearer of
    size Sehr klein or smaller gets half the armor's own bonus
    (`rules/size.py`'s `armor_bonus_for_size`; a familiar in barding)."""
    modifiers: list[Modifier] = []
    max_dex_bonus: int | None = None
    for slot_key, category in SLOT_CATEGORY.items():
        # Only armor/shield contribute through the generic `ac_bonus` +
        # `enhancement` path: a weapon's or wondrous item's `enhancement` is
        # not an AC bonus. Wondrous/ring effects come from
        # `rules/items.py`'s per-item `ITEM_HANDLERS` instead.
        if category not in ("armor", "shield"):
            continue
        gear_row = gear_by_slot.get(slot_key)
        item = items.get(gear_row.item_id) if gear_row else None
        if item is None:
            continue
        modifiers.append(
            Modifier(
                source=item.name,
                type=category,
                value=(
                    armor_bonus_for_size(item.ac_bonus or 0, size) if category == "armor" else (item.ac_bonus or 0)
                )
                + gear_row.enhancement,
                target=ModifierTarget.AC,
            )
        )
        # Armor's cap, and a shield's own one (Turmschild: +2) — the lower
        # wins; a special material raises it (Mithral +2).
        item_cap = material_max_dex_bonus(item, gear_row)
        if item_cap is not None and category in ("armor", "shield"):
            max_dex_bonus = item_cap if max_dex_bonus is None else min(max_dex_bonus, item_cap)
    return modifiers, max_dex_bonus


def _build_equipment(
    character: Character, items: dict[UUID, BaseItem], gear_by_slot: dict[str, CharacterGear]
) -> list[dict]:
    """Paperdoll slot options from equipped gear (roadmap slice 4). Only
    armor ("ruestung") and shield ("schild") have real `BaseItem.ac_bonus`
    data (`rules/equipment_slots.SLOT_CATEGORY`) — the other 12 slots render
    with empty options (see this module's docstring). AC itself is computed
    by the caller (`build_character_sheet`, via `_gear_ac_modifiers` +
    `character_modifiers`, stacked together) — this function is display-only."""
    if not character.gear:
        return [{**slot_def, "options": [], "selected": ""} for slot_def in SLOT_DEFINITIONS]

    # Keyed by (category, BaseItem.slot) rather than category alone — several
    # paperdoll slots share category "wondrous"/"ring" (roadmap.md's
    # "Wondrous-Item-Katalog mit echter Attributsboni-Wirkung", decided
    # 2026-08-04), so a Gürtel-item must not show up as an option for the
    # Hals slot too.
    owned_by_category_slot: dict[tuple[str, str | None], list[BaseItem]] = {}
    for gear_row in character.gear:
        item = items.get(gear_row.item_id)
        if item is not None:
            owned_by_category_slot.setdefault((item.category, item.slot), []).append(item)

    equipment_slots = []
    for slot_def in SLOT_DEFINITIONS:
        required_category = SLOT_CATEGORY.get(slot_def["key"])
        required_item_slot = SLOT_TO_ITEM_SLOT.get(slot_def["key"])
        options: list[dict] = []
        selected = ""
        if required_category is not None:
            candidates = (
                owned_by_category_slot.get((required_category, required_item_slot), [])
                if required_item_slot is not None
                else [item for (cat, _), items_ in owned_by_category_slot.items() if cat == required_category for item in items_]
            )
            options = [{"value": str(candidate.id), "label": candidate.name} for candidate in candidates]
            equipped = gear_by_slot.get(slot_def["key"])
            if equipped is not None:
                selected = str(equipped.item_id)
        equipment_slots.append({**slot_def, "options": options, "selected": selected})

    return equipment_slots


_WEAPON_HAND_LABELS = {"hauptwaffe": "Hauptwaffe", "nebenwaffe": "Nebenhand"}
_OTHER_WEAPON_SLOT = {"hauptwaffe": "nebenwaffe", "nebenwaffe": "hauptwaffe"}


def _derwischtanz_active(
    item: BaseItem, slot_key: str, gear_by_slot: dict[str, CharacterGear], feat_ids: frozenset[UUID]
) -> bool:
    """GRW/WBIS S. 285: "Wenn du einen Krummsäbel mit einer Hand führst,
    kannst du deinen GE-Modifikator statt des ST-Modifikators bei Angriffs-
    und Schadenswürfen im Nahkampf verwenden. [...] Du kannst dieses Talent
    nicht einsetzen, falls du in der anderen Hand eine Waffe oder einen
    Schild führst." — gated on the exact weapon (`DERWISCHTANZ_WEAPON_ID`,
    not `BaseItem.is_light` the way Waffenfinesse is), one-handed, and both
    the other weapon slot and the shield slot being empty."""
    if item.id != DERWISCHTANZ_WEAPON_ID or item.hands != "one" or DERWISCHTANZ not in feat_ids:
        return False
    return gear_by_slot.get(_OTHER_WEAPON_SLOT[slot_key]) is None and gear_by_slot.get("schild") is None


def _iterative_attack_bonuses(bab: int, flat_bonus: int) -> list[int]:
    """PF1e iterative attacks: a second/third/fourth attack joins at BAB
    6/11/16 (one extra per full 5 points of BAB from 6 up), each 5 lower
    than the last — e.g. BAB 7 -> [+7, +2]. `bab < 1` (a 0-or-negative
    total, e.g. a fresh level-1 poor-BAB caster) still gets the one attack."""
    count = 1 + (bab - 1) // 5 if bab >= 1 else 1
    return [flat_bonus - 5 * i for i in range(count)]


def _grip_scaled(value: int, hands: str | None, is_off_hand: bool) -> int:
    """PF1e's melee grip-based scaling: a two-handed weapon adds 150% of a
    bonus (floored), an off-hand weapon only 50% — a one-handed/light
    weapon in the main hand (neither case) gets the full value. Shared by
    `_weapon_damage_str_mod` (Str-to-damage) and `_power_attack_effect`
    (Heftiger Angriff's damage bonus) — the two PF1e melee-damage bonuses
    this exact scaling rule applies to."""
    if hands == "two":
        return (value * 3) // 2
    if is_off_hand:
        return value // 2
    return value


def _weapon_damage_str_mod(str_mod: int, hands: str | None, is_off_hand: bool) -> int:
    """PF1e's Str-to-damage scaling by grip (`_grip_scaled`) — but a
    negative Str mod (a penalty) is never scaled, only bonuses are (PF1e
    FAQ), unlike `_grip_scaled`'s other caller (Heftiger Angriff's bonus,
    which is never negative in the first place)."""
    if str_mod < 0:
        return str_mod
    return _grip_scaled(str_mod, hands, is_off_hand)


def _power_attack_effect(
    bab: int, context: CharacterContext, hands: str | None = None, is_off_hand: bool = False
) -> tuple[int, int] | None:
    """Heftiger Angriff's attack/damage trade-off (`rules/feats.py`'s
    `power_attack_bonus`), folded into a melee weapon/natural attack's own
    computed numbers only while the player has actually activated it
    (`context.active_effects`, `POST .../effects` with `source_type:
    "feat"`) — same "own-state toggle" pattern `_kampfrausch_entfesselter_barbar`
    already uses for its own id, not a `HANDLERS`/`Modifier` entry, since the
    damage half still needs per-weapon grip scaling (`_grip_scaled`) a single
    flat `ModifierTarget.DAMAGE` value can't represent. Returns the
    already-scaled `(attack_penalty, damage_bonus)` pair for the caller to
    add into its own attack-bonus/damage-dice computation; `None` when not
    currently active."""
    if not any(effect.source_id == HEFTIGER_ANGRIFF for effect in context.active_effects):
        return None
    attack_penalty, damage_bonus = power_attack_bonus(bab)
    return attack_penalty, _grip_scaled(damage_bonus, hands, is_off_hand)


def _kampfzauberei_attack_penalty(context: CharacterContext) -> int:
    """Kampfzauberei's (Spell Combat's) flat -2 to every melee weapon attack
    roll made this round, folded in only while the player has actually
    activated it (`context.active_effects`, `POST .../effects` with
    `source_type: "class_ability"`) — same "own-state toggle" pattern
    `_power_attack_effect` above already uses for Heftiger Angriff. Unlike
    that one, there's no damage half or grip scaling to compute, so this
    returns a plain `int` rather than a pair. See `KAMPFZAUBEREI_ABILITY_ID`'s
    own docstring for what isn't modeled yet (the free-hand precondition,
    the accompanying spell, defensive casting)."""
    if not any(effect.source_id == KAMPFZAUBEREI_ABILITY_ID for effect in context.active_effects):
        return 0
    return -2


def _class_weapon_bonus_damage(
    class_ability_ids: Counter[UUID], context: CharacterContext
) -> list[tuple[str, str]]:
    """Resolves `rules/handlers.py`'s `WEAPON_BONUS_DAMAGE_HANDLERS` against
    a character's granted class abilities — shared by `_build_weapon_attacks`
    (manufactured weapons) and `_build_natural_attacks` (claws/bites/...),
    since a rage power's extra elemental damage (e.g. Elementare
    Kampfhaltung while raging) is a property of the character's melee
    attacks in general, not of whichever weapon happens to be equipped —
    RAW doesn't distinguish "wielding a weapon" from "attacking unarmed/with
    natural weapons" for this kind of bonus."""
    return [
        bonus
        for ability_id in class_ability_ids
        if context.requirement_met(ability_id)
        and (handler := WEAPON_BONUS_DAMAGE_HANDLERS.get(ability_id)) is not None
        and (bonus := handler(context)) is not None
    ]


def _temp_weapon_enhancement_by_item_id(context: CharacterContext) -> dict[UUID, int]:
    """Resolves `rules/handlers.py`'s `WEAPON_ENHANCEMENT_HANDLERS` against
    every registered ability id unconditionally (unlike `_class_weapon_bonus_damage`
    above, this isn't scoped to the character's own granted abilities — an
    activatable effect like Arkaner Vorrat's weapon buff is only ever
    present in `context.active_effects` at all once actually activated, so
    there's no separate granted-ability gate to check first). Keyed by
    `BaseItem` id (`CharacterEffect.target_item_id`'s own key, see that
    field's docstring for why it's the item id and not the owning
    `CharacterGear` row's), summed in case more than one source ever
    targets the same item at once (PF1e RAW doesn't actually allow that for
    Arkaner Vorrat itself — "kann immer nur eine Waffe gleichzeitig
    verbessern" — but nothing stops a second, unrelated ability from doing
    the same someday); `_build_weapon_attacks` caps the combined total
    against the item's own permanent bonus at +5."""
    result: dict[UUID, int] = {}
    for handler in WEAPON_ENHANCEMENT_HANDLERS.values():
        resolved = handler(context)
        if resolved is None:
            continue
        item_id, bonus = resolved
        result[item_id] = result.get(item_id, 0) + bonus
    return result


def _build_weapon_attacks(
    items: dict[UUID, BaseItem],
    gear_by_slot: dict[str, CharacterGear],
    gear_entries: list[dict],
    bab: int,
    str_mod: int,
    dex_mod: int,
    melee_attack_bonus: int,
    melee_damage_bonus: int,
    context: CharacterContext,
    class_ability_ids: Counter[UUID],
    *,
    any_attack_bonus: int = 0,
    any_damage_bonus: int = 0,
    size: str = "Mittelgroß",
    melee_attack_notes: Iterable[str] = (),
    unarmed_enhancement: int = 0,
) -> list[dict]:
    """Computed attack-bonus/damage-dice readout for whatever's equipped in
    the "hauptwaffe"/"nebenwaffe" paperdoll slots (roadmap.md's Slice-4
    weapon-slot item, 2026-08-11) — a static display number, not a dice
    roll (see `rules/weapon_abilities.py`'s module docstring: this app
    doesn't roll for the player). Attack uses Dex for a weapon with a
    `weapon_range` (thrown/projectile), Str otherwise — a simplification
    for thrown weapons (PF1e RAW still adds Str to *damage* for those, not
    modeled here, see `_weapon_damage_str_mod`'s ranged-is-zero handling
    below) and for projectile weapons that add a capped Str bonus (composite
    bows), also not modeled. A melee weapon also uses Dex instead when the
    character has Waffenfinesse (`rules/feats.py`'s `WAFFENFINESSE`) and
    `BaseItem.is_light` is set on the equipped item (light weapons plus
    PF1e's named non-light exceptions, see that field's docstring) — damage
    still uses `str_mod` either way, since the feat only affects the attack
    roll. Derwischtanz (`_derwischtanz_active`, `rules/feats.py`'s
    `DERWISCHTANZ`) is a separate, stronger swap that also applies to
    *damage*, but only for the exact `DERWISCHTANZ_WEAPON_ID` weapon held
    one-handed with the other weapon/shield slot empty. `gear_entries`
    (this module's own already-built
    `_build_gear` output) is reused rather than re-querying
    `BaseWeaponSpecialAbility` a second time — its `specialAbilities` list
    already carries each ability's resolved `bonusDamage` (only the 8 flat
    on-hit energy abilities have one, see `weapon_abilities.py`), gated here
    on the equipped instance's own `CharacterGear.is_active`.

    `melee_attack_bonus`/`melee_damage_bonus` (`build_character_sheet`'s
    stacked `ModifierTarget.ATTACK`/`DAMAGE`, e.g. Kampfrausch's flat +2)
    are added to melee weapons only — this function's own `is_ranged` flag
    already conflates thrown-and-true-ranged (see above), so applying either
    bonus to every "ranged" item would incorrectly buff a bow; Kampfrausch's
    thrown-weapon-damage nuance is therefore a known, documented gap here
    too, not modeled.

    `any_attack_bonus`/`any_damage_bonus` (`ModifierTarget.ANY_ATTACK`/
    `ANY_DAMAGE`, e.g. the Paladin's Böses niederstrecken, or the size
    modifier) apply to melee and ranged weapons alike. `size` (the
    wielder's resolved size) picks the damage dice (`rules/size.py`'s
    `weapon_damage`: `damage_small` for Klein, stepped otherwise).

    `unarmed_enhancement` (`ModifierTarget.NATURAL_ENHANCEMENT`) only applies
    to an equipped "Waffenloser Schlag", and as an enhancement bonus doesn't
    add to that row's own one: the higher counts.

    `context` only feeds Heftiger Angriff's attack/damage trade-off while
    actually activated (`_power_attack_effect`) — melee only, same reasoning
    as `melee_attack_bonus`/`melee_damage_bonus` above (Power Attack is
    explicitly a *melee* attack/damage trade-off, GRW S. 124). Kampfmagus's
    Kampfzauberei (Spell Combat) toggle (`_kampfzauberei_attack_penalty`) is
    folded in the same way — melee-only, flat -2, no damage counterpart.

    `gear_row.is_masterwork` (`models.character.CharacterGear`'s docstring)
    adds RAW's flat +1 attack bonus — attack only, never damage — but only
    while the same weapon's own combined `enhancement` is 0: masterwork
    doesn't stack with an actual magical enhancement bonus, it's superseded
    by one, so a +1-or-better weapon's attack bonus comes from `enhancement`
    alone regardless of the flag.

    `class_ability_ids` (`build_character_sheet`'s `granted_ability_ids`,
    same argument `_build_natural_attacks` already takes) resolves
    `rules/handlers.py`'s `WEAPON_BONUS_DAMAGE_HANDLERS` — a granted class
    ability's own extra melee damage die while active (e.g. Elementare
    Kampfhaltung's energy damage while raging), same shape as gear's own
    `specialAbilities`-sourced `bonusDamage` just below, computed once here
    since it doesn't vary per weapon slot.

    A weapon whose `weapon_type` isn't among `context.class_granted_proficiency_feat_ids`/
    `context.feat_ids`'s resolved blanket categories (`rules/proficiency.py`'s
    `known_weapon_types`) *and* whose own id isn't in `context.chosen_weapon_ids`
    (a picked single-weapon-choice feat, a Kensai's free weapon choice, or a
    race ability's fixed named-weapon list, e.g. Elf's "Elfische
    Waffenvertrautheit")
    takes PF1e's flat -4 non-proficient penalty on the attack roll, surfaced
    as a "Nicht geübt" note — the one part of "Umgang mit Waffen und
    Rüstungen" that's actually computed today; the armor-proficiency/
    arcane-spell-failure parts of that same ability stay text-only (no ACP
    or spell-failure system exists yet, see `todos.md`). A weapon whose id
    is in `context.weapon_focus_weapon_ids` (a picked Waffenfokus, or a
    Kensai's own free grant of it for their kensai weapon) gets Weapon
    Focus's +1 the same way, folded into the same attack-bonus sum."""
    gear_entries_by_item_id = {entry["id"]: entry for entry in gear_entries}
    class_bonus_damage = _class_weapon_bonus_damage(class_ability_ids, context)
    known_types = known_weapon_types(context.class_granted_proficiency_feat_ids, context.feat_ids)
    temp_enhancement_by_item_id = _temp_weapon_enhancement_by_item_id(context)
    results = []
    for slot_key, hand_label in _WEAPON_HAND_LABELS.items():
        gear_row = gear_by_slot.get(slot_key)
        item = items.get(gear_row.item_id) if gear_row is not None else None
        if item is None or item.category != "weapon":
            continue
        # PF1e caps a weapon's *combined* enhancement bonus (permanent +
        # temporary, e.g. Kampfmagus's Arkaner Vorrat) at +5 regardless of
        # how many sources contribute — capped here, once, rather than at
        # each of the two use sites below.
        enhancement = min(5, gear_row.enhancement + temp_enhancement_by_item_id.get(gear_row.item_id, 0))
        if item.id == WAFFENLOSER_SCHLAG_ITEM_ID:
            enhancement = max(enhancement, unarmed_enhancement)
        # Masterwork's flat +1 attack bonus doesn't stack with an actual
        # magical enhancement bonus (RAW: a weapon with any enhancement is
        # already masterwork) — only contributes once no `enhancement` is
        # active at all, attack roll only, never damage.
        # A material counting as masterwork (Adamant, Mithral, ...) counts too.
        masterwork_attack_bonus = 1 if material_is_masterwork(gear_row) and enhancement == 0 else 0

        is_ranged = item.weapon_range is not None
        power_attack = (
            None if is_ranged else _power_attack_effect(bab, context, item.hands, slot_key == "nebenwaffe")
        )
        power_attack_penalty = power_attack[0] if power_attack is not None else 0
        power_attack_damage = power_attack[1] if power_attack is not None else 0
        kampfzauberei_penalty = 0 if is_ranged else _kampfzauberei_attack_penalty(context)
        # A weapon's own `weapon_type` (simple/martial/exotic) unset means
        # its proficiency category isn't catalogued — no malus rather than
        # a false positive (`rules/proficiency.py`'s module docstring, e.g.
        # firearms today).
        is_proficient = (
            item.weapon_type is None or item.weapon_type in known_types or item.id in context.chosen_weapon_ids
        )
        proficiency_penalty = 0 if is_proficient else NOT_PROFICIENT_ATTACK_PENALTY
        weapon_focus_bonus = WAFFENFOKUS_ATTACK_BONUS if item.id in context.weapon_focus_weapon_ids else 0
        derwischtanz_active = not is_ranged and _derwischtanz_active(item, slot_key, gear_by_slot, context.feat_ids)

        if is_ranged:
            attack_ability_mod = dex_mod
        elif derwischtanz_active or (WAFFENFINESSE in context.feat_ids and item.is_light):
            attack_ability_mod = dex_mod + melee_attack_bonus
        else:
            attack_ability_mod = str_mod + melee_attack_bonus
        attack_bonuses = _iterative_attack_bonuses(
            bab,
            bab
            + attack_ability_mod
            + enhancement
            + masterwork_attack_bonus
            + power_attack_penalty
            + kampfzauberei_penalty
            + proficiency_penalty
            + weapon_focus_bonus
            + any_attack_bonus,
        )

        damage_parts: list[str] = []
        damage_dice = weapon_damage(item.damage_medium, item.damage_small, size)
        if damage_dice:
            damage_str_mod = (
                dex_mod
                if derwischtanz_active
                else 0 if is_ranged else _weapon_damage_str_mod(str_mod, item.hands, slot_key == "nebenwaffe")
            )
            flat_damage = (
                damage_str_mod
                + enhancement
                + (0 if is_ranged else melee_damage_bonus)
                + power_attack_damage
                + any_damage_bonus
                # Alchemistensilber −1 on slashing/piercing (`rules/materials.py`).
                + material_damage_adjustment(item, gear_row)
            )
            piece = damage_dice + (_fmt(flat_damage) if flat_damage else "")
            if item.damage_type:
                piece += f" {item.damage_type}"
            damage_parts.append(piece)
            if not is_ranged:
                damage_parts.extend(f"{dice} {damage_type}" for dice, damage_type in class_bonus_damage)

        entry = gear_entries_by_item_id.get(str(gear_row.item_id))
        for ability in (entry or {}).get("specialAbilities", []):
            bonus = ability.get("bonusDamage")
            if bonus and (not bonus["requiresActive"] or gear_row.is_active):
                damage_parts.append(f"{bonus['dice']} {bonus['type']}")

        result = {
            "key": slot_key,
            "hand": hand_label,
            "name": item.name,
            "attackBonus": "/".join(_fmt(bonus) for bonus in attack_bonuses),
            "damage": " + ".join(damage_parts) if damage_parts else "—",
        }
        notes = []
        if power_attack is not None:
            notes.append("Heftiger Angriff aktiv")
        if kampfzauberei_penalty:
            notes.append("Kampfzauberei aktiv")
        temp_enhancement = temp_enhancement_by_item_id.get(gear_row.item_id, 0)
        if temp_enhancement:
            notes.append(f"Vorübergehender Verbesserungsbonus aktiv ({_fmt(temp_enhancement)})")
        if masterwork_attack_bonus:
            notes.append("Meisterarbeit (+1 Angriff)")
        if not is_proficient:
            notes.append(f"Nicht geübt ({_fmt(NOT_PROFICIENT_ATTACK_PENALTY)})")
        notes.extend(material_weapon_notes(item, gear_row))
        if not is_ranged:
            notes.extend(melee_attack_notes)
        if notes:
            result["note"] = " · ".join(notes)
        results.append(result)
    return results


def _build_spell_touch_attacks(
    db: Session,
    character: Character,
    bab: int,
    str_mod: int,
    dex_mod: int,
    context: CharacterContext,
    any_attack_bonus: int = 0,
) -> list[dict]:
    """Two generic touch-attack helper lines for the "Angriffe" section
    (2026-08-27, prompted by Kampfzauberei) — PF1e distinguishes exactly two
    kinds ("Es gibt zwei Arten von Berührungsangriffen: Berührungsangriffe im
    Nah- oder Fernkampf"): melee (BAB + Str mod, or Dex mod instead with
    Waffenfinesse — a touch spell doesn't involve a weapon at all, so per the
    same FAQ ruling that lets Waffenfinesse apply to unarmed strikes, it
    applies here unconditionally, not gated on any `item.is_light` the way
    `_build_weapon_attacks`'s own Waffenfinesse check is) and ranged (BAB +
    Dex mod, already the norm for a ranged attack regardless of Waffenfinesse).
    Neither gets armor/enhancement/proficiency/Weapon-Focus bonuses, since no
    weapon is actually wielded for the touch itself. Deliberately *not* one
    line per known touch spell, and deliberately not trying to classify which
    of a character's known spells needs which kind (or any attack roll at
    all, e.g. Licht/Arkanes Siegel are "Berührung"-range but need none) —
    `BaseSpell` has no such flag, and each spell's own `range` text already
    shows the player what they're casting; these two rows are just the raw
    math to read off, exactly the way `range` "Berührung" doesn't by itself
    tell you melee-vs-ranged either. Both fold in `_kampfzauberei_attack_penalty`
    the same way `_build_weapon_attacks` does, since Kampfzauberei's own rule
    text extends its -2 malus to "jeder Angriffswurf, der als Teil des
    Zaubers gemacht wird" regardless of which kind of touch attack that is.

    Gated on the character knowing at least one "Berührung"-range spell —
    not a precise gate (misses e.g. ranged-touch ray spells whose own range
    is "Nah"/"Mittel", not "Berührung"), but knowing any touch-range spell
    at all is a reasonable proxy for "this caster deals with touch attacks,"
    and both generic rows are cheap to show together once that's true."""
    all_spell_ids = {spell_id for ids in character.spell_ids.values() for spell_id in ids}
    if not all_spell_ids:
        return []
    has_touch_spell = db.scalar(
        select(BaseSpell.id).where(BaseSpell.id.in_(all_spell_ids), BaseSpell.range == "Berührung").limit(1)
    )
    if has_touch_spell is None:
        return []
    kampfzauberei_penalty = _kampfzauberei_attack_penalty(context)
    note = "Kampfzauberei aktiv" if kampfzauberei_penalty else None
    melee_touch_ability_mod = dex_mod if WAFFENFINESSE in context.feat_ids else str_mod
    results = [
        {
            "key": "nahkampfberuehrung",
            "hand": "Zauber",
            "name": "Nahkampfberührung",
            "attackBonus": _fmt(bab + melee_touch_ability_mod + kampfzauberei_penalty + any_attack_bonus),
            "damage": "—",
        },
        {
            "key": "fernkampfberuehrung",
            "hand": "Zauber",
            "name": "Fernkampfberührung",
            "attackBonus": _fmt(bab + dex_mod + kampfzauberei_penalty + any_attack_bonus),
            "damage": "—",
        },
    ]
    if note:
        for result in results:
            result["note"] = note
    return results


def _build_natural_attacks(
    items: dict[UUID, BaseItem],
    gear_by_slot: dict[str, CharacterGear],
    race_ability_ids: set[UUID],
    class_ability_ids: Counter[UUID],
    context: CharacterContext,
    bab: int,
    str_mod: int,
    dex_mod: int,
    melee_attack_bonus: int,
    melee_damage_bonus: int,
    size: str = "Mittelgroß",
    extra_attacks: Iterable[NaturalAttack] = (),
    natural_damage_bonus: int = 0,
    melee_attack_notes: Iterable[str] = (),
) -> list[dict]:
    """Bite/claw-style natural weapon attacks a character's race/class
    abilities grant (e.g. Halb-Ork's Reißzähne, Entfesselter Barbar's
    Bestientotem-Klauen, both `rules/handlers.py`'s `NATURAL_ATTACK_HANDLERS`)
    — appended to `_build_weapon_attacks`'s own list by
    `build_character_sheet` so both render in the sheet's one "Waffen"
    section; `WeaponAttack`'s shape is generic enough for either source, no
    frontend change needed.

    PF1e RAW: a natural weapon attack a character can make on its own (no
    manufactured weapon in either weapon slot) rolls at full BAB and full
    Str-to-damage — a "primary" natural attack. The moment any manufactured
    weapon is wielded (`hauptwaffe`/`nebenwaffe`), every natural attack
    becomes secondary instead: BAB-5 on the attack roll, only half (rounded
    down, never for an already-negative Str mod — same convention
    `_weapon_damage_str_mod` uses) Str-to-damage — regardless of which
    "hand" the natural weapon itself uses; even a bite becomes secondary
    once a sword is in hand. Applied uniformly to every natural attack the
    character has, not resolved per-source against each other — PF1e's FAQ
    ruling on stacking multiple *simultaneously primary* natural-attack
    sources (e.g. a racial bite granted alongside a rage power's claws)
    deliberately isn't modeled, a known simplification (see todos.md's
    "Rassengröße" entry for the sibling simplification on size-scaled
    damage dice).

    `melee_attack_bonus`/`melee_damage_bonus` (`build_character_sheet`'s
    already-stacked ATTACK/DAMAGE modifiers, e.g. Kampfrausch's flat +2)
    apply the same way they do to melee weapon attacks — rage's bonus
    covers natural weapons too under RAW.

    Not every granted ability's natural attack is unconditionally present:
    a rage power's claws (Entfesselter Barbar's Bestientotem) only manifest
    while actually raging, so its handler reads `context.active_effects`
    and returns `None` otherwise — same reasoning `_kampfrausch_entfesselter_barbar`
    already applies to its own flat Modifiers. A racial bite (Reißzähne)
    ignores `context` entirely and is always present once granted.

    A granted class ability's own extra melee damage die (e.g. Elementare
    Kampfhaltung's energy damage while raging) applies here too, via the
    same `_class_weapon_bonus_damage` helper `_build_weapon_attacks` uses —
    RAW doesn't limit that kind of bonus to manufactured weapons.

    Roadmap slice 10 step 2a: dice are stepped from the attack's own
    `base_size` to the character's resolved `size` (`rules/size.py`); an
    attack that is secondary by nature (`NaturalAttack.is_secondary`) is
    always treated like the weapon-wielding case above; and a creature whose
    only natural attack is one primary attack adds 1½ × ST to its damage
    (PF1e "Natürliche Angriffe"). A creature with only one kind of attack
    makes it as a primary attack even if that kind is secondary by nature
    (the Pony's hooves). `extra_attacks` are attacks not granted by an
    ability handler — a companion species' own statblock (`app/companions.py`);
    an `alternative` attack is listed but never counts for these rules.

    Roadmap slice 10 step 3: Mehrfachangriff (the feat, or a companion's
    "Mehrfachangriff" with three or more natural attacks) lowers the
    secondary-attack penalty from −5 to −2; each Verbesserter Natürlicher
    Angriff pick steps its chosen attack's dice one size up
    (`context.feat_manifestation_picks`); `natural_damage_bonus` (stacked
    `ModifierTarget.NATURAL_DAMAGE`, e.g. the Ork Druide's favored-class
    bonus on the companion) adds to natural attacks only.

    Waffenfinesse (`rules/feats.py`'s `WAFFENFINESSE`) applies to every
    natural attack unconditionally, not gated on `BaseItem.is_light` the
    way `_build_weapon_attacks` gates it for a manufactured weapon: the
    feat's own "Speziell" clause reads "Natürliche Waffen gelten immer als
    leichte Waffen" (GRW S. 135) — a natural weapon is *always* light for
    this purpose, so a character with the feat swaps Str for Dex on every
    natural attack's roll regardless of which one it is. Attack roll only,
    same as `_build_weapon_attacks` — damage stays Str-based either way,
    the feat never touches damage."""
    wields_weapon = any(
        (gear_row := gear_by_slot.get(slot)) is not None and items[gear_row.item_id].category == "weapon"
        for slot in _WEAPON_HAND_LABELS
    )
    attack_ability_mod = dex_mod if WAFFENFINESSE in context.feat_ids else str_mod
    class_bonus_damage = _class_weapon_bonus_damage(class_ability_ids, context)

    ability_ids = sorted(set(race_ability_ids) | set(class_ability_ids), key=str)
    attacks: list[tuple[UUID, NaturalAttack]] = []
    for ability_id in ability_ids:
        if not context.requirement_met(ability_id):
            continue
        handler = NATURAL_ATTACK_HANDLERS.get(ability_id)
        if handler is None:
            continue
        produced = handler(context)
        if isinstance(produced, NaturalAttack):
            attacks.append((str(ability_id), produced))
        elif produced:
            # Several attacks from one ability (a Tierschamane's bite and claws).
            attacks += [(f"{ability_id}-{index}", attack) for index, attack in enumerate(produced)]
    attacks += [(f"species-{index}", attack) for index, attack in enumerate(extra_attacks)]
    secondary_penalty = 2 if MEHRFACHANGRIFF in context.feat_ids or has_multiattack_bonus_feat(context) else 5
    improved_attack_names = context.feat_manifestation_picks.get(VERBESSERTER_NATUERLICHER_ANGRIFF, ())
    routine = [attack for _key, attack in attacks if not attack.alternative]
    is_sole_attack = len(routine) == 1 and routine[0].count == 1 and not wields_weapon
    routine_kinds = {attack.name for attack in routine}

    results = []
    for key, attack in attacks:
        secondary = wields_weapon or (attack.is_secondary and len(routine_kinds | {attack.name}) > 1)
        # Natural attacks never get Power Attack's 150% two-handed scaling (no
        # "hands" concept for them at all) — only the secondary-attack 50%
        # halving, reusing `_power_attack_effect`'s `is_off_hand` parameter
        # for that same halving rule.
        power_attack = _power_attack_effect(bab, context, hands=None, is_off_hand=secondary)
        power_attack_penalty = power_attack[0] if power_attack is not None else 0
        power_attack_damage = power_attack[1] if power_attack is not None else 0
        attack_bonus = (
            bab + attack_ability_mod + melee_attack_bonus - (secondary_penalty if secondary else 0) + power_attack_penalty
        )
        if str_mod < 0:
            damage_str_mod = str_mod
        elif secondary:
            damage_str_mod = str_mod // 2
        elif is_sole_attack and not attack.alternative:
            damage_str_mod = str_mod * 3 // 2
        else:
            damage_str_mod = str_mod
        flat_damage = damage_str_mod + melee_damage_bonus + power_attack_damage + natural_damage_bonus
        if attack.damage_dice:
            steps = SIZES.index(size) - SIZES.index(attack.base_size) + improved_attack_names.count(attack.name)
            dice = step_damage(attack.damage_dice, steps)
            damage_parts = [f"{dice}{_fmt(flat_damage) if flat_damage else ''} {attack.damage_type}".strip()]
            damage_parts.extend(f"{bonus_dice} {damage_type}" for bonus_dice, damage_type in class_bonus_damage)
        else:
            damage_parts = ["—"]
        hand = "Naturangriff (sekundär)" if secondary and not wields_weapon else "Naturangriff"
        if attack.alternative:
            hand = "Naturangriff (alternativ)"
        result = {
            "key": f"natural-{key}",
            "hand": hand,
            "name": attack.name,
            "attackBonus": "/".join(_fmt(attack_bonus) for _ in range(attack.count)),
            "damage": " + ".join(damage_parts),
        }
        notes = [n for n in (attack.note, "Heftiger Angriff aktiv" if power_attack is not None else None) if n]
        notes.extend(melee_attack_notes)
        if notes:
            result["note"] = "; ".join(notes)
        results.append(result)
    return results
