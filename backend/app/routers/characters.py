import json
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..companions import (
    allowed_skill_ids,
    companion_class,
    companion_intelligence,
    create_companion,
    has_companion,
    is_first_feat_level,
    master_context,
    natural_weapon_facts,
    pending_levels,
    set_companion_archetype,
    set_companion_tricks,
    sync_companion_hit_dice,
)
from ..db import get_db
from ..forms import validate_form_pick
from ..models import (
    Campaign,
    CampaignCharacter,
    BaseClass,
    BaseClassAbility,
    BaseClassAbilityEffectOption,
    BaseClassOptionChoice,
    BaseClassOptionGroup,
    BaseClassSpell,
    BaseCondition,
    BaseFeat,
    BaseFeatRequiredBab,
    BaseItem,
    BaseMaterial,
    BaseRace,
    BaseSkill,
    BaseSkillSpecialization,
    BaseSpell,
    BaseTrait,
    BaseWeaponSpecialAbility,
    Character,
    CharacterClass,
    CharacterClassAbilityWeaponChoice,
    CharacterCompanion,
    CharacterClassOption,
    CharacterEffect,
    CharacterEffectOption,
    CharacterFeat,
    CharacterGear,
    CharacterGearSpecialAbility,
    CharacterLevel,
    CharacterRacialChoice,
    CharacterSkillRank,
    CharacterSpell,
    CharacterSpellPreparation,
    CharacterTrait,
    CharacterWand,
    User,
)
from ..occurrences import PlayedCharacter, refresh_played
from ..rules.ability_damage import add_ability_damage, heal_ability_damage_for_day, set_ability_damage
from ..rules.alignment import alignment_conflicts
from ..rules.companions import TrickPick
from ..rules.context import CharacterContext
from ..rules.class_options import (
    ability_ids_by_name,
    archetype_replaced_grant_ids,
    favored_class_bonus_race_choices,
    group_occurrence_levels,
    secondary_class_initial_pick_group_keys,
    weapon_choice_required_ability_ids,
)
from ..rules.favored_class_bonuses import pick_counts as favored_class_bonus_pick_counts
from ..rules.daily_limits import (
    record_usage,
    remaining_today,
    reset_all as reset_daily_limits,
    reset_spell_preparations,
)
from ..rules.effective_scores import full_effective_ability_scores
from ..rules.forms import is_form_effect
from ..rules.equipment_slots import OFF_HAND_SLOTS, SLOT_CATEGORY, SLOT_TO_ITEM_SLOT
from ..rules.feat_slots import (
    base_feat_count,
    class_bonus_feat_slot_count,
    race_grants_bonus_feat,
    secondary_class_suppressed_feat_count,
)
from ..rules.feats import DAILY_LIMITS as FEAT_DAILY_LIMITS
from ..rules.feats import KOSMOPOLIT
from ..rules.handlers import (
    COMPANION_EFFECT_IDS,
    EFFECT_OPTION_LIMITS,
    ON_END,
    POOL_COST_AT_ACTIVATION,
    TEMP_HP_GRANTS,
)
from ..rules.point_buy import ABILITY_KEYS, spent_points
from ..rules.progression import ability_mod, effective_ability_scores, is_valid_rolled_hit_points, max_hit_points
from ..rules.skill_points import background_skill_points_total, race_grants_bonus_skill_point_per_level
from ..rules.secondary_class import secondary_granted_ability_ids_and_levels
from ..rules.spells import (
    arcane_prepared_budget,
    arcane_prepared_overflows_budget,
    bonus_known_spell_slot,
    consume_spontaneous_slot,
    find_open_spontaneous_grade,
    granted_option_choice_spells,
    granted_spell_grades,
    granted_spell_ids_for_choices,
    known_grades,
    remaining_spontaneous_slots_by_grade,
    spontaneous_grade_overflow,
    spontaneous_known_budget,
    total_spell_slots,
)
from ..rules.materials import item_kind as material_item_kind
from ..rules.weapon_abilities import is_togglable
from ..rules.item_value import cp_to_coins, gp_to_cp
from ..schemas.character import (
    AbilityDamageUpdate,
    AdvanceTime,
    AlignmentUpdate,
    CompanionArchetypeUpdate,
    CompanionCreate,
    CompanionTricksUpdate,
    CharacterCreate,
    CharacterRead,
    CharacterUpdate,
    ClassSelection,
    CoinsUpdate,
    CustomAfflictionCreate,
    EffectActivate,
    EffectRead,
    EffectSaveResult,
    FeatSelection,
    GearSelection,
    GearUpdate,
    HpAdjust,
    LevelUp,
    RoleUpdate,
    SkillRankSelection,
    SlotUpdate,
    WandCreate,
    SpellbookAdd,
    SpellPrepare,
)
from .races import race_ability_score_mods, race_has_flex, resolve_alt_trait, resolve_flex_ability_id

router = APIRouter(prefix="/api/characters", tags=["characters"])
# Everything that happens in play. Mounted below for characters and in
# `occurrences.py` for a campaign's NPCs and monsters, so these endpoints may
# only change state an `Occurrence` has for itself.
play_router = APIRouter()

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "fixtures"


def _class_def(class_name: str) -> dict | None:
    """Rules content (archetypes/skill points/...) for a root class, straight
    from `classes.json` — `BaseClass` only carries identity plus the
    structural bits (hit_dice, arch_class_of) that need a real FK. Option
    groups are no longer read from here — see `_validate_options`."""
    classes = json.loads((FIXTURES_DIR / "classes.json").read_text(encoding="utf-8"))
    return next((c for c in classes if c["name"] == class_name), None)


def _choice_ids_by_name(db: Session, base_class_id: UUID, choice_names: Iterable[str]) -> set[UUID]:
    """Resolves option-choice names (e.g. `selection.options['heilfokus']`,
    `['Wunden heilen']`) to their `BaseClassOptionChoice.id`s, scoped to this
    class's own option groups. Unknown names simply don't resolve (matches
    the existing `choice_row is not None` tolerance used when these get
    persisted as `CharacterClassOption` rows elsewhere in this module)."""
    choice_names = list(choice_names)
    if not choice_names:
        return set()
    return set(
        db.scalars(
            select(BaseClassOptionChoice.id)
            .join(BaseClassOptionGroup, BaseClassOptionGroup.id == BaseClassOptionChoice.group_id)
            .where(BaseClassOptionGroup.base_class_id == base_class_id, BaseClassOptionChoice.name.in_(choice_names))
        ).all()
    )


def resolve_root_class(db: Session, class_name: str, *, role: str = "player") -> BaseClass:
    """Resolves a submitted class_name to its root `BaseClass` row — what
    every `CharacterLevel` for this class-taken points at. An NPC class
    (Krieger) only resolves for a `role` other than "player". Written as its own
    function (not inlined in `create_character`) so a future level-up
    endpoint can reuse it per new level, not just at creation."""
    root = db.scalar(select(BaseClass).where(BaseClass.name == class_name, BaseClass.arch_class_of.is_(None)))
    # The companion pseudo class ("Tiergefährte") is never a player's class.
    if root is None or root.is_companion_class or root.creature_type is not None or (root.is_npc_class and role == "player"):
        raise HTTPException(status_code=422, detail="Unknown class_name")
    return root


def resolve_archetype(db: Session, root: BaseClass, archetype_name: str) -> BaseClass:
    """Resolves a named archetype to its `BaseClass` row, scoped to `root` —
    zero or more of these can apply to one class-taken (see `CharacterClass`),
    unlike the root itself."""
    variant = db.scalar(select(BaseClass).where(BaseClass.name == archetype_name, BaseClass.arch_class_of == root.id))
    if variant is None:
        raise HTTPException(status_code=422, detail=f"Unknown archetype '{archetype_name}' for class '{root.name}'")
    return variant


def _resolve_casting_ability(root: BaseClass, archetypes: list[BaseClass]) -> str | None:
    """The casting ability actually in effect for this class-taken: an
    archetype's own `casting_ability` when it sets one (Hexe's Narbiger
    Hexendoktor casts on KO instead of IN — see `BaseClass.
    effective_casting_ability`), else the root's. Mirrors that model
    property but works off already-loaded rows instead of triggering a
    fresh `.root`/lazy-load traversal per spell-budget check."""
    for archetype in archetypes:
        if archetype.casting_ability is not None:
            return archetype.casting_ability
    return root.casting_ability


def _skill_points_total(
    classes: list[ClassSelection], roots: list[BaseClass], int_mod: int, race_bonus_per_level: int = 0
) -> int:
    """Mirrors the frontend's `skillPointsTotal` (creationCalculations.ts):
    per class-taken, max(1, class's base skill points + INT modifier) times
    the levels taken in it, summed across all classes. `roots` is
    index-aligned with `classes` (both come from the same `zip` elsewhere in
    this module) — `BaseClass.skill_points_base`, not `classes.json`, is the
    source of truth now. `race_bonus_per_level` (e.g. Human's "Geschult") is
    a flat extra rank per *character* level, not per class-taken — see
    `rules/skill_points.py`."""
    total = 0
    total_level = 0
    for selection, root in zip(classes, roots):
        total += max(1, root.skill_points_base + int_mod) * selection.level
        total_level += selection.level
    return total + race_bonus_per_level * total_level


def _skill_ranks_exceed_budget(
    db: Session,
    skill_ranks: list[SkillRankSelection],
    regular_budget: int,
    background_budget: int,
    use_background_skills: bool,
) -> bool:
    """Whether `skill_ranks` (already validated as real skill ids by the
    caller) spends more than is available. Without `use_background_skills`,
    this is the original single-pool check (`background_budget` unused).
    With it on, ranks in `BaseSkill.is_background` skills draw from
    `background_budget` first; only the overflow beyond it — plus every rank
    in a non-background skill — competes for `regular_budget`.
    `background_budget` itself has no independent cap beyond that overflow
    rule: background points that go unspent are simply lost, and they can
    never cover a non-background skill (http://prd.
    5footstep.de/Alternativregeln/Fertigkeiten/Hintergrundfertigkeiten).
    Budget pools are per base skill, not per specialization — two
    specializations of the same `has_specialization` skill draw from the
    same pool, same as two plain skills would."""
    if not use_background_skills:
        return sum(selection.ranks for selection in skill_ranks) > regular_budget

    background_ids = set(db.scalars(select(BaseSkill.id).where(BaseSkill.is_background.is_(True))).all())
    background_spent = sum(selection.ranks for selection in skill_ranks if selection.skill_id in background_ids)
    regular_spent = sum(selection.ranks for selection in skill_ranks if selection.skill_id not in background_ids)
    overflow = max(0, background_spent - background_budget)
    return regular_spent + overflow > regular_budget


def _feat_max(
    db: Session,
    race_id: UUID,
    classes: list[ClassSelection],
    replaced_ability_ids: set[UUID],
    secondary_base_class_id: UUID | None = None,
) -> int:
    """Base feat progression plus bonus feat slots granted by race or class,
    resolved from real data rather than a hardcoded class name — see
    `rules/feat_slots.py`. Mirrors the frontend's `featMax`
    (creationCalculations.ts).

    `secondary_base_class_id` (the Sekundärklasse alternate rule,
    `models/character.py`'s column of the same name) replaces the talent a
    character would otherwise get on total level 3/7/11/15/19 with a
    Sekundärklasse feature instead — `None` (not using the rule) is a no-op,
    same as every other optional source here."""
    total_level = sum(selection.level for selection in classes)
    max_feats = base_feat_count(total_level)

    if race_grants_bonus_feat(db, race_id, replaced_ability_ids):
        max_feats += 1

    max_feats += class_bonus_feat_slot_count(db, classes)

    if secondary_base_class_id is not None:
        max_feats -= secondary_class_suppressed_feat_count(total_level)

    return max_feats


def _validate_feat_sub_choice(
    db: Session,
    feat: BaseFeat,
    selection: FeatSelection,
    known_spell_schools: set[str],
    natural_attack_names: Iterable[str] = (),
) -> None:
    """Enforces `BaseFeat.sub_choice_type` against one submitted
    `FeatSelection` (roadmap.md's "Talent-Sub-Wahl-Schema") — which of
    `chosen_weapon_id`/`chosen_skill_id`/`chosen_spell_school`/
    `chosen_manifestation` must be set, and what it must resolve against,
    depends on the feat itself, so this can't live in the schema layer
    (`FeatSelection.at_most_one_sub_choice` only checks that at most one is
    set at all, not which one is required)."""
    sub_choice_type = feat.sub_choice_type
    if sub_choice_type is None:
        if (
            selection.chosen_weapon_id
            or selection.chosen_skill_id
            or selection.chosen_skill_id_2
            or selection.chosen_spell_school
            or selection.chosen_manifestation
        ):
            raise HTTPException(status_code=422, detail=f"'{feat.name}' does not take a sub-choice")
        return

    if sub_choice_type == "weapon":
        if selection.chosen_weapon_id is None:
            raise HTTPException(status_code=422, detail=f"'{feat.name}' requires a chosen_weapon_id")
        weapon = db.get(BaseItem, selection.chosen_weapon_id)
        if weapon is None or weapon.category != "weapon":
            raise HTTPException(status_code=422, detail=f"chosen_weapon_id for '{feat.name}' is not a known weapon")
    elif sub_choice_type == "skill":
        if selection.chosen_skill_id is None:
            raise HTTPException(status_code=422, detail=f"'{feat.name}' requires a chosen_skill_id")
        if db.get(BaseSkill, selection.chosen_skill_id) is None:
            raise HTTPException(status_code=422, detail=f"chosen_skill_id for '{feat.name}' is not a known skill")
    elif sub_choice_type == "skill_pair":
        if selection.chosen_skill_id is None or selection.chosen_skill_id_2 is None:
            raise HTTPException(
                status_code=422, detail=f"'{feat.name}' requires chosen_skill_id and chosen_skill_id_2"
            )
        skill_1 = db.get(BaseSkill, selection.chosen_skill_id)
        skill_2 = db.get(BaseSkill, selection.chosen_skill_id_2)
        if skill_1 is None or skill_2 is None:
            raise HTTPException(
                status_code=422, detail=f"chosen_skill_id/chosen_skill_id_2 for '{feat.name}' must be known skills"
            )
        # Kosmopolit-specific restriction (Expertenregeln S. 163: "zwei
        # intelligenz-, weisheits- oder charismabasierte Fertigkeiten") —
        # not a generic property of the "skill_pair" shape itself, so gated
        # on this feat's own id rather than applied to every sub_choice_type
        # == "skill_pair" feat that might exist in the future.
        if feat.id == KOSMOPOLIT and (skill_1.ability not in ("IN", "WE", "CH") or skill_2.ability not in ("IN", "WE", "CH")):
            raise HTTPException(
                status_code=422,
                detail=f"chosen_skill_id/chosen_skill_id_2 for '{feat.name}' must be "
                "intelligence/wisdom/charisma-based skills",
            )
    elif sub_choice_type == "spell_school":
        if selection.chosen_spell_school is None:
            raise HTTPException(status_code=422, detail=f"'{feat.name}' requires a chosen_spell_school")
        if selection.chosen_spell_school not in known_spell_schools:
            raise HTTPException(
                status_code=422, detail=f"chosen_spell_school for '{feat.name}' is not a known spell school"
            )
    elif sub_choice_type == "natural_attack":
        # The attack's name, stored in `chosen_manifestation` (a free-text
        # named pick, like a manifestation, just from the character's own
        # natural attacks instead of a list on the feat).
        if selection.chosen_manifestation is None:
            raise HTTPException(status_code=422, detail=f"'{feat.name}' requires a chosen natural attack")
        if selection.chosen_manifestation not in natural_attack_names:
            raise HTTPException(
                status_code=422, detail=f"'{selection.chosen_manifestation}' is not one of this character's natural attacks"
            )
    elif sub_choice_type == "manifestation":
        if selection.chosen_manifestation is None:
            raise HTTPException(status_code=422, detail=f"'{feat.name}' requires a chosen_manifestation")
        if selection.chosen_manifestation not in (feat.manifestation_options or []):
            raise HTTPException(
                status_code=422, detail=f"chosen_manifestation for '{feat.name}' is not one of its manifestations"
            )


def _validate_skill_specialization(db: Session, skill: BaseSkill, selection: SkillRankSelection) -> None:
    """Enforces `BaseSkill.has_specialization` against one submitted
    `SkillRankSelection` — same "catalog data declares what's needed, this
    checks the submission against it" split as `_validate_feat_sub_choice`,
    sized for skills' one sub-choice shape (a specialization, either a known
    `BaseSkillSpecialization` or free text)."""
    if not skill.has_specialization:
        if selection.specialization_id is not None or selection.custom_specialization is not None:
            raise HTTPException(status_code=422, detail=f"'{skill.name}' does not take a specialization")
        return

    if selection.specialization_id is None and selection.custom_specialization is None:
        raise HTTPException(status_code=422, detail=f"'{skill.name}' requires a specialization")
    if selection.specialization_id is not None:
        specialization = db.get(BaseSkillSpecialization, selection.specialization_id)
        if specialization is None or specialization.skill_id != skill.id:
            raise HTTPException(
                status_code=422, detail=f"specialization_id for '{skill.name}' is not a known specialization"
            )


def _validate_class_weapon_choice(db: Session, ability: BaseClassAbility, chosen_weapon_id: UUID | None) -> None:
    """Enforces `BaseClassAbility.requires_weapon_choice` against one entry
    in `CharacterCreate.class_weapon_choices` — same "catalog data declares
    what's needed" split as `_validate_trait_skill_choice`. Only ever called
    for ability ids `rules/class_options.py`'s `weapon_choice_required_ability_ids`
    already confirmed the character's classes grant, so `ability.
    requires_weapon_choice` is always `True` here in practice — no weapon-
    type restriction (martial/exotic only, per Kensai's actual text): same
    minimal-validation depth `_validate_feat_sub_choice`'s own weapon
    sub-choice already applies (any weapon, no category check)."""
    if chosen_weapon_id is None:
        raise HTTPException(status_code=422, detail=f"'{ability.name}' requires a class_weapon_choices entry")
    weapon = db.get(BaseItem, chosen_weapon_id)
    if weapon is None or weapon.category != "weapon":
        raise HTTPException(status_code=422, detail=f"chosen weapon for '{ability.name}' is not a known weapon")


def _validate_trait_skill_choice(db: Session, trait: BaseTrait, chosen_skill_id: UUID | None) -> None:
    """Enforces `BaseTrait.skill_choice_abilities` against one trait's entry in
    `CharacterCreate.trait_skill_choices` — same "catalog data declares what's
    needed, this checks the submission against it" split as
    `_validate_feat_sub_choice`, sized for traits' one sub-choice shape
    (a skill, restricted to its governing abilities) instead of feats' three."""
    if trait.skill_choice_abilities is None:
        if chosen_skill_id is not None:
            raise HTTPException(status_code=422, detail=f"'{trait.name}' does not take a sub-choice")
        return
    if chosen_skill_id is None:
        raise HTTPException(status_code=422, detail=f"'{trait.name}' requires a trait_skill_choices entry")
    skill = db.get(BaseSkill, chosen_skill_id)
    if skill is None or skill.ability not in trait.skill_choice_abilities:
        raise HTTPException(
            status_code=422,
            detail=f"chosen skill for '{trait.name}' must be a {'/'.join(trait.skill_choice_abilities)}-based skill",
        )


def _archetype_allows(choice: BaseClassOptionChoice, archetype_ids: set[UUID] | None) -> bool:
    """`BaseClassOptionChoice.only_for_archetype_ids`/`excluded_for_archetype_ids`
    against the root class's chosen archetypes — a choice an archetype
    doesn't allow is rejected like an unknown name."""
    chosen = {str(archetype_id) for archetype_id in archetype_ids or ()}
    if choice.only_for_archetype_ids is not None and not chosen & set(choice.only_for_archetype_ids):
        return False
    return not (choice.excluded_for_archetype_ids and chosen & set(choice.excluded_for_archetype_ids))


def _validate_options(
    db: Session,
    root: BaseClass,
    options: dict[str, list[str]],
    character_level: int,
    already_chosen_ids: set[UUID] | None = None,
    race_id: UUID | None = None,
    archetype_ids: set[UUID] | None = None,
) -> None:
    """Validates submitted option-group choices (e.g. Kleriker's `domain`)
    against `base_class_option_groups`/`base_class_option_choices` — real
    tables now (see `app/seed/class_option_seed.py`), not `classes.json`.
    `character_level` is the character's level *in this root class*
    (summed across every `ClassSelection` row for it, for creation; the
    receiving class's own new level, for a level-up) — checked against each
    submitted choice's `BaseClassOptionChoice.min_level` (e.g. Mystiker's
    Offenbarung choices each carry their own threshold; Kampfrauschkraft's
    "Innere Zähigkeit" needs Barbar 8). `None` means no threshold beyond the
    group's own grant level, so nothing to check.

    For a *recurring* group (`rules/class_options.py`'s `group_occurrence_levels`
    — Kampfrauschkraft, Trick, Offenbarung, ...) two more checks apply,
    2026-08-16: `character_level` must have reached the group's own earliest
    occurrence at all (a level-1 Entfesselter Barbar has zero Kampfrauschkraft
    occurrences yet, regardless of any individual choice's own `min_level`),
    and the submission can't exceed how many occurrences have actually been
    reached (a starting level-5 character gets 2 Kampfrauschkraft picks — the
    2nd/4th-level occurrences — not the group's lifetime `max_choices` of
    10). `/api/classes`' `occurrenceLevels` is this same function's output,
    used by `ClassStep.tsx` purely to decide what to render — this is the
    actual, server-side-enforced rule.

    `BaseClassOptionChoice.requires_choice_id` is checked 2026-08-16 against
    `already_chosen_ids` (this character's real, already-persisted choice
    ids across *every* group for this root class — empty/omitted for
    creation and for a brand-new class's initial level-up, where there's no
    persisted character yet) unioned with every choice submitted *in this
    same call*, resolved up front across all groups before any per-group
    check runs (order-independent, and correctly cross-group). Two real
    shapes both need this: same-group totem chains (Entfesselter Barbar's
    "Bestientotem" needing "Bestientotem, Schwächeres" already taken,
    `import_entfesselter_barbar.py`'s docstring) and cross-group gating
    (Hexenmeister's bloodline-power choices each requiring their bloodline's
    own choice from the *separate* `bloodline` group, per
    `models/character.py`'s `CharacterClassOption` docstring) — resolving
    `known_ids` globally rather than per group_key handles both the same
    way, and doesn't spuriously reject a valid bloodline-power pick just
    because its prerequisite lives in a different group. A single
    creation-time submission for a starting character past level 6 also
    legitimately contains both "Bestientotem, Schwächeres" and "Bestientotem"
    at once, with no persisted history to check against — the global,
    resolved-up-front `known_ids` set covers that self-consistency too.

    `race_id` (the character's own race, 2026-08-16) excludes any
    `BaseClassOptionChoice` scoped to a *different* race from
    `choices_by_name` entirely — e.g. Half-Orc's "Halb-Ork (Barbar)"
    favored-class-bonus choice never shows up as a legal name for a Human
    character, the same "Invalid choice" error path as a plain typo, no new
    error message needed. `None` (the default, used by every existing
    caller) only excludes choices that are themselves race-scoped; a choice
    with `race_id=None` (every non-favored-class-bonus choice today) is
    always included regardless.

    `archetype_ids` (2026-08-17) is this root class's already-chosen
    archetype `BaseClass` ids (empty/omitted when none chosen) — also
    filters choices scoped to archetypes (`_archetype_allows`), and is passed to
    `group_occurrence_levels` as `replaced_grant_ids`
    (`rules.class_options.archetype_replaced_grant_ids`) so an occurrence an
    archetype has swapped out (e.g. Ork's Narbiger Hexendoktor archetype
    replacing Hexe's level-1 "Hexerei" grant with its own Narbenschild) no
    longer counts as reached — a character with that archetype submitting a
    choice for that group at level 1 is rejected the same way as submitting
    one before the group's first *unreplaced* occurrence, instead of being
    silently accepted for a slot that was never actually granted. Mirrors
    `/api/classes`' `archetypeOptionOverrides`, which the creation/level-up
    UI applies for display so the two never drift."""
    groups = db.scalars(select(BaseClassOptionGroup).where(BaseClassOptionGroup.base_class_id == root.id)).all()
    groups_by_key = {group.key: group for group in groups}
    ability_ids_by_name_map = ability_ids_by_name(db)
    replaced_grant_ids = archetype_replaced_grant_ids(db, archetype_ids or set())

    # First pass: resolve every group's real choice rows and validate that
    # the group/choice names themselves exist, building one global
    # known-choice-id set across every group in this submission before any
    # requires_choice_id check runs (see docstring above for why this must
    # be global and order-independent, not per-group or per-iteration).
    choices_by_name_by_group: dict[str, dict[str, BaseClassOptionChoice]] = {}
    known_ids = set(already_chosen_ids or set())
    for group_key, choices in options.items():
        group = groups_by_key.get(group_key)
        if group is None:
            raise HTTPException(status_code=422, detail=f"Unknown option group '{group_key}' for {root.name}")
        race_filter = (
            BaseClassOptionChoice.race_id.is_(None)
            if race_id is None
            else (BaseClassOptionChoice.race_id.is_(None) | (BaseClassOptionChoice.race_id == race_id))
        )
        choices_by_name = {
            choice.name: choice
            for choice in db.scalars(
                select(BaseClassOptionChoice).where(BaseClassOptionChoice.group_id == group.id, race_filter)
            ).all()
            if _archetype_allows(choice, archetype_ids)
        }
        choices_by_name_by_group[group_key] = choices_by_name
        for choice in choices:
            choice_row = choices_by_name.get(choice)
            if choice_row is None:
                raise HTTPException(
                    status_code=422, detail=f"Invalid choice '{choice}' for option group '{group_key}'"
                )
            known_ids.add(choice_row.id)

    for group_key, choices in options.items():
        group = groups_by_key[group_key]
        choices_by_name = choices_by_name_by_group[group_key]
        if len(choices) > group.max_choices:
            raise HTTPException(status_code=422, detail=f"Too many choices for option group '{group_key}'")
        occurrence_levels = group_occurrence_levels(
            db, group, ability_ids_by_name_map, replaced_grant_ids=replaced_grant_ids
        )
        if occurrence_levels and choices:
            reached = [level for level in occurrence_levels if level <= character_level]
            if not reached:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"Option group '{group_key}' isn't available until {root.name} level "
                        f"{occurrence_levels[0]} (currently {character_level})"
                    ),
                )
            if len(choices) > len(reached):
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"Too many choices for option group '{group_key}': {len(reached)} occurrence(s) reached "
                        f"at {root.name} level {character_level}, {len(choices)} submitted"
                    ),
                )
        for choice in choices:
            choice_row = choices_by_name[choice]
            if choice_row.min_level is not None and character_level < choice_row.min_level:
                raise HTTPException(
                    status_code=422,
                    detail=f"'{choice}' requires {root.name} level {choice_row.min_level} (currently {character_level})",
                )
            if choice_row.requires_choice_id is not None and choice_row.requires_choice_id not in known_ids:
                prerequisite = db.get(BaseClassOptionChoice, choice_row.requires_choice_id)
                prerequisite_name = prerequisite.name if prerequisite is not None else None
                raise HTTPException(
                    status_code=422,
                    detail=f"'{choice}' requires '{prerequisite_name}' to be taken first",
                )
        _check_exclusions(db, group, [choices_by_name[choice] for choice in choices], already_chosen_ids)


def _check_exclusions(
    db: Session,
    group: BaseClassOptionGroup,
    submitted: list[BaseClassOptionChoice],
    already_chosen_ids: set[UUID] | None,
) -> None:
    """`BaseClassOptionChoice.exclusion_keys`: no two picks of `group` —
    submitted in this call or already persisted — may share a key (a
    Kleriker's Unterdomäne der Asche excludes the Domäne des Feuers and the
    Unterdomäne des Rauches)."""
    persisted = [
        row
        for row in (db.get(BaseClassOptionChoice, choice_id) for choice_id in already_chosen_ids or ())
        if row is not None and row.group_id == group.id
    ]
    picks = persisted + [row for row in submitted if row.id not in {p.id for p in persisted}]
    for index, first in enumerate(picks):
        for second in picks[index + 1 :]:
            if set(first.exclusion_keys or ()) & set(second.exclusion_keys or ()):
                raise HTTPException(
                    status_code=422,
                    detail=f"'{first.name}' and '{second.name}' can't be combined in option group '{group.key}'",
                )


def _check_alignment(
    alignment: str | None,
    roots: Iterable[BaseClass],
    *,
    required: bool,
    archetypes_by_root_id: dict[UUID, list[BaseClass]] | None = None,
) -> None:
    """Rejects an alignment that doesn't fit one of `roots`' own
    `BaseClass.allowed_alignments` (Paladin: LG; Druide: any neutral
    component), or a chosen archetype's own list where it sets one
    (`alignment_conflicts`). `required=False` lets a character with no
    alignment at all through — the case for every legacy character created
    before alignment existed (`Character.alignment`'s docstring), which must
    still be able to level up; creation always passes `required=True`."""
    if alignment is None and not required:
        return
    conflicts = alignment_conflicts(alignment, roots, archetypes_by_root_id)
    if conflicts:
        if alignment is None:
            detail = f"Alignment required — {', '.join(conflicts)} restricts it"
        else:
            detail = f"Alignment '{alignment}' isn't allowed for {', '.join(conflicts)}"
        raise HTTPException(status_code=422, detail=detail)


def _check_user(db: Session, role: str, user_id: UUID | None) -> None:
    """A player character belongs to an existing user, an NPC to nobody."""
    if role == "player" and (user_id is None or db.get(User, user_id) is None):
        raise HTTPException(status_code=422, detail="Unknown user_id")
    if role != "player" and user_id is not None:
        raise HTTPException(status_code=422, detail="An NPC doesn't belong to a user")


@router.post("", response_model=CharacterRead, status_code=201)
def create_character(body: CharacterCreate, db: Annotated[Session, Depends(get_db)]) -> Character:
    _check_user(db, body.role, body.user_id)
    race = db.get(BaseRace, body.race_id)
    if race is None or race.companion_kind is not None:
        raise HTTPException(status_code=422, detail="Unknown race_id")

    roots = [resolve_root_class(db, selection.class_name, role=body.role) for selection in body.classes]
    chosen_archetypes_by_root_id: dict[UUID, list[BaseClass]] = {}
    for selection, root in zip(body.classes, roots):
        chosen_archetypes_by_root_id.setdefault(root.id, []).extend(
            resolve_archetype(db, root, name) for name in selection.archetypes
        )
    _check_alignment(body.alignment, roots, required=True, archetypes_by_root_id=chosen_archetypes_by_root_id)

    # Sekundärklasse alternate rule (`rules/secondary_class.py`) — resolved
    # up front, same as every other root class, so it can feed `_feat_max`
    # below. RAW is explicit that a character never takes real levels in
    # their own Sekundärklasse (see `BaseSecondaryClassAbilityGrant`'s
    # docstring), so naming one of `body.classes`' own roots here is
    # rejected rather than silently ignored.
    secondary_base_class_id: UUID | None = None
    secondary_root: BaseClass | None = None
    if body.secondary_class_name is not None:
        secondary_root = resolve_root_class(db, body.secondary_class_name)
        if any(root.id == secondary_root.id for root in roots):
            raise HTTPException(
                status_code=422,
                detail="secondary_class_name can't be one of this character's own primary/multiclassed classes",
            )
        secondary_base_class_id = secondary_root.id
    elif body.secondary_class_options:
        raise HTTPException(status_code=422, detail="secondary_class_options requires secondary_class_name")

    # `secondary_class_options` may only fill groups this class's Sekundärklasse
    # track actually owes a pick for immediately at 1st level (`BaseClassOptionGroup.
    # is_secondary_class_initial_pick`, e.g. Hexenmeister's `bloodline`) — a
    # milestone-tied group (e.g. Kleriker's `domain`, due at the 3rd-level
    # milestone, not up front) isn't a legal key here at all. `character_level=1`
    # is hardcoded, not the character's real total level: this pick is always due
    # at 1st level regardless, per RAW (see that column's docstring).
    if secondary_root is not None and body.secondary_class_options:
        allowed_keys = secondary_class_initial_pick_group_keys(db, secondary_root.id)
        unknown_keys = sorted(set(body.secondary_class_options) - allowed_keys)
        if unknown_keys:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Option group(s) {unknown_keys} aren't due immediately when picking "
                    f"{secondary_root.name} as a Sekundärklasse"
                ),
            )
        _validate_options(db, secondary_root, body.secondary_class_options, character_level=1, race_id=body.race_id)

    # The root of the first submitted class is favored by default — matches
    # the class picker's row order, not something the wizard asks for yet
    # (see `character.class_memberships` below, where this is persisted).
    favored_root_id = roots[0].id
    archetypes_per_selection = [
        [resolve_archetype(db, root, name) for name in selection.archetypes]
        for selection, root in zip(body.classes, roots)
    ]
    # For _resolve_casting_ability below (arcane-prepared spellbook budget) -
    # keyed by root id since that's how body.spell_ids addresses a class.
    archetypes_by_root_id: dict[UUID, list[BaseClass]] = {
        root.id: archetypes for root, archetypes in zip(roots, archetypes_per_selection)
    }

    level_by_root_id: dict[UUID, int] = {}
    for selection, root in zip(body.classes, roots):
        level_by_root_id[root.id] = level_by_root_id.get(root.id, 0) + selection.level

    # For the spell-pick validation below (a class option choice, e.g.
    # Mystiker's heilfokus, may grant spells for free - those must be
    # rejected as a manual pick, same as arcane-prepared's mandatory grade-0
    # spells already are, or two CharacterSpell rows for the same spell
    # would collide on that table's uniqueness constraint at commit time).
    options_by_root_id: dict[UUID, dict[str, list[str]]] = {}
    for selection, root in zip(body.classes, roots):
        merged = options_by_root_id.setdefault(root.id, {})
        for group_key, choices in selection.options.items():
            merged.setdefault(group_key, []).extend(choices)

    for selection, root, archetypes in zip(body.classes, roots, archetypes_per_selection):
        _validate_options(
            db,
            root,
            selection.options,
            level_by_root_id[root.id],
            race_id=body.race_id,
            archetype_ids={a.id for a in archetypes},
        )

    if spent_points(body.ability_scores) > body.point_budget:
        raise HTTPException(status_code=422, detail="Ability scores exceed the chosen point-buy budget")

    has_flex = race_has_flex(db, body.race_id)
    if has_flex and body.flex_ability is None:
        raise HTTPException(status_code=422, detail="This race requires choosing a flex ability bonus")
    if not has_flex and body.flex_ability is not None:
        raise HTTPException(status_code=422, detail="This race does not grant a flex ability bonus")

    flex_ability_id = None
    if body.flex_ability is not None:
        flex_ability_id = resolve_flex_ability_id(db, body.race_id, body.flex_ability)
        if flex_ability_id is None:
            raise HTTPException(status_code=422, detail="Unknown flex_ability for this race")

    alt_trait_ability_ids: list[UUID] = []
    seen_replaced_ability_ids: set[UUID] = set()
    for trait_name in body.alt_traits:
        resolved = resolve_alt_trait(db, body.race_id, trait_name)
        if resolved is None:
            raise HTTPException(status_code=422, detail=f"Unknown alt_trait '{trait_name}' for this race")
        ability_id, replaces = resolved
        if replaces & seen_replaced_ability_ids:
            raise HTTPException(
                status_code=422, detail=f"alt_trait '{trait_name}' conflicts with another chosen alt_trait"
            )
        seen_replaced_ability_ids |= replaces
        alt_trait_ability_ids.append(ability_id)

    total_level = sum(selection.level for selection in body.classes)

    # Player-entered HP roll for every level except the character's very
    # first (always maxed automatically) - see CharacterCreate.hit_points.
    # Also tracks which levels fall in the favored class (every level of a
    # `ClassSelection` whose root is `favored_root_id`), for the
    # favored_class_bonus validation right below.
    hit_dice_by_level: dict[int, int] = {}
    favored_levels: set[int] = set()
    running_level_for_hit_dice = 0
    for selection, root in zip(body.classes, roots):
        for _ in range(selection.level):
            running_level_for_hit_dice += 1
            hit_dice_by_level[running_level_for_hit_dice] = root.hit_dice
            if root.id == favored_root_id:
                favored_levels.add(running_level_for_hit_dice)

    submitted_hit_points: dict[int, int] = {}
    for level_str, value in body.hit_points.items():
        try:
            level_num = int(level_str)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"Invalid hit_points level '{level_str}'") from exc
        submitted_hit_points[level_num] = value

    if set(submitted_hit_points) != set(range(2, total_level + 1)):
        raise HTTPException(
            status_code=422, detail=f"hit_points must include exactly one entry for each of levels 2..{total_level}"
        )
    for level_num, value in submitted_hit_points.items():
        hit_dice = hit_dice_by_level[level_num]
        if not is_valid_rolled_hit_points(hit_dice, value):
            raise HTTPException(
                status_code=422, detail=f"hit_points for level {level_num} must be between 1 and {hit_dice}"
            )

    # Player-chosen favored-class bonus per favored-class level — same
    # "hp"/"skill"/race-scoped-alternate values `level_up_character` accepts
    # for `LevelUp.favored_class_bonus`, see CharacterCreate.favored_class_bonus.
    submitted_favored_bonus: dict[int, str] = {}
    for level_str, value in body.favored_class_bonus.items():
        try:
            level_num = int(level_str)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"Invalid favored_class_bonus level '{level_str}'") from exc
        submitted_favored_bonus[level_num] = value

    if set(submitted_favored_bonus) != favored_levels:
        raise HTTPException(
            status_code=422,
            detail=(
                "favored_class_bonus must include exactly one entry for each favored-class level "
                f"({sorted(favored_levels)})"
            ),
        )
    # "hp"/"skill" are real `BaseClassOptionChoice` rows too now (every root
    # class's own `favored_class_bonus` group, `race_id=None` -
    # `add_generic_favored_class_bonus_choices.py`), so this one lookup
    # covers every legal value uniformly - no separate literal check needed.
    favored_choice_by_name = {
        choice.name: choice for choice in favored_class_bonus_race_choices(db, favored_root_id, body.race_id)
    }
    for level_num, value in submitted_favored_bonus.items():
        if value not in favored_choice_by_name:
            raise HTTPException(
                status_code=422, detail=f"Invalid favored_class_bonus '{value}' for level {level_num}"
            )

    # Player-chosen ability score increase per 4th character level — see
    # CharacterCreate.ability_increases's own docstring.
    required_ability_increase_levels = set(range(4, total_level + 1, 4))
    submitted_ability_increases: dict[int, str] = {}
    for level_str, value in body.ability_increases.items():
        try:
            level_num = int(level_str)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"Invalid ability_increases level '{level_str}'") from exc
        submitted_ability_increases[level_num] = value

    if set(submitted_ability_increases) != required_ability_increase_levels:
        raise HTTPException(
            status_code=422,
            detail=(
                "ability_increases must include exactly one entry for every 4th character level "
                f"({sorted(required_ability_increase_levels)})"
            ),
        )
    for level_num, value in submitted_ability_increases.items():
        if value not in ABILITY_KEYS:
            raise HTTPException(
                status_code=422, detail=f"Invalid ability_increases ability '{value}' for level {level_num}"
            )

    # Ability increases are permanent, retroactive base-score bumps (PF1e —
    # see level_up_character's own comment on why skill points aren't
    # 3.5e's non-retroactive exception), counted into every effective-score
    # computation below. Stored only on their level rows
    # (`CharacterLevel.ability_increase`); the base columns keep the
    # point-buy scores (`Character.ability_scores` adds the two).
    ability_scores = dict(body.ability_scores)
    for value in submitted_ability_increases.values():
        ability_scores[value] = ability_scores.get(value, 0) + 1

    race_mods = race_ability_score_mods(db, body.race_id)
    effective_scores = effective_ability_scores(ability_scores, race_mods, body.flex_ability)

    def _effective_ability_mod(ability: str) -> int:
        return ability_mod(effective_scores[ability])

    if body.skill_ranks:
        skills_by_id = {skill.id: skill for skill in db.scalars(select(BaseSkill)).all()}
        for selection in body.skill_ranks:
            skill = skills_by_id.get(selection.skill_id)
            if skill is None:
                raise HTTPException(status_code=422, detail=f"Unknown skill id '{selection.skill_id}'")
            _validate_skill_specialization(db, skill, selection)
            if selection.ranks > total_level:
                raise HTTPException(status_code=422, detail=f"Ranks for skill '{skill.name}' exceed character level")

        race_skill_bonus = 1 if race_grants_bonus_skill_point_per_level(db, body.race_id, seen_replaced_ability_ids) else 0
        favored_skill_bonus_total = sum(1 for value in submitted_favored_bonus.values() if value == "skill")
        budget = _skill_points_total(body.classes, roots, _effective_ability_mod("IN"), race_skill_bonus) + favored_skill_bonus_total
        background_budget = background_skill_points_total(total_level) if body.use_background_skills else 0
        if _skill_ranks_exceed_budget(db, body.skill_ranks, budget, background_budget, body.use_background_skills):
            raise HTTPException(status_code=422, detail="Skill ranks exceed available skill points")

    if body.feats:
        max_feats = _feat_max(db, body.race_id, body.classes, seen_replaced_ability_ids, secondary_base_class_id)
        if len(body.feats) > max_feats:
            raise HTTPException(status_code=422, detail="Too many feats chosen for character level")
        selected_feat_ids = {selection.feat_id for selection in body.feats}
        feats_by_id = {
            feat.id: feat for feat in db.scalars(select(BaseFeat).where(BaseFeat.id.in_(selected_feat_ids))).all()
        }
        known_spell_schools = set(db.scalars(select(BaseSpell.school).distinct()).all())
        for selection in body.feats:
            feat = feats_by_id.get(selection.feat_id)
            if feat is None:
                raise HTTPException(status_code=422, detail=f"Unknown feat id '{selection.feat_id}'")
            _validate_feat_sub_choice(db, feat, selection, known_spell_schools)

    if body.trait_ids:
        traits_by_id = {
            trait.id: trait for trait in db.scalars(select(BaseTrait).where(BaseTrait.id.in_(body.trait_ids))).all()
        }
        for trait_id in body.trait_ids:
            if trait_id not in traits_by_id:
                raise HTTPException(status_code=422, detail=f"Unknown trait id '{trait_id}'")
        areas = [traits_by_id[trait_id].area for trait_id in body.trait_ids]
        if len(set(areas)) != len(areas):
            raise HTTPException(status_code=422, detail="trait_ids must not include two traits from the same area")
        for trait_id in body.trait_ids:
            _validate_trait_skill_choice(db, traits_by_id[trait_id], body.trait_skill_choices.get(str(trait_id)))

    stray_trait_skill_choices = set(body.trait_skill_choices) - {str(trait_id) for trait_id in body.trait_ids}
    if stray_trait_skill_choices:
        raise HTTPException(status_code=422, detail="trait_skill_choices references a trait not in trait_ids")

    required_weapon_choice_ability_ids = weapon_choice_required_ability_ids(db, body.classes)
    weapon_choice_abilities_by_id = {
        ability.id: ability
        for ability in db.scalars(
            select(BaseClassAbility).where(BaseClassAbility.id.in_(required_weapon_choice_ability_ids))
        ).all()
    }
    for ability_id in required_weapon_choice_ability_ids:
        _validate_class_weapon_choice(
            db, weapon_choice_abilities_by_id[ability_id], body.class_weapon_choices.get(str(ability_id))
        )
    stray_class_weapon_choices = set(body.class_weapon_choices) - {
        str(ability_id) for ability_id in required_weapon_choice_ability_ids
    }
    if stray_class_weapon_choices:
        raise HTTPException(
            status_code=422, detail="class_weapon_choices references an ability this character isn't granted"
        )

    if body.spell_ids:
        for base_class_id_str, spell_ids in body.spell_ids.items():
            try:
                base_class_id = UUID(base_class_id_str)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=f"Invalid base_class_id '{base_class_id_str}'") from exc
            class_level = level_by_root_id.get(base_class_id)
            if class_level is None:
                raise HTTPException(status_code=422, detail="spell_ids references a class this character isn't taking")
            root = next(r for r in roots if r.id == base_class_id)

            class_def = _class_def(root.name) or {}
            spell_type = class_def.get("spellType", "none")
            if spell_type not in ("spontaneous", "arcane-prepared"):
                raise HTTPException(status_code=422, detail=f"{root.name} has no known-spell list to choose from")

            grade_by_spell_id = {
                row.spell_id: row.grade
                for row in db.scalars(
                    select(BaseClassSpell).where(
                        BaseClassSpell.base_class_id == root.effective_spell_list_class_id
                    )
                ).all()
            }
            for spell_id in spell_ids:
                if spell_id not in grade_by_spell_id:
                    raise HTTPException(status_code=422, detail=f"Spell not on {root.name}'s spell list")

            chosen_option_names = [name for names in options_by_root_id.get(base_class_id, {}).values() for name in names]
            chosen_choice_ids = _choice_ids_by_name(db, base_class_id, chosen_option_names)
            granted_spell_ids = granted_spell_ids_for_choices(db, base_class_id, chosen_choice_ids, class_level)
            for spell_id in spell_ids:
                if spell_id in granted_spell_ids:
                    raise HTTPException(
                        status_code=422, detail=f"Spell already known automatically for {root.name}"
                    )

            # A favored-class-bonus pick of "Halb-Ork (Mystiker)"/"Katzenvolk
            # (Mystiker)"/"Ork (Hexe)"/"Elf (Hexe)" grants one extra known
            # spell per level it's taken (`rules/spells.py`'s
            # `bonus_known_spell_slot` docstring on why creation sums across
            # every submitted level here — safe only because this whole
            # request is one atomic transaction, unlike level-up).
            bonus_available = sum(
                1 for value in submitted_favored_bonus.values() if bonus_known_spell_slot(root.name, value)
            )
            accessible_grades_for_bonus = known_grades(db, base_class_id, class_level)
            bonus_cap_grade = max(accessible_grades_for_bonus) - 1 if accessible_grades_for_bonus else -1

            if spell_type == "spontaneous":
                budget = spontaneous_known_budget(db, base_class_id, class_level)
                picked_by_grade: dict[int, int] = {}
                for spell_id in spell_ids:
                    grade = grade_by_spell_id[spell_id]
                    picked_by_grade[grade] = picked_by_grade.get(grade, 0) + 1
                overflow_grade = spontaneous_grade_overflow(
                    picked_by_grade, {}, budget, {}, bonus_cap_grade, bonus_available
                )
                if overflow_grade is not None:
                    raise HTTPException(
                        status_code=422, detail=f"Too many grade {overflow_grade} spells known for {root.name}"
                    )
            else:  # arcane-prepared
                mandatory_grade0 = {sid for sid, grade in grade_by_spell_id.items() if grade == 0}
                submitted = set(spell_ids)
                if not mandatory_grade0.issubset(submitted):
                    raise HTTPException(
                        status_code=422, detail=f"{root.name}'s spellbook must include all grade-0 spells"
                    )
                non_grade0 = submitted - mandatory_grade0
                for spell_id in non_grade0:
                    if grade_by_spell_id[spell_id] not in accessible_grades_for_bonus:
                        raise HTTPException(
                            status_code=422, detail=f"Grade {grade_by_spell_id[spell_id]} not yet accessible for {root.name}"
                        )
                casting_ability = _resolve_casting_ability(root, archetypes_by_root_id.get(base_class_id, []))
                casting_ability_mod = _effective_ability_mod(casting_ability) if casting_ability else 0
                budget = arcane_prepared_budget(class_level, casting_ability_mod)
                if arcane_prepared_overflows_budget(
                    0, (grade_by_spell_id[sid] for sid in non_grade0), budget, 0, bonus_cap_grade, bonus_available
                ):
                    raise HTTPException(status_code=422, detail=f"Too many spells chosen for {root.name}'s spellbook")

    gear_cost_cp = 0
    if body.gear:
        prices = dict(db.execute(select(BaseItem.id, BaseItem.price)).all())
        for selection in body.gear:
            if selection.item_id not in prices:
                raise HTTPException(status_code=422, detail=f"Unknown item id '{selection.item_id}'")
            gear_cost_cp += gp_to_cp(prices[selection.item_id] or 0) * selection.quantity
    start_coins = cp_to_coins(gp_to_cp(body.gold) - gear_cost_cp)

    character = Character(
        name=body.name,
        role=body.role,
        user_id=body.user_id,
        race_id=body.race_id,
        ability_score_st=body.ability_scores["ST"],
        ability_score_ge=body.ability_scores["GE"],
        ability_score_ko=body.ability_scores["KO"],
        ability_score_in=body.ability_scores["IN"],
        ability_score_we=body.ability_scores["WE"],
        ability_score_ch=body.ability_scores["CH"],
        point_budget=body.point_budget,
        use_background_skills=body.use_background_skills,
        secondary_base_class_id=secondary_base_class_id,
        alignment=body.alignment,
        coins_pp=start_coins["pp"],
        coins_gp=start_coins["gp"],
        coins_sp=start_coins["sp"],
        coins_cp=start_coins["cp"],
    )
    if flex_ability_id is not None:
        character.racial_choices.append(CharacterRacialChoice(ability_id=flex_ability_id))
    for ability_id in alt_trait_ability_ids:
        character.racial_choices.append(CharacterRacialChoice(ability_id=ability_id))
    for ability_id_str, weapon_id in body.class_weapon_choices.items():
        character.class_ability_weapon_choices.append(
            CharacterClassAbilityWeaponChoice(ability_id=UUID(ability_id_str), weapon_id=weapon_id)
        )
    for selection in body.gear:
        character.gear.append(CharacterGear(item_id=selection.item_id, quantity=selection.quantity))

    seen_root_ids: set[UUID] = set()
    seen_archetype_ids_by_root: dict[UUID, set[UUID]] = {}

    running_level = 0
    last_level_row: CharacterLevel | None = None
    class_level_by_root_id: dict[UUID, int] = {}
    choice_ids_by_root_id: dict[UUID, set[UUID]] = {}
    granted_spell_keys: set[tuple[UUID, UUID]] = set()
    for selection, root, archetypes in zip(body.classes, roots, archetypes_per_selection):
        for _ in range(selection.level):
            running_level += 1
            base_hit_points = root.hit_dice if running_level == 1 else submitted_hit_points[running_level]
            favored_bonus = submitted_favored_bonus.get(running_level)
            hit_points = base_hit_points + (1 if favored_bonus == "hp" else 0)
            last_level_row = CharacterLevel(
                level=running_level,
                base_class_id=root.id,
                hit_points=hit_points,
                ability_increase=submitted_ability_increases.get(running_level),
            )
            character.levels.append(last_level_row)
            if favored_bonus is not None:
                choice_row = favored_choice_by_name[favored_bonus]
                character.class_options.append(
                    CharacterClassOption(
                        base_class_id=favored_root_id,
                        group_key="favored_class_bonus",
                        choice=favored_bonus,
                        choice_id=choice_row.id,
                        level=last_level_row,
                    )
                )
        selection_choice_ids: set[UUID] = set()
        for group_key, choices in selection.options.items():
            for choice in choices:
                choice_row = db.scalar(
                    select(BaseClassOptionChoice)
                    .join(BaseClassOptionGroup, BaseClassOptionGroup.id == BaseClassOptionChoice.group_id)
                    .where(
                        BaseClassOptionGroup.base_class_id == root.id,
                        BaseClassOptionGroup.key == group_key,
                        BaseClassOptionChoice.name == choice,
                    )
                )
                character.class_options.append(
                    CharacterClassOption(
                        base_class_id=root.id,
                        group_key=group_key,
                        choice=choice,
                        choice_id=choice_row.id if choice_row is not None else None,
                        level=last_level_row,
                    )
                )
                if choice_row is not None:
                    selection_choice_ids.add(choice_row.id)

        # Fixed bonus spells a chosen option (e.g. Hexe's Schutzherr) or the
        # class itself (the Jäger's summon spells) grants automatically, up
        # to the class level reached so far (`granted_option_choice_spells`,
        # `rules/spells.py`) — cumulative over every row of the same class,
        # so a class split across rows neither misses nor repeats a grant.
        class_level_by_root_id[root.id] = class_level_by_root_id.get(root.id, 0) + selection.level
        choice_ids_by_root_id.setdefault(root.id, set()).update(selection_choice_ids)
        if last_level_row is not None:
            granted = granted_option_choice_spells(
                db, root.id, class_level_by_root_id[root.id], choice_ids_by_root_id[root.id], granted_spell_keys
            )
            granted_spell_keys.update((root.id, spell.spell_id) for spell in granted)
            last_level_row.spells.extend(granted)

        if root.id not in seen_root_ids:
            seen_root_ids.add(root.id)
            character.class_memberships.append(
                CharacterClass(base_class_id=root.id, is_favored=root.id == favored_root_id)
            )

        seen_archetype_ids = seen_archetype_ids_by_root.setdefault(root.id, set())
        for archetype in archetypes:
            if archetype.id in seen_archetype_ids:
                continue
            seen_archetype_ids.add(archetype.id)
            character.class_memberships.append(CharacterClass(base_class_id=archetype.id))

    # Sekundärklasse initial picks (e.g. Hexenmeister's `bloodline`, validated
    # above) — recorded the same way a real class's one-time option-group pick
    # is (`CharacterClassOption`), just against `secondary_root.id` instead of
    # one of `roots`, and pinned to the character's actual 1st-level
    # `CharacterLevel` row regardless of which class levels were submitted
    # last. Deliberately skips `granted_option_choice_spells`: RAW is explicit
    # a Sekundärklasse grants none of its spell progression, so an option
    # choice that would normally add bonus spells for a real class (e.g. a
    # Hexe's Schutzherr) must not do so here.
    if secondary_root is not None and body.secondary_class_options and character.levels:
        first_level_row = character.levels[0]
        for group_key, choices in body.secondary_class_options.items():
            for choice in choices:
                choice_row = db.scalar(
                    select(BaseClassOptionChoice)
                    .join(BaseClassOptionGroup, BaseClassOptionGroup.id == BaseClassOptionChoice.group_id)
                    .where(
                        BaseClassOptionGroup.base_class_id == secondary_root.id,
                        BaseClassOptionGroup.key == group_key,
                        BaseClassOptionChoice.name == choice,
                    )
                )
                character.class_options.append(
                    CharacterClassOption(
                        base_class_id=secondary_root.id,
                        group_key=group_key,
                        choice=choice,
                        choice_id=choice_row.id if choice_row is not None else None,
                        level=first_level_row,
                    )
                )

    # A freshly created character starts undamaged — max HP itself
    # (requirements_v2.md §2: sum of Hit Dice from all classes + CON mod x
    # character level) is derived at read time (`sheet.py`), not stored;
    # `damage_taken` is the only HP-related state persisted here (damage
    # tracking beyond creation is a later `PATCH .../hp` concern, see
    # todos.md).
    character.damage_taken = 0

    if last_level_row is not None:
        for selection in body.skill_ranks:
            if selection.ranks > 0:
                last_level_row.skill_ranks.append(
                    CharacterSkillRank(
                        skill_id=selection.skill_id,
                        specialization_id=selection.specialization_id,
                        custom_specialization=selection.custom_specialization,
                        ranks=selection.ranks,
                    )
                )
        for selection in body.feats:
            last_level_row.feats.append(
                CharacterFeat(
                    feat_id=selection.feat_id,
                    chosen_weapon_id=selection.chosen_weapon_id,
                    chosen_skill_id=selection.chosen_skill_id,
                    chosen_skill_id_2=selection.chosen_skill_id_2,
                    chosen_spell_school=selection.chosen_spell_school,
                    chosen_manifestation=selection.chosen_manifestation,
                )
            )
        for trait_id in body.trait_ids:
            last_level_row.traits.append(
                CharacterTrait(
                    trait_id=trait_id, chosen_skill_id=body.trait_skill_choices.get(str(trait_id))
                )
            )
        for base_class_id_str, spell_ids in body.spell_ids.items():
            base_class_id = UUID(base_class_id_str)
            for spell_id in spell_ids:
                last_level_row.spells.append(CharacterSpell(base_class_id=base_class_id, spell_id=spell_id))

    db.add(character)
    db.commit()
    db.refresh(character)
    return character


@router.patch("/{character_id}", response_model=CharacterRead)
def rename_character(
    character_id: UUID, body: CharacterUpdate, db: Annotated[Session, Depends(get_db)]
) -> Character:
    character = db.get(Character, character_id)
    if character is None:
        raise HTTPException(status_code=404, detail="Character not found")
    character.name = body.name
    db.commit()
    db.refresh(character)
    return character


@router.post("/{character_id}/companions", response_model=CharacterRead, status_code=201)
def add_companion(character_id: UUID, body: CompanionCreate, db: Annotated[Session, Depends(get_db)]) -> Character:
    """Creates a companion for one of this character's entitlements
    (`app/companions.py`'s `create_companion` validates slot, species and
    HP). The companion is a `Character` of its own, reachable at its own id."""
    master = db.get(Character, character_id)
    if master is None:
        raise HTTPException(status_code=404, detail="Character not found")
    return create_companion(
        db,
        master,
        track=body.track,
        slot_key=body.slot_key,
        species_id=body.species_id,
        name=body.name,
        hit_points=body.hit_points,
        advancement_choice=body.advancement_choice,
        archetype_id=body.archetype_id,
    )


@router.put("/{character_id}/companion-archetype", response_model=CharacterRead)
def update_companion_archetype(
    character_id: UUID, body: CompanionArchetypeUpdate, db: Annotated[Session, Depends(get_db)]
) -> Character:
    """Sets or clears an animal companion's archetype (`app/companions.py`'s
    `set_companion_archetype` validates)."""
    companion = db.get(Character, character_id)
    if companion is None:
        raise HTTPException(status_code=404, detail="Character not found")
    return set_companion_archetype(db, companion, body.archetype_id)


@router.put("/{character_id}/tricks", response_model=CharacterRead)
def update_companion_tricks(
    character_id: UUID, body: CompanionTricksUpdate, db: Annotated[Session, Depends(get_db)]
) -> Character:
    """Replaces an animal companion's known tricks (roadmap slice 10 step 5;
    `app/companions.py`'s `set_companion_tricks` validates). Rejected for PCs
    and familiars."""
    companion = db.get(Character, character_id)
    if companion is None:
        raise HTTPException(status_code=404, detail="Character not found")
    set_companion_tricks(
        db, companion, body.purpose_id, [TrickPick(pick.trick_id, pick.source) for pick in body.tricks]
    )
    db.commit()
    db.refresh(companion)
    return companion


@router.patch("/{character_id}/alignment", response_model=CharacterRead)
def update_alignment(
    character_id: UUID, body: AlignmentUpdate, db: Annotated[Session, Depends(get_db)]
) -> Character:
    """Sets or changes the alignment — checked against every class the
    character already has levels in, so e.g. a Paladin can't be switched to
    a non-lawful-good alignment here (RAW "Ehemaliger Paladin" isn't
    modeled). Clearing it (`null`) is only allowed when no class restricts
    it."""
    character = db.get(Character, character_id)
    if character is None:
        raise HTTPException(status_code=404, detail="Character not found")
    _, roots = _class_selections_and_roots(db, character)
    _check_alignment(
        body.alignment, roots, required=True, archetypes_by_root_id=_archetypes_by_root_id(character)
    )
    character.alignment = body.alignment
    db.commit()
    db.refresh(character)
    return character


@router.patch("/{character_id}/coins", response_model=CharacterRead)
def update_coins(character_id: UUID, body: CoinsUpdate, db: Annotated[Session, Depends(get_db)]) -> Character:
    """Sets the coin purse (`CoinsUpdate`: absolute counts, never exchanged
    automatically)."""
    character = db.get(Character, character_id)
    if character is None:
        raise HTTPException(status_code=404, detail="Character not found")
    character.coins_pp = body.pp
    character.coins_gp = body.gp
    character.coins_sp = body.sp
    character.coins_cp = body.cp
    db.commit()
    db.refresh(character)
    return character


@play_router.patch("/hp", response_model=CharacterRead)
def adjust_hp(character: PlayedCharacter, body: HpAdjust, db: Annotated[Session, Depends(get_db)]) -> Character:
    """Applies damage (negative `delta`) or healing (positive `delta`) to a
    character's current HP, and/or sets the temporary-HP pool (see
    `HpAdjust`'s docstring). Only `Character.damage_taken`/
    `temporary_hit_points` are ever persisted — remaining HP is always
    derived (`hp_max - damage_taken`, same formula as `sheet.py`'s display).

    Damage drains `temporary_hit_points` first (PF1e: temporary HP absorbs
    damage before real HP does, and evaporates rather than converting to
    real damage) — only the remainder, if any, moves `damage_taken`, bounded
    to PF1e's real HP range: `[0, hp_max + con_score]`, i.e. current HP can
    never exceed `hp_max` (healing past full is wasted, not stored as
    overheal) and can't drop below `-con_score` (PF1e RAW death threshold: a
    character dies at negative HP equal to their full Constitution *score*,
    not modifier — beyond that point further damage no longer changes the
    stored value). Healing (positive `delta`) never restores temporary HP,
    only real HP — matches PF1e (a potion doesn't refill a rage's temp-HP
    buffer) and this endpoint's `temporary_hit_points` field is the only way
    to grant/replace that pool.

    `hp_max`/`con_score` here use the same `full_effective_ability_scores`
    (gear bonuses, ability damage, race/flex) that `sheet.py`'s
    `build_character_sheet` reads from, so a CON-boosting item (e.g. a
    "Gürtel der großen Konstitution") affects both consistently — this used
    to read only base/race/flex scores, silently under-computing `hp_max`
    (by the item's CON-mod bonus per level) and the death floor (by the raw
    bonus) for anyone wearing one."""
    if body.temporary_hit_points is not None:
        character.temporary_hit_points = max(0, body.temporary_hit_points)

    if body.delta is not None:
        race_mods = race_ability_score_mods(db, character.race_id)
        effective_scores = full_effective_ability_scores(db, character, race_mods)
        con_score = effective_scores["KO"]
        con_mod = ability_mod(con_score)
        hp_max = max_hit_points([level.hit_points for level in character.levels], con_mod, character.level)

        if body.delta < 0:
            damage = -body.delta
            current_temp = character.temporary_hit_points
            absorbed = min(current_temp, damage)
            character.temporary_hit_points = current_temp - absorbed
            damage -= absorbed
            new_damage_taken = (character.damage_taken or 0) + damage
        else:
            new_damage_taken = (character.damage_taken or 0) - body.delta
        character.damage_taken = max(0, min(new_damage_taken, hp_max + con_score))

    db.commit()
    refresh_played(db, character)
    return character


@router.post("/{character_id}/spellbook", response_model=CharacterRead, status_code=201)
def add_to_spellbook(character_id: UUID, body: SpellbookAdd, db: Annotated[Session, Depends(get_db)]) -> Character:
    """In-play "add a spell to the spellbook" (`requirements_v2.md` §2.2:
    managed like inventory, not just at creation/level-up). Arcane-prepared
    classes only — spontaneous casters only ever learn new spells at
    level-up (`rules/spells.py`), and divine-prepared casters already have
    the full class list available, nothing to add. Uncapped (no server-side
    limit): gold/downtime cost for scribing a new spell isn't tracked yet."""
    character = db.get(Character, character_id)
    if character is None:
        raise HTTPException(status_code=404, detail="Character not found")

    root = db.get(BaseClass, body.base_class_id)
    if root is None or root.arch_class_of is not None:
        raise HTTPException(status_code=422, detail="Unknown base_class_id")
    class_level = sum(1 for level in character.levels if level.base_class_id == root.id)
    if class_level == 0:
        raise HTTPException(status_code=422, detail="This character isn't taking that class")

    class_def = _class_def(root.name) or {}
    if class_def.get("spellType") != "arcane-prepared":
        raise HTTPException(status_code=422, detail=f"{root.name} doesn't manage a spellbook this way")

    class_spell = db.scalar(
        select(BaseClassSpell).where(
            BaseClassSpell.base_class_id == root.id, BaseClassSpell.spell_id == body.spell_id
        )
    )
    if class_spell is None:
        raise HTTPException(status_code=422, detail=f"Spell not on {root.name}'s spell list")
    if class_spell.grade != 0 and class_spell.grade not in known_grades(db, root.id, class_level):
        raise HTTPException(status_code=422, detail=f"Grade {class_spell.grade} not yet accessible for {root.name}")

    already_known = any(
        entry.base_class_id == root.id and entry.spell_id == body.spell_id
        for level in character.levels
        for entry in level.spells
    )
    if already_known:
        raise HTTPException(status_code=422, detail="Spell is already in the spellbook")

    last_level = character.levels[-1]
    last_level.spells.append(CharacterSpell(base_class_id=root.id, spell_id=body.spell_id))
    db.commit()
    db.refresh(character)
    return character


@router.delete("/{character_id}/spellbook/{spell_id}", status_code=204)
def remove_from_spellbook(character_id: UUID, spell_id: UUID, db: Annotated[Session, Depends(get_db)]) -> None:
    character = db.get(Character, character_id)
    if character is None:
        raise HTTPException(status_code=404, detail="Character not found")

    entries = [entry for level in character.levels for entry in level.spells if entry.spell_id == spell_id]
    if not entries:
        raise HTTPException(status_code=404, detail="Spell not found in spellbook")
    for entry in entries:
        db.delete(entry)
    db.commit()


def _character_ability_mods(db: Session, character: Character) -> dict[str, int]:
    scores = full_effective_ability_scores(db, character, race_ability_score_mods(db, character.race_id))
    return {ability: ability_mod(score) for ability, score in scores.items()}


def _character_granted_ability_ids(db: Session, character: Character) -> Counter[UUID]:
    """Which `BaseClassAbility` ids this character has granted (archetype
    features included) — needed here just for `total_spell_slots`'s
    `SPELL_SLOT_DELTA` check (e.g. Kensai's "Vermindertes Zauberwirken").
    Deferred import: `sheet.py` itself imports `_class_def` from this
    module, so a module-level import back the other way would be circular
    (same reasoning `rules/daily_limits.py`'s own deferred import
    documents)."""
    from ..sheet import granted_class_ability_ids

    level_counts_by_root_id: dict[UUID, int] = {}
    for level in character.levels:
        level_counts_by_root_id[level.base_class_id] = level_counts_by_root_id.get(level.base_class_id, 0) + 1
    return granted_class_ability_ids(db, character, level_counts_by_root_id)


def _resolve_prepared_class_spell(
    db: Session, character: Character, base_class_id: UUID, spell_id: UUID
) -> tuple[BaseClass, int, int]:
    """Shared prepare/cast validation: resolves the root class, the
    character's level in it, and the spell's grade for that class (its
    `BaseClassSpell` row, or the grade a chosen option's grant fixes — the
    Göttlicher Jäger's domain spells, `granted_spell_grades`) — raising the
    same 422s `add_to_spellbook` already uses for an unknown class/spell. Callers still need their own caster-type-specific legality
    check (spellbook membership for arcane-prepared, grade-list membership
    for divine-prepared)."""
    root = db.get(BaseClass, base_class_id)
    if root is None or root.arch_class_of is not None:
        raise HTTPException(status_code=422, detail="Unknown base_class_id")
    class_level = sum(1 for level in character.levels if level.base_class_id == root.id)
    if class_level == 0:
        raise HTTPException(status_code=422, detail="This character isn't taking that class")

    chosen_choice_ids = {
        option.choice_id
        for option in character.class_options
        if option.base_class_id == root.id and option.choice_id is not None
    }
    granted_grade = granted_spell_grades(db, root.id, chosen_choice_ids).get(spell_id)
    if granted_grade is not None:
        return root, class_level, granted_grade

    # `effective_spell_list_class_id`, not `root.id`: a class whose spell
    # *selection* is drawn from another class's list wholesale (Mystiker ->
    # Kleriker, see that property's docstring) owns zero `BaseClassSpell`
    # rows of its own for "which spells exist to pick from" purposes.
    #
    # `root.id`'s own rows are checked too (only when the class actually
    # redirects, i.e. `spell_list_source_id` is set) purely so an already-
    # granted, genuinely foreign spell can still be prepared/cast — Mystiker's
    # Heimgesucht curse grants four spells that aren't on Kleriker's list at
    # all (`base_class.py`'s `spell_list_source_id` docstring); same fallback
    # `sheet.py`'s `_build_prepared_spell_grades` uses for the same reason.
    class_spell = db.scalar(
        select(BaseClassSpell).where(
            BaseClassSpell.base_class_id == root.effective_spell_list_class_id, BaseClassSpell.spell_id == spell_id
        )
    )
    if class_spell is None and root.spell_list_source_id is not None:
        class_spell = db.scalar(
            select(BaseClassSpell).where(
                BaseClassSpell.base_class_id == root.id, BaseClassSpell.spell_id == spell_id
            )
        )
    if class_spell is None:
        raise HTTPException(status_code=422, detail=f"Spell not on {root.name}'s spell list")
    return root, class_level, class_spell.grade


def _find_prep_row(
    prep_rows: list[CharacterSpellPreparation], spell_id: UUID, slot_grade: int | None
) -> CharacterSpellPreparation | None:
    """Resolves which `CharacterSpellPreparation` row a cast/unprepare/restore
    action targets. A spell can have more than one row since `prepare_spell`
    allows preparing into a higher-than-own-grade slot (roadmap "Zauber in
    einem höheren Slot vorbereiten" concept) — `slot_grade=None` defaults to
    the lowest slot grade among this spell's rows, which is always its own
    grade (a row can never have a lower `slot_grade` than the spell's own
    grade, enforced in `prepare_spell`), i.e. the "ordinary" row every caller
    from before this feature existed already meant."""
    matches = [row for row in prep_rows if row.spell_id == spell_id]
    if slot_grade is not None:
        return next((row for row in matches if row.slot_grade == slot_grade), None)
    return min(matches, key=lambda row: row.slot_grade, default=None)


@play_router.post("/spells/{spell_id}/prepare", response_model=CharacterRead)
def prepare_spell(
    character: PlayedCharacter, spell_id: UUID, body: SpellPrepare, db: Annotated[Session, Depends(get_db)]
) -> Character:
    """In-play "prepare a spell for today" (`requirements_v2.md` §2.2) —
    arcane- and divine-prepared classes only (spontaneous casters have no
    preparation step at all, out of scope here — see `rules/spells.py`'s
    module docstring for the caster-type split). Preparing an
    already-prepared spell again is legal PF1e (multiple copies of the same
    spell can be prepared at once) and just increments its
    `CharacterSpellPreparation.prepared_count`, as long as the grade's total
    prepared count across every spell stays within `total_spell_slots`.

    `body.slot_grade` (roadmap "Zauber in einem höheren Slot vorbereiten"
    concept) lets this prepare into a slot of a *higher* grade than the
    spell's own — PF1e RAW allows this for prepared casters, never the
    reverse. Defaults to the spell's own grade (`spell_grade`) when
    omitted, the ordinary case."""
    root, class_level, spell_grade = _resolve_prepared_class_spell(db, character, body.base_class_id, spell_id)
    class_def = _class_def(root.name) or {}
    spell_type = class_def.get("spellType")
    if spell_type not in ("arcane-prepared", "divine-prepared"):
        raise HTTPException(status_code=422, detail=f"{root.name} doesn't prepare spells this way")

    if spell_type == "arcane-prepared":
        known = any(
            entry.base_class_id == root.id and entry.spell_id == spell_id
            for level in character.levels
            for entry in level.spells
        )
        if not known:
            raise HTTPException(status_code=422, detail="Spell isn't in the spellbook")
    elif spell_grade != 0 and spell_grade not in known_grades(db, root.id, class_level):
        raise HTTPException(status_code=422, detail=f"Grade {spell_grade} not yet accessible for {root.name}")

    slot_grade = body.slot_grade if body.slot_grade is not None else spell_grade
    if slot_grade < spell_grade:
        raise HTTPException(
            status_code=422, detail="Can't prepare a spell into a slot lower than its own grade"
        )

    casting_mod = _character_ability_mods(db, character).get(root.effective_casting_ability or "", 0)
    granted_ability_ids = _character_granted_ability_ids(db, character)
    # Same "fold a still-locked grade's bonus spell into the highest
    # currently accessible grade" house rule `sheet.py` displays — must
    # match exactly, or the sheet would show a cap the endpoint doesn't
    # actually enforce (or vice versa).
    accessible_grades = known_grades(db, root.id, class_level)
    max_accessible_grade = max((g for g in accessible_grades if g >= 1), default=None)
    slots = total_spell_slots(
        db,
        root.id,
        class_level,
        slot_grade,
        casting_mod,
        granted_ability_ids,
        fold_higher_grades_into_this_one=(slot_grade == max_accessible_grade),
    )
    if slots is None:
        raise HTTPException(status_code=422, detail=f"Grade {slot_grade} not yet accessible for {root.name}")

    prep_rows = [row for row in character.spell_preparations if row.base_class_id == root.id]
    prepared_at_slot_grade = sum(row.prepared_count for row in prep_rows if row.slot_grade == slot_grade)
    if prepared_at_slot_grade >= slots:
        raise HTTPException(status_code=422, detail=f"No free grade {slot_grade} slots left today")

    row = next((row for row in prep_rows if row.spell_id == spell_id and row.slot_grade == slot_grade), None)
    if row is None:
        row = CharacterSpellPreparation(
            character_id=character.id,
            campaign_character_id=character.occurrence_id,
            base_class_id=root.id,
            spell_id=spell_id,
            slot_grade=slot_grade,
            prepared_count=0,
            used_count=0,
        )
        db.add(row)
    row.prepared_count += 1

    db.commit()
    refresh_played(db, character)
    return character


@play_router.delete("/spells/{spell_id}/prepare", status_code=204)
def unprepare_spell(
    character: PlayedCharacter,
    spell_id: UUID,
    base_class_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    slot_grade: int | None = None,
) -> None:
    """`slot_grade` picks which of this spell's (possibly several,
    roadmap "Zauber in einem höheren Slot vorbereiten" concept)
    `CharacterSpellPreparation` rows to release — omitted defaults to the
    lowest slot grade among them, always the spell's own grade's row (see
    `_find_prep_row`)."""
    prep_rows = [row for row in character.spell_preparations if row.base_class_id == base_class_id]
    row = _find_prep_row(prep_rows, spell_id, slot_grade)
    if row is None:
        raise HTTPException(status_code=404, detail="Spell isn't prepared")
    if row.prepared_count <= row.used_count:
        raise HTTPException(status_code=422, detail="Can't unprepare a copy that's already been cast today")

    row.prepared_count -= 1
    if row.prepared_count == 0:
        db.delete(row)
    db.commit()


@play_router.post("/spells/{spell_id}/cast", response_model=CharacterRead)
def cast_spell(
    character: PlayedCharacter, spell_id: UUID, body: SpellPrepare, db: Annotated[Session, Depends(get_db)]
) -> Character:
    """Consumes one prepared copy of a spell (`requirements_v2.md` §2.2's
    "gewirkt/verbraucht" state) — 422 once every prepared copy of this spell
    is already used today. **Grade-0 (cantrips) are the one exception, per
    PF1e RAW**: a prepared cantrip is never expended — it can be cast any
    number of times once it's prepared, so `used_count` is neither checked
    nor incremented for it, only `prepared_count > 0`. Refund abilities
    (Perle der Macht, Kampfmagus-Zauberrückruf) that let a *non-cantrip*
    used slot be cast again build on top of this same
    `CharacterSpellPreparation` row — see `restore_spell` below for the
    Perle-der-Macht side of that.

    Spontaneous casters (Barde/Hexenmeister/Mystiker) branch off entirely:
    no `CharacterSpellPreparation` row exists for them at all (see
    `sheet.py`'s `_build_prepared_spell_grades` docstring) — casting instead
    spends one of today's slots from the shared per-grade pool
    (`CharacterSpellSlotUsage`), walking up from this spell's own grade
    through any higher one that still has room (PF1e's universal "a higher
    slot can cast a lower-grade spell" rule, `rules/spells.py`'s
    `find_open_spontaneous_grade`).

    A successful cast of an `is_persistent_effect` spell (2026-09-05) also
    creates the tracked `CharacterEffect` row — previously this and slot
    consumption were two entirely disconnected actions (this endpoint vs.
    `POST .../effects`), so casting Schild des Glaubens from the spell list
    never actually applied its AC bonus, and activating it from "Verfügbare
    Optionen" never spent a slot. `level` is this casting's own `class_level`
    (already resolved above, not asked of the player — unlike a generic
    `POST .../effects` activation, this endpoint already knows exactly which
    class/caster-level context applies) and `duration_remaining` is
    pre-computed from `BaseSpell.duration_rounds_per_level * class_level`
    when that's set (e.g. Magierrüstung), `None` otherwise (the player
    manages the effect's end manually, same as every other persistent-effect
    spell today)."""
    root, class_level, spell_grade = _resolve_prepared_class_spell(db, character, body.base_class_id, spell_id)
    class_def = _class_def(root.name) or {}
    if class_def.get("spellType") == "spontaneous":
        known = any(
            entry.base_class_id == root.id and entry.spell_id == spell_id
            for level in character.levels
            for entry in level.spells
        )
        if not known:
            raise HTTPException(status_code=422, detail="Spell isn't known")
        if spell_grade != 0:
            casting_mod = _character_ability_mods(db, character).get(root.effective_casting_ability or "", 0)
            granted_ability_ids = _character_granted_ability_ids(db, character)
            remaining_by_grade = remaining_spontaneous_slots_by_grade(
                db, character, root.id, class_level, casting_mod, granted_ability_ids
            )
            open_grade = find_open_spontaneous_grade(remaining_by_grade, spell_grade)
            if open_grade is None:
                raise HTTPException(
                    status_code=422, detail=f"No free grade {spell_grade}+ slots left today"
                )
            consume_spontaneous_slot(db, character, root.id, open_grade)
    else:
        prep_rows = [row for row in character.spell_preparations if row.base_class_id == body.base_class_id]
        row = _find_prep_row(prep_rows, spell_id, body.slot_grade)
        if row is None or row.prepared_count == 0:
            raise HTTPException(status_code=422, detail="No prepared copies of this spell left to cast today")

        is_cantrip = spell_grade == 0
        if not is_cantrip:
            if row.used_count >= row.prepared_count:
                raise HTTPException(status_code=422, detail="No prepared copies of this spell left to cast today")
            row.used_count += 1

    spell = db.get(BaseSpell, spell_id)
    if spell is not None and spell.is_persistent_effect:
        duration = (
            spell.duration_rounds_per_level * class_level if spell.duration_rounds_per_level is not None else None
        )
        db.add(
            CharacterEffect(
                character_id=character.id,
                campaign_character_id=character.occurrence_id,
                source_type="spell",
                source_id=spell_id,
                level=class_level,
                duration_remaining=duration,
            )
        )

    db.commit()
    refresh_played(db, character)
    return character


@play_router.post("/spells/{spell_id}/restore", response_model=CharacterRead)
def restore_spell(
    character: PlayedCharacter, spell_id: UUID, body: SpellPrepare, db: Annotated[Session, Depends(get_db)]
) -> Character:
    """Perle der Macht (`BaseItem.restores_spell_grade`, see its docstring):
    un-expends one already-cast copy of a spell — the mirror image of
    `cast_spell` (decrements `used_count` instead of incrementing it) — and
    consumes one of today's uses on whichever owned pearl of the matching
    grade still has one, same "any instance, player doesn't care which
    physical pearl" choice as every other `uses_remaining_today` item
    (`sheet.py`'s `pearls_by_grade` shows the pooled total, not per-instance
    counts, for the same reason). 422 if the spell hasn't actually been cast
    today (nothing to restore) or if no matching pearl has a use left —
    `sheet.py`'s `pearlsAvailable` should already keep the frontend from
    offering this when neither holds, this is the server-side backstop."""
    prep_rows = [row for row in character.spell_preparations if row.base_class_id == body.base_class_id]
    row = _find_prep_row(prep_rows, spell_id, body.slot_grade)
    if row is None or row.used_count == 0:
        raise HTTPException(status_code=422, detail="No cast copies of this spell to restore today")

    class_spell = db.scalar(
        select(BaseClassSpell).where(
            BaseClassSpell.base_class_id == body.base_class_id, BaseClassSpell.spell_id == spell_id
        )
    )
    if class_spell is None:
        raise HTTPException(status_code=422, detail="Spell isn't on this class's spell list")

    pearl_gear_row = next(
        (
            gear_row
            for gear_row in character.gear
            if (gear_row.uses_remaining_today or 0) > 0
            and (item := db.get(BaseItem, gear_row.item_id)) is not None
            and item.restores_spell_grade == class_spell.grade
        ),
        None,
    )
    if pearl_gear_row is None:
        raise HTTPException(status_code=422, detail="No Perle der Macht available for this spell grade")

    pearl_gear_row.uses_remaining_today -= 1
    row.used_count -= 1

    db.commit()
    refresh_played(db, character)
    return character


@play_router.post("/gear", response_model=CharacterRead, status_code=201)
def add_gear(character: PlayedCharacter, body: GearSelection, db: Annotated[Session, Depends(get_db)]) -> Character:
    """In-play "add to inventory" (roadmap slice 4) — unlike creation's
    `gear` validator, which rejects duplicate item_ids within one
    submission, adding an already-owned item here just increases its
    quantity (picking up another torch), rather than erroring."""
    item = db.get(BaseItem, body.item_id)
    if item is None:
        raise HTTPException(status_code=422, detail="Unknown item_id")
    if item.category == "wand":
        # Wands are per-physical-wand rows with their own spell and charges
        # (`CharacterWand`), not a pooled quantity counter like gear.
        raise HTTPException(status_code=422, detail="Wands are added via POST .../wands")

    existing = next((g for g in character.gear if g.item_id == body.item_id), None)
    if existing is not None:
        existing.quantity += body.quantity
        # Each newly picked-up copy of an "N-mal pro Tag" item brings its own
        # unused charge for today — `uses_remaining_today` pools across every
        # physical instance a `CharacterGear` row's `quantity` represents
        # (see that field's docstring), not just the first one, so a second
        # Perle der Macht grants a second restore today, not zero.
        if item.uses_per_day is not None:
            existing.uses_remaining_today = (existing.uses_remaining_today or 0) + item.uses_per_day * body.quantity
    else:
        # New instance starts "full" — matches roadmap.md's "Wondrous-Item-
        # Katalog" decision that the catalog only declares the maximum,
        # per-instance counters are `CharacterGear` state. Scaled by quantity
        # for the same pooled-per-instance reason as above.
        character.gear.append(
            CharacterGear(
                item_id=body.item_id,
                quantity=body.quantity,
                charges_remaining=item.max_charges,
                uses_remaining_today=(
                    item.uses_per_day * body.quantity if item.uses_per_day is not None else None
                ),
            )
        )
    db.commit()
    refresh_played(db, character)
    return character


@play_router.patch("/gear/{item_id}", response_model=CharacterRead)
def update_gear(
    character: PlayedCharacter, item_id: UUID, body: GearUpdate, db: Annotated[Session, Depends(get_db)]
) -> Character:
    gear_row = next((g for g in character.gear if g.item_id == item_id), None)
    if gear_row is None:
        raise HTTPException(status_code=404, detail="Item not found in inventory")

    if body.quantity is not None:
        gear_row.quantity = body.quantity
        # A manual quantity correction (as opposed to `add_gear`'s "picked up
        # another one" event) grants no bonus uses today — it only clamps
        # `uses_remaining_today` down if it now exceeds the new, smaller pool
        # (`item.uses_per_day * quantity`); a quantity *increase* here takes
        # effect at the next rest, same as any other pool-size correction.
        item = db.get(BaseItem, item_id)
        if item is not None and item.uses_per_day is not None and gear_row.uses_remaining_today is not None:
            gear_row.uses_remaining_today = min(gear_row.uses_remaining_today, item.uses_per_day * body.quantity)
    if body.enhancement is not None:
        gear_row.enhancement = body.enhancement
    if body.is_masterwork is not None:
        if body.is_masterwork:
            item = db.get(BaseItem, item_id)
            if item is None or item.masterwork_price_delta is None:
                raise HTTPException(status_code=422, detail="This item has no masterwork variant")
        gear_row.is_masterwork = body.is_masterwork
    if body.properties is not None:
        gear_row.properties = body.properties
    if body.special_ability_ids is not None:
        known_ids = set(
            db.scalars(
                select(BaseWeaponSpecialAbility.id).where(BaseWeaponSpecialAbility.id.in_(body.special_ability_ids))
            ).all()
        )
        unknown_ids = set(body.special_ability_ids) - known_ids
        if unknown_ids:
            raise HTTPException(status_code=422, detail=f"Unknown special_ability_ids: {sorted(map(str, unknown_ids))}")
        gear_row.special_abilities = [CharacterGearSpecialAbility(ability_id=ability_id) for ability_id in body.special_ability_ids]
    if body.stored_spell_id is not None:
        item = db.get(BaseItem, item_id)
        if item is None or item.category != "wand":
            raise HTTPException(status_code=422, detail="stored_spell_id is only valid for a wand")
        if db.get(BaseSpell, body.stored_spell_id) is None:
            raise HTTPException(status_code=422, detail="Unknown stored_spell_id")
        gear_row.stored_spell_id = body.stored_spell_id
    if "material_id" in body.model_fields_set:
        if body.material_id is not None:
            material = db.get(BaseMaterial, body.material_id)
            if material is None:
                raise HTTPException(status_code=422, detail="Unknown material_id")
            item = db.get(BaseItem, item_id)
            if item is None or material_item_kind(item) not in material.applies_to:
                raise HTTPException(status_code=422, detail=f"{material.name} can't be used for this item")
        gear_row.material_id = body.material_id
    db.commit()
    refresh_played(db, character)
    return character


@play_router.patch("/gear/{item_id}/use", response_model=CharacterRead)
def use_gear(character: PlayedCharacter, item_id: UUID, db: Annotated[Session, Depends(get_db)]) -> Character:
    """Consume one use of an item's trackable counter (roadmap.md's
    "Wondrous-Item-Katalog mit echter Attributsboni-Wirkung", decided
    2026-08-04) — a wand's `charges_remaining` if it has one (never resets on
    its own), else an "N-mal pro Tag" item's `uses_remaining_today` (reset by
    `POST /{character_id}/rest`). Items with neither (permanent, or
    unlimited-use "aktivierbar" items — see `toggle_gear` for those) have
    nothing to consume."""
    gear_row = next((g for g in character.gear if g.item_id == item_id), None)
    if gear_row is None:
        raise HTTPException(status_code=404, detail="Item not found in inventory")

    if gear_row.charges_remaining is not None:
        if gear_row.charges_remaining <= 0:
            raise HTTPException(status_code=422, detail="No charges remaining")
        gear_row.charges_remaining -= 1
    elif gear_row.uses_remaining_today is not None:
        if gear_row.uses_remaining_today <= 0:
            raise HTTPException(status_code=422, detail="No uses remaining today")
        gear_row.uses_remaining_today -= 1
    else:
        raise HTTPException(status_code=422, detail="This item has no trackable charges/uses")

    db.commit()
    refresh_played(db, character)
    return character


@play_router.patch("/gear/{item_id}/toggle", response_model=CharacterRead)
def toggle_gear(character: PlayedCharacter, item_id: UUID, db: Annotated[Session, Depends(get_db)]) -> Character:
    """Flip `is_active` for an unlimited-use "aktivierbar" item whose effect
    is toggled rather than consumed (e.g. Energieschildring: +2 RK only
    while active) — see roadmap.md's "Wondrous-Item-Katalog mit echter
    Attributsboni-Wirkung", decided 2026-08-04. Also allows toggling a weapon
    carrying one of the flat on-hit energy special abilities (Aufflammen/
    Blitz/Eis/Säure and their crit-only siblings — `rules/weapon_abilities
    .is_togglable`), even though weapon rows never have `BaseItem.activation
    == "activatable"` (that field is only ever set for wondrous/ring/wand
    catalog rows) — `sheet.py`'s attack/damage readout reads this same flag."""
    gear_row = next((g for g in character.gear if g.item_id == item_id), None)
    if gear_row is None:
        raise HTTPException(status_code=404, detail="Item not found in inventory")
    item = db.get(BaseItem, item_id)
    has_togglable_ability = any(is_togglable(link.ability_id) for link in gear_row.special_abilities)
    if item is None or (item.activation != "activatable" and not has_togglable_ability):
        raise HTTPException(status_code=422, detail="This item cannot be toggled active/inactive")

    gear_row.is_active = not gear_row.is_active
    db.commit()
    refresh_played(db, character)
    return character


@play_router.patch("/class-abilities/{ability_id}/use", response_model=CharacterRead)
def use_class_ability(character: PlayedCharacter, ability_id: UUID, db: Annotated[Session, Depends(get_db)]) -> Character:
    """Consumes one use of a discrete N/day class ability or feat registered
    in `DAILY_LIMITS` that has no duration to track as a `CharacterEffect`
    (e.g. Entfesselter Barbar's Erneuerte Lebenskraft, an instantaneous
    once-per-day self-heal; or, since 2026-09-27, Betäubender Schlag when
    picked as an actual feat rather than a monk's automatic grant) — the
    counterpart to `use_gear`'s simple `uses_remaining_today` decrement.
    Ones that *do* have a duration (Kampfrausch) stay activated via
    `POST .../effects` instead, whose own daily-limit consumption happens
    through `advance_time`'s round-by-round ticking, not here.

    `source_type` is derived from which family's own `DAILY_LIMITS` slice
    `ability_id` belongs to (ids are globally unique across every catalog,
    the same guarantee every other merged registry in this app relies on)
    rather than taken as a request parameter — the route's own path segment
    predates feats being a valid source here, so it stays `class-abilities`
    for both.

    `POOL_COST_AT_ACTIVATION` (2026-10-17) sets how many pool points one use
    costs when that's more than 1 — e.g. the Paladin's Positive Energie
    fokussieren spends two Handauflegen uses (`POOL_SOURCE_ID` points it at
    that pool), Aura der Gerechtigkeit two Böses-niederstrecken uses."""
    context = _ability_context(db, character)
    source_type = "feat" if ability_id in FEAT_DAILY_LIMITS else "class_ability"
    remaining = remaining_today(db, character, context, ability_id, source_type=source_type)
    if remaining is None:
        raise HTTPException(status_code=422, detail="This ability has no daily-use limit")
    cost = POOL_COST_AT_ACTIVATION.get(ability_id, 1)
    if remaining < cost:
        raise HTTPException(status_code=422, detail="No uses remaining today")
    record_usage(db, character, ability_id, cost, context, source_type=source_type)

    db.commit()
    refresh_played(db, character)
    return character


def _reset_gear_daily_uses(db: Session, character: Character) -> None:
    """Resets every equipped-or-owned item's `uses_remaining_today` back to
    its catalog `uses_per_day` times however many the character owns
    (`CharacterGear.quantity` — two Perlen der Macht of the same grade means
    two restores/day, not one, see that field's docstring). Does not touch
    `charges_remaining` (wand charges never auto-reset) or `is_active`
    (toggled items keep their state across a rest). Shared by `rest` and
    `advance_time`'s "day" branch — both are meant to be a full rest (see
    `advance_time`'s docstring), so both must reset gear the same way; before
    this was split out, `advance_time("day")` silently skipped it, leaving a
    Perle der Macht never refilled by the app's only real-character "advance
    a day" UI action (the frontend has no button wired to `POST .../rest`
    itself, see `types/character.ts`'s `usesRemainingToday` docstring)."""
    if not character.gear:
        return
    items = {
        item.id: item
        for item in db.scalars(select(BaseItem).where(BaseItem.id.in_([g.item_id for g in character.gear]))).all()
    }
    for gear_row in character.gear:
        item = items.get(gear_row.item_id)
        if item is not None and item.uses_per_day is not None:
            gear_row.uses_remaining_today = item.uses_per_day * gear_row.quantity


@play_router.post("/rest", response_model=CharacterRead)
def rest(character: PlayedCharacter, db: Annotated[Session, Depends(get_db)]) -> Character:
    """Deliberately narrow pull-forward of roadmap slice 5's "rest" concept
    (decided 2026-08-04, see roadmap.md's "Wondrous-Item-Katalog mit echter
    Attributsboni-Wirkung") — resets gear's daily uses (`_reset_gear_daily_uses`)
    and (2026-08-12) any `DAILY_LIMITS` class/race-ability pool
    (`rules/daily_limits.py`) back to nothing used."""
    _reset_gear_daily_uses(db, character)
    reset_daily_limits(db, character)
    reset_spell_preparations(db, character)

    db.commit()
    refresh_played(db, character)
    return character


ROUND_CONVERSION = {"round": 1, "minute": 10, "hour": 600}
ROUNDS_PER_DAY = 24 * ROUND_CONVERSION["hour"]


def _first_check_in(frequency_rounds: int | None, incubation_remaining: int | None) -> int | None:
    """The first periodic save is due when the incubation ends, or after one
    frequency interval without one."""
    return 0 if frequency_rounds is not None and incubation_remaining else frequency_rounds


def _tick_effect(effect: CharacterEffect, rounds: int) -> None:
    """Advances one effect's countdowns. The save countdown only starts once
    the incubation is over, with whatever is left of `rounds`."""
    after_incubation = rounds
    if effect.incubation_remaining is not None:
        after_incubation = max(0, rounds - effect.incubation_remaining)
        effect.incubation_remaining = max(0, effect.incubation_remaining - rounds)
    if effect.duration_remaining is not None:
        effect.duration_remaining = max(0, effect.duration_remaining - rounds)
    if effect.next_check_in is not None:
        effect.next_check_in = max(0, effect.next_check_in - after_incubation)


def _get_character_effect(character: Character, effect_id: UUID) -> CharacterEffect:
    effect = next((e for e in character.effects if e.id == effect_id), None)
    if effect is None:
        raise HTTPException(status_code=404, detail="Effect not found")
    return effect


def _ability_context(db: Session, character: Character) -> CharacterContext:
    """A `CharacterContext` populated with just the raw inputs a class-
    ability handler needs outside `sheet.py`'s full build (`ability_scores`,
    `character_level`, `level_counts_by_root_id`, `favored_class_bonus_pick_counts`
    — the last needed so a `DAILY_LIMITS` handler an ARG racial favored-class
    bonus augments, e.g. Entfesselter Barbar's Kampfrausch rounds/day, sees
    the same total here — activation/rest/advance-time — as `sheet.py`
    displays) — same "every field defaults to empty, a handler that never
    reads a given field is unaffected" usage `rules/speed.py`'s
    `_NO_CHARACTER_CONTEXT` already relies on."""
    race_mods = race_ability_score_mods(db, character.race_id)
    effective_scores = full_effective_ability_scores(db, character, race_mods)
    level_counts_by_root_id: dict[UUID, int] = {}
    for lvl in character.levels:
        level_counts_by_root_id[lvl.base_class_id] = level_counts_by_root_id.get(lvl.base_class_id, 0) + 1
    # Sekundärklasse levels, as on the sheet — a daily limit scaling with
    # them (Elementare Verwüstung) must come out the same here.
    level_counts_by_root_id.update(secondary_granted_ability_ids_and_levels(db, character)[1])
    return CharacterContext(
        ability_scores=effective_scores,
        character_level=character.level,
        level_counts_by_root_id=level_counts_by_root_id,
        favored_class_bonus_pick_counts=favored_class_bonus_pick_counts(character),
    )


def _expire_effect(db: Session, character: Character, effect: CharacterEffect) -> CharacterEffect | None:
    """Shared cleanup for every place a `CharacterEffect` row ends (manual
    removal, natural duration expiry, daily-limit exhaustion, a full rest) —
    an ability registered in `TEMP_HP_GRANTS` loses its temp HP the moment
    its effect ends (PF1e: Kampfrausch's temp HP doesn't outlive the rage),
    and one registered in `ON_END` grants its own follow-up condition (e.g.
    Kampfrausch -> Erschöpft), returned here (not yet committed/refreshed)
    so `advance_time` can include it in the same response instead of the
    frontend only seeing it after a later fetch."""
    if effect.source_id in TEMP_HP_GRANTS:
        character.temporary_hit_points = 0
    on_end = ON_END.get(effect.source_id)
    follow_up: CharacterEffect | None = None
    if on_end is not None:
        condition_id, duration_rounds = on_end(_ability_context(db, character))
        follow_up = CharacterEffect(
            character_id=character.id,
            campaign_character_id=character.occurrence_id,
            source_type="condition",
            source_id=condition_id,
            duration_remaining=duration_rounds,
        )
        db.add(follow_up)
    db.delete(effect)
    return follow_up


@play_router.post("/effects", response_model=EffectRead, status_code=201)
def activate_effect(
    character: PlayedCharacter, body: EffectActivate, db: Annotated[Session, Depends(get_db)]
) -> CharacterEffect:
    """Activates a persistent effect (roadmap slice 5) — whether this
    specific character actually knows/has the referenced spell/ability/feat
    isn't checked here (slice 6's "legality checks"), only that the
    reference resolves and, for spell/class_ability/feat, is flagged
    `is_persistent_effect`.

    Ability ids registered in `rules/handlers.py`'s `DAILY_LIMITS` (e.g.
    Kampfrausch) are rejected once today's pool is exhausted
    (`rules/daily_limits.py`'s `remaining_today`) — for most such ids the
    pool itself isn't consumed here, only checked; `advance_time` is what
    actually spends it round by round. The one exception is
    `POOL_COST_AT_ACTIVATION` (e.g. Kampfmagus's Arkaner Vorrat): those ids'
    pool cost is a flat amount paid right here, once, instead of accruing
    per round of active duration — see that registry's own docstring for
    why the two shapes need telling apart, and `advance_time` for the other
    half (skipping its own per-round debit for these same ids). Ones
    registered in `TEMP_HP_GRANTS` grant their temp HP directly onto
    `Character.temporary_hit_points` at this same moment. None of this
    applies to a feat like Heftiger Angriff (no resource pool, no temp HP),
    so those dicts simply have no entry for its id and every check is a
    no-op for it.

    `target_item_id`, if given, must be a `BaseItem` id this character
    actually carries (`CharacterGear.item_id`, same key every other gear
    endpoint uses — `models.effect.CharacterEffect`'s docstring) — an effect
    can't target an item the character doesn't have.

    `option_ids` (2026-10-29, Tieraspekt) are required for an ability with
    `BaseClassAbilityEffectOption` rows — at least one, at most
    `EFFECT_OPTION_LIMITS` allows, no duplicates, each one of its own
    options — and rejected for every other source. Such an activation
    replaces the character's active effect of the same ability (picking
    other aspects is a new activation), paying the pool cost again. A
    `COMPANION_EFFECT_IDS` ability needs a companion.

    A form source (`rules/handlers.py`'s `FORM_SOURCE_HANDLERS`: Tiergestalt,
    Bestiengestalt) needs `form_spell_id` + `creature_id` from what it offers
    right now (`app/forms.py`); the new form replaces any active one. A
    Tiergestalt activation pays one daily use (`POOL_COST_AT_ACTIVATION`)."""
    if body.source_type == "spell":
        spell = db.get(BaseSpell, body.source_id)
        if spell is None or not spell.is_persistent_effect:
            raise HTTPException(status_code=422, detail="Not a persistent-effect spell")
    elif body.source_type == "class_ability":
        ability = db.get(BaseClassAbility, body.source_id)
        if ability is None or not ability.is_persistent_effect:
            raise HTTPException(status_code=422, detail="Not a persistent-effect class ability")
    elif body.source_type == "feat":
        feat = db.get(BaseFeat, body.source_id)
        if feat is None or not feat.is_persistent_effect:
            raise HTTPException(status_code=422, detail="Not a persistent-effect feat")
    else:
        if db.get(BaseCondition, body.source_id) is None:
            raise HTTPException(status_code=422, detail="Unknown condition")

    if body.target_item_id is not None:
        if not any(g.item_id == body.target_item_id for g in character.gear):
            raise HTTPException(status_code=422, detail="target_item_id is not this character's gear")

    allowed_options = (
        set(
            db.scalars(
                select(BaseClassAbilityEffectOption.option_ability_id).where(
                    BaseClassAbilityEffectOption.parent_ability_id == body.source_id
                )
            )
        )
        if body.source_type == "class_ability"
        else set()
    )
    if allowed_options:
        limit = EFFECT_OPTION_LIMITS.get(body.source_id, lambda _context: 1)(master_context(db, character))
        if not body.option_ids or len(body.option_ids) > limit:
            raise HTTPException(status_code=422, detail=f"Pick between 1 and {limit} options")
        if len(set(body.option_ids)) != len(body.option_ids) or not set(body.option_ids) <= allowed_options:
            raise HTTPException(status_code=422, detail="Unknown or repeated option")
    elif body.option_ids:
        raise HTTPException(status_code=422, detail="This effect has no options")
    if body.source_id in COMPANION_EFFECT_IDS and not has_companion(db, character):
        raise HTTPException(status_code=422, detail="This effect needs a companion")

    context = _ability_context(db, character)
    form_error = validate_form_pick(db, context, body.source_id, body.form_spell_id, body.creature_id)
    if form_error is not None:
        raise HTTPException(status_code=422, detail=form_error)
    activation_cost = POOL_COST_AT_ACTIVATION.get(body.source_id)
    remaining = remaining_today(db, character, context, body.source_id)
    if activation_cost is not None:
        if remaining is not None and activation_cost > remaining:
            raise HTTPException(status_code=422, detail="Not enough pool points left today")
    elif remaining is not None and remaining <= 0:
        raise HTTPException(status_code=422, detail="No uses/rounds of this ability left today")

    effect = CharacterEffect(
        character_id=character.id,
        campaign_character_id=character.occurrence_id,
        source_type=body.source_type,
        source_id=body.source_id,
        level=body.level,
        incubation_remaining=body.incubation_remaining,
        duration_remaining=body.duration_remaining,
        frequency_rounds=body.frequency_rounds,
        next_check_in=_first_check_in(body.frequency_rounds, body.incubation_remaining),
        successes_required=body.successes_required,
        target_item_id=body.target_item_id,
        options=[CharacterEffectOption(option_ability_id=option_id) for option_id in body.option_ids],
        form_spell_id=body.form_spell_id,
        creature_id=body.creature_id,
    )
    if allowed_options:
        for previous in [e for e in character.effects if e.source_id == body.source_id]:
            _expire_effect(db, character, previous)
            character.effects.remove(previous)
    if body.creature_id is not None:
        # One form at a time: a new form replaces the old one, whatever its
        # source (Gestaltwechsel rules).
        for previous in [e for e in character.effects if is_form_effect(e)]:
            _expire_effect(db, character, previous)
            character.effects.remove(previous)
    character.effects.append(effect)

    if activation_cost is not None:
        record_usage(db, character, body.source_id, activation_cost, context)

    temp_hp_grant = TEMP_HP_GRANTS.get(body.source_id)
    if temp_hp_grant is not None:
        character.temporary_hit_points = temp_hp_grant(context)

    db.commit()
    db.refresh(effect)
    return effect


@play_router.post("/afflictions", response_model=EffectRead, status_code=201)
def add_custom_affliction(
    character: PlayedCharacter, body: CustomAfflictionCreate, db: Annotated[Session, Depends(get_db)]
) -> CharacterEffect:
    """A poison/disease the player describes themselves, for this character
    only. From here on it is an ordinary active effect: `advance-time`,
    `save-result` and `DELETE .../effects/{id}` all apply to it."""
    effect = CharacterEffect(
        source_type="custom",
        source_id=uuid4(),
        custom_name=body.name,
        custom_type=body.type,
        save_type=body.save_type,
        save_dc=body.save_dc,
        damage_ability=body.damage_ability,
        damage_kind=body.damage_kind,
        damage_dice=body.damage_dice,
        incubation_remaining=body.incubation_remaining,
        frequency_rounds=body.frequency_rounds,
        next_check_in=_first_check_in(body.frequency_rounds, body.incubation_remaining),
        saves_remaining=body.saves_total,
        successes_required=body.successes_required,
    )
    character.effects.append(effect)
    db.commit()
    db.refresh(effect)
    return effect


@play_router.put("/ability-damage", status_code=204)
def update_ability_damage(
    character: PlayedCharacter, body: AbilityDamageUpdate, db: Annotated[Session, Depends(get_db)]
) -> None:
    set_ability_damage(character, body.ability, body.kind, body.amount)
    db.commit()


@play_router.delete("/effects/{effect_id}", status_code=204)
def remove_effect(character: PlayedCharacter, effect_id: UUID, db: Annotated[Session, Depends(get_db)]) -> None:
    effect = _get_character_effect(character, effect_id)
    _expire_effect(db, character, effect)
    db.commit()


@play_router.post("/effects/{effect_id}/save-result", response_model=EffectRead)
def record_effect_save_result(
    character: PlayedCharacter, effect_id: UUID, body: EffectSaveResult, db: Annotated[Session, Depends(get_db)]
) -> EffectRead:
    effect = _get_character_effect(character, effect_id)
    if effect.frequency_rounds is None:
        raise HTTPException(status_code=422, detail="This effect has no periodic save to record")

    if not body.success and effect.damage_ability is not None:
        amount = int(effect.damage_dice) if effect.damage_dice.isdigit() else body.damage_amount
        if amount is None:
            raise HTTPException(status_code=422, detail="damage_amount is required for rolled damage")
        add_ability_damage(character, effect.damage_ability, effect.damage_kind, amount)

    effect.next_check_in = effect.frequency_rounds
    cured = False
    if body.success:
        effect.successes_current += 1
        cured = effect.successes_required is not None and effect.successes_current >= effect.successes_required
    else:
        effect.successes_current = 0
    if effect.saves_remaining is not None:
        effect.saves_remaining = max(0, effect.saves_remaining - 1)
    ended = cured or effect.saves_remaining == 0

    # Built from the still-attached, not-yet-committed row rather than
    # returned after commit: if `ended`, the row is about to be deleted, and
    # a deleted-then-expired ORM instance can't be re-read for serialization.
    result = EffectRead.model_validate(effect)
    if ended:
        db.delete(effect)
    db.commit()
    return result


def advance_effects(db: Session, character: Character, unit: str) -> list[CharacterEffect]:
    """Ticks every active effect's countdowns forward by one unit (roadmap
    slice 5) — round=1/minute=10/hour=600, same conversion the mock's time
    buttons already use. "day" is a full rest: plain-duration effects (no
    `frequency_rounds`) are removed outright, gear's daily uses/spell
    preparations/`DAILY_LIMITS` pools all reset (`_reset_gear_daily_uses`,
    same reset `POST .../rest` does — this is the only "advance a day" action
    the real-character UI actually calls, `POST .../rest` itself has no
    button wired to it) and ability damage heals by 1 per ability;
    frequency-tracked effects (poison/disease) survive the rest, as in PF1e,
    and only have their countdowns advanced by a day. Also kept are `COMPANION_EFFECT_IDS` effects (the
    Jäger's aspect on the companion lasts until changed).

    For a real round/minute/hour tick, an effect registered in
    `DAILY_LIMITS` (e.g. Kampfrausch) also spends that many rounds from its
    daily pool (`record_usage`) and ends the moment the pool runs out — this
    is what actually enforces the limit `activate_effect` only checks, not a
    separate timer of its own. Any effect that ends here (either way) goes
    through `_expire_effect`, whose own follow-up effect (if any, e.g.
    Erschöpft) is included in the response so the frontend sees it without
    a separate fetch."""
    remaining: list[CharacterEffect] = []
    if unit == "day":
        _reset_gear_daily_uses(db, character)
        reset_daily_limits(db, character)
        reset_spell_preparations(db, character)
        heal_ability_damage_for_day(character)
        for effect in character.effects:
            if effect.frequency_rounds is None and effect.source_id not in COMPANION_EFFECT_IDS:
                follow_up = _expire_effect(db, character, effect)
                if follow_up is not None:
                    remaining.append(follow_up)
            else:
                if effect.frequency_rounds is not None:
                    _tick_effect(effect, ROUNDS_PER_DAY)
                remaining.append(effect)
    elif character.effects:
        rounds = ROUND_CONVERSION[unit]
        context = _ability_context(db, character)
        for effect in character.effects:
            _tick_effect(effect, rounds)

            # `POOL_COST_AT_ACTIVATION` ids (e.g. Arkaner Vorrat's weapon
            # buff) already paid their pool cost once, in full, at
            # `activate_effect` time — ticking rounds here must not debit
            # the pool a second time (contrast Kampfrausch, whose
            # rounds/day pool *is* its own active duration, drained
            # exactly this way).
            daily_remaining = (
                None
                if effect.source_id in POOL_COST_AT_ACTIVATION
                else record_usage(db, character, effect.source_id, rounds, context)
            )
            expired = (effect.frequency_rounds is None and effect.duration_remaining == 0) or (
                daily_remaining is not None and daily_remaining <= 0
            )
            if expired:
                follow_up = _expire_effect(db, character, effect)
                if follow_up is not None:
                    remaining.append(follow_up)
            else:
                remaining.append(effect)
    return remaining


@play_router.post("/advance-time", response_model=list[EffectRead])
def advance_time(
    character: PlayedCharacter, body: AdvanceTime, db: Annotated[Session, Depends(get_db)]
) -> list[CharacterEffect]:
    """See `advance_effects`."""
    remaining = advance_effects(db, character, body.unit)
    db.commit()
    for effect in remaining:
        db.refresh(effect)
    return remaining


@play_router.delete("/gear/{item_id}", status_code=204)
def remove_gear(character: PlayedCharacter, item_id: UUID, db: Annotated[Session, Depends(get_db)]) -> None:
    gear_row = next((g for g in character.gear if g.item_id == item_id), None)
    if gear_row is None:
        raise HTTPException(status_code=404, detail="Item not found in inventory")
    db.delete(gear_row)
    db.commit()


@play_router.post("/wands", response_model=CharacterRead, status_code=201)
def add_wand(character: PlayedCharacter, body: WandCreate, db: Annotated[Session, Depends(get_db)]) -> Character:
    """Give a character a new wand storing `spell_id`, with a full charge
    counter. Each call creates a separate wand (see `CharacterWand`), so two
    wands — even of the same spell — count their charges independently. Only
    a spell some class actually has on its list can be stored (a wand holds a
    spell of grade 4 or lower, PF1e RAW)."""
    if db.get(BaseSpell, body.spell_id) is None:
        raise HTTPException(status_code=422, detail="Unknown spell_id")
    min_grade = db.scalar(select(func.min(BaseClassSpell.grade)).where(BaseClassSpell.spell_id == body.spell_id))
    if min_grade is None:
        raise HTTPException(status_code=422, detail="Spell is on no class spell list")
    if min_grade > 4:
        raise HTTPException(status_code=422, detail="A wand can only store a spell of grade 4 or lower")
    character.wands.append(CharacterWand(spell_id=body.spell_id))
    db.commit()
    refresh_played(db, character)
    return character


@play_router.patch("/wands/{wand_id}/use", response_model=CharacterRead)
def use_wand(character: PlayedCharacter, wand_id: UUID, db: Annotated[Session, Depends(get_db)]) -> Character:
    """Spend one charge of this wand — never resets on its own."""
    wand = next((w for w in character.wands if w.id == wand_id), None)
    if wand is None:
        raise HTTPException(status_code=404, detail="Wand not found")
    if wand.charges_remaining <= 0:
        raise HTTPException(status_code=422, detail="No charges remaining")
    wand.charges_remaining -= 1
    db.commit()
    refresh_played(db, character)
    return character


@play_router.delete("/wands/{wand_id}", status_code=204)
def remove_wand(character: PlayedCharacter, wand_id: UUID, db: Annotated[Session, Depends(get_db)]) -> None:
    wand = next((w for w in character.wands if w.id == wand_id), None)
    if wand is None:
        raise HTTPException(status_code=404, detail="Wand not found")
    db.delete(wand)
    db.commit()


@play_router.put("/slots/{slot_key}", response_model=CharacterRead)
def update_slot(
    character: PlayedCharacter, slot_key: str, body: SlotUpdate, db: Annotated[Session, Depends(get_db)]
) -> Character:
    """Equip/unequip into one of the paperdoll slots. `rules/equipment_slots.py`'s
    `SLOT_CATEGORY` gives the required `BaseItem.category`; for the 12
    wondrous/ring slots, which share a category between several slots,
    `SLOT_TO_ITEM_SLOT` additionally checks `BaseItem.slot` against the
    requested slot key (both ring slots accept `BaseItem.slot == "ring"`).

    The two weapon slots plus "schild" additionally cross-clear each other
    per `rules/equipment_slots.py`'s `OFF_HAND_SLOTS` docstring: a
    two-handed "hauptwaffe" weapon (`BaseItem.hands == "two"`) clears
    whatever "nebenwaffe" held, equipping into "nebenwaffe" is rejected
    outright while "hauptwaffe" holds a two-handed weapon, and "nebenwaffe"/
    "schild" clear each other since both claim the off hand."""
    required_category = SLOT_CATEGORY.get(slot_key)
    if required_category is None:
        raise HTTPException(status_code=422, detail=f"Unknown or unsupported slot '{slot_key}'")
    required_item_slot = SLOT_TO_ITEM_SLOT.get(slot_key)

    # Unequip whatever currently holds this slot (only one item per slot).
    for gear_row in character.gear:
        if gear_row.equipped_slot == slot_key:
            gear_row.equipped_slot = None

    if body.item_id is not None:
        gear_row = next((g for g in character.gear if g.item_id == body.item_id), None)
        if gear_row is None:
            raise HTTPException(status_code=422, detail="Item is not in this character's inventory")
        item = db.get(BaseItem, body.item_id)
        if (
            item is None
            or item.category != required_category
            or (required_item_slot is not None and item.slot != required_item_slot)
        ):
            raise HTTPException(status_code=422, detail=f"Item does not fit slot '{slot_key}'")

        if slot_key == "nebenwaffe":
            main_hand = next((g for g in character.gear if g.equipped_slot == "hauptwaffe"), None)
            main_hand_item = db.get(BaseItem, main_hand.item_id) if main_hand is not None else None
            if main_hand_item is not None and main_hand_item.hands == "two":
                raise HTTPException(
                    status_code=422, detail="Hauptwaffe ist zweihändig — Nebenhand ist nicht frei"
                )

        gear_row.equipped_slot = slot_key

        if slot_key == "hauptwaffe" and item.hands == "two":
            for other in character.gear:
                if other.equipped_slot == "nebenwaffe":
                    other.equipped_slot = None
        elif slot_key in OFF_HAND_SLOTS:
            other_slot = next(s for s in OFF_HAND_SLOTS if s != slot_key)
            for other in character.gear:
                if other.equipped_slot == other_slot:
                    other.equipped_slot = None

    db.commit()
    refresh_played(db, character)
    return character


@router.patch("/{character_id}/role", response_model=CharacterRead)
def change_role(character_id: UUID, body: RoleUpdate, db: Annotated[Session, Depends(get_db)]) -> Character:
    """Turns a player character into an NPC or back, its companions along
    with it. Not while it takes part in a campaign, in either role."""
    character = db.get(Character, character_id)
    if character is None:
        raise HTTPException(status_code=404, detail="Character not found")
    if character.master_character_id is not None:
        raise HTTPException(status_code=422, detail="Ein Gefährte wechselt zusammen mit seinem Meister")
    if character.role == "monster":
        raise HTTPException(status_code=422, detail="Ein Monster kann kein Spielercharakter werden")
    _check_user(db, body.role, body.user_id)
    campaign_name = db.scalar(
        select(Campaign.name)
        .join(CampaignCharacter, CampaignCharacter.campaign_id == Campaign.id)
        .where(CampaignCharacter.character_id == character.id, CampaignCharacter.ended_at.is_(None))
    )
    if campaign_name is not None:
        raise HTTPException(status_code=409, detail=f"{character.name} nimmt noch an „{campaign_name}“ teil")
    if body.role == "player" and (npc_class := next((c for c in character.class_memberships if c.base_class.is_npc_class), None)):
        raise HTTPException(
            status_code=422, detail=f"{npc_class.base_class.name} ist eine NSC-Klasse, kein Spielercharakter"
        )
    companions = db.scalars(select(Character).where(Character.master_character_id == character.id)).all()
    for changed in (character, *companions):
        changed.role = body.role
        changed.user_id = body.user_id
    db.commit()
    db.refresh(character)
    return character


@router.delete("/{character_id}", status_code=204)
def delete_character(character_id: UUID, db: Annotated[Session, Depends(get_db)]) -> None:
    character = db.get(Character, character_id)
    if character is None:
        raise HTTPException(status_code=404, detail="Character not found")
    # Companions (roadmap slice 10 step 2b): deleting a companion removes its
    # link; deleting a master removes its companions with it — a companion
    # without any master would have nothing to derive its level from.
    for link in db.scalars(
        select(CharacterCompanion).where(
            (CharacterCompanion.master_character_id == character.id)
            | (CharacterCompanion.companion_character_id == character.id)
        )
    ).all():
        companion = db.get(Character, link.companion_character_id) if link.master_character_id == character.id else None
        db.delete(link)
        db.flush()
        if companion is not None:
            db.delete(companion)
            db.flush()
    # Its occurrences first: their rows also reference the character.
    db.execute(delete(CampaignCharacter).where(CampaignCharacter.character_id == character.id))
    db.delete(character)
    db.commit()


def _archetypes_by_root_id(character: Character) -> dict[UUID, list[BaseClass]]:
    """The character's archetype `BaseClass` rows, keyed by their root's id
    (`class_memberships` holds one row per root-or-archetype class-taken)."""
    result: dict[UUID, list[BaseClass]] = {}
    for membership in character.class_memberships:
        if membership.base_class.arch_class_of is not None:
            result.setdefault(membership.base_class.arch_class_of, []).append(membership.base_class)
    return result


def _class_selections_and_roots(db: Session, character: Character) -> tuple[list[ClassSelection], list[BaseClass]]:
    """Reconstructs the character's current classes-taken as `ClassSelection`s
    plus their resolved root `BaseClass` rows — the exact shape
    `_skill_points_total`/`_feat_max` accept — so `level_up_character` can
    call those creation-time budget functions unchanged, once for the
    character's classes before this level and once after, and diff the two
    for this level's own delta rather than writing new budget arithmetic."""
    selections = [ClassSelection.model_validate(entry) for entry in character.classes]
    # Not `resolve_root_class`: an existing companion's pseudo class must
    # resolve here even though a player may never pick it.
    roots = [
        db.scalar(select(BaseClass).where(BaseClass.name == selection.class_name, BaseClass.arch_class_of.is_(None)))
        for selection in selections
    ]
    return selections, roots


def _apply_target_to_selections(
    classes_before: list[ClassSelection],
    roots_before: list[BaseClass],
    receiving_root: BaseClass,
    is_new_class: bool,
) -> tuple[list[ClassSelection], list[BaseClass]]:
    """The character's classes-taken *after* this level-up: either the
    receiving class's level bumped by one, or (multiclassing) a brand-new
    level-1 entry appended."""
    if is_new_class:
        new_selection = ClassSelection(class_name=receiving_root.name, level=1)
        return classes_before + [new_selection], roots_before + [receiving_root]

    classes_after = [
        ClassSelection(
            class_name=selection.class_name,
            level=selection.level + 1 if root.id == receiving_root.id else selection.level,
            archetypes=selection.archetypes,
            options=selection.options,
        )
        for selection, root in zip(classes_before, roots_before)
    ]
    return classes_after, roots_before


def _character_replaced_ability_ids(db: Session, character: Character) -> set[UUID]:
    """Reconstructs `create_character`'s `seen_replaced_ability_ids` for an
    already-existing character, from its stored alt-trait *names*
    (`Character.alt_traits`) rather than a fresh request body — re-resolves
    each name via the same `resolve_alt_trait` creation uses, since the
    'replaces' ability-id set is derived from the trait name at lookup time,
    not itself persisted anywhere."""
    replaced: set[UUID] = set()
    for trait_name in character.alt_traits:
        resolved = resolve_alt_trait(db, character.race_id, trait_name)
        if resolved is not None:
            _, replaces = resolved
            replaced |= replaces
    return replaced


@router.post("/{character_id}/level-up", response_model=CharacterRead, status_code=201)
def level_up_character(character_id: UUID, body: LevelUp, db: Annotated[Session, Depends(get_db)]) -> Character:
    """Adds exactly one new `CharacterLevel` to an existing character
    (roadmap slice 7, thin). Reuses creation's own validation/budget
    functions wherever possible (see module docstrings on
    `_class_selections_and_roots`/`_apply_target_to_selections`) rather than
    re-deriving PF1e's level-up math a second time."""
    character = db.get(Character, character_id)
    if character is None:
        raise HTTPException(status_code=404, detail="Character not found")
    if character.master_character_id is not None:
        return _complete_companion_level(db, character, body)
    if any(level.base_class.creature_type is not None for level in character.levels):
        raise HTTPException(status_code=422, detail="A monster with racial hit dice has no level-up")
    if body.hit_points is None:
        raise HTTPException(status_code=422, detail="hit_points is required")

    classes_before, roots_before = _class_selections_and_roots(db, character)
    new_total_level = character.level + 1

    if body.target.mode == "existing":
        receiving_root = next((root for root in roots_before if root.id == body.target.base_class_id), None)
        if receiving_root is None:
            raise HTTPException(
                status_code=422, detail="target.base_class_id is not one of this character's classes"
            )
        is_new_class = False
        new_archetypes: list[BaseClass] = []
    else:
        receiving_root = resolve_root_class(db, body.target.class_name, role=character.role)
        if any(root.id == receiving_root.id for root in roots_before):
            raise HTTPException(
                status_code=422,
                detail=f"Character already has the class '{receiving_root.name}' — use target.mode 'existing'",
            )
        new_archetypes = [resolve_archetype(db, receiving_root, name) for name in body.target.archetypes]
        is_new_class = True

    if receiving_root.id == character.secondary_base_class_id:
        raise HTTPException(
            status_code=422,
            detail=f"Can't take real levels in '{receiving_root.name}' — it's this character's Sekundärklasse",
        )
    # This class-taken's archetype(s), for _resolve_casting_ability below
    # (arcane-prepared spellbook budget) — a brand-new class-taken uses what
    # was just submitted; an existing one already has its archetype choice
    # on class_memberships (one row per root-or-archetype BaseClass id),
    # not per level, so it's read from there regardless of whether this
    # level-up submits any existing_level_options at all.
    receiving_archetypes = (
        new_archetypes
        if is_new_class
        else [
            membership.base_class
            for membership in character.class_memberships
            if membership.base_class.arch_class_of == receiving_root.id
        ]
    )
    _check_alignment(
        character.alignment,
        [receiving_root],
        required=False,
        archetypes_by_root_id={receiving_root.id: receiving_archetypes},
    )

    classes_after, roots_after = _apply_target_to_selections(classes_before, roots_before, receiving_root, is_new_class)
    receiving_class_level = next(
        selection.level for selection, root in zip(classes_after, roots_after) if root.id == receiving_root.id
    )

    is_favored_level = not is_new_class and any(
        membership.base_class_id == receiving_root.id and membership.is_favored
        for membership in character.class_memberships
    )
    if body.favored_class_bonus is not None and not is_favored_level:
        raise HTTPException(
            status_code=422, detail="favored_class_bonus only applies when leveling up in the favored class"
        )
    if body.favored_class_bonus is None and is_favored_level:
        raise HTTPException(
            status_code=422, detail="This level is in the favored class — favored_class_bonus is required"
        )

    # Every favored_class_bonus value — "hp"/"skill" included, now real
    # `BaseClassOptionChoice` rows too (`add_generic_favored_class_bonus_choices.py`)
    # — folded into the same `existing_level_options` dict so it rides the
    # existing generic option-group validation/persistence machinery below
    # instead of needing its own parallel code path. The *effect* of "hp"/
    # "skill" (extra HP, extra skill-point budget) is still resolved by
    # matching the plain string further below, same as ever - only the
    # bookkeeping of *which* value was picked is now uniform.
    existing_level_options = dict(body.existing_level_options or {})
    if body.favored_class_bonus is not None:
        existing_level_options["favored_class_bonus"] = [body.favored_class_bonus]

    if is_new_class:
        _validate_options(
            db,
            receiving_root,
            body.target.options,
            receiving_class_level,
            race_id=character.race_id,
            archetype_ids={a.id for a in new_archetypes},
        )

    if not is_valid_rolled_hit_points(receiving_root.hit_dice, body.hit_points):
        raise HTTPException(status_code=422, detail=f"hit_points must be between 1 and {receiving_root.hit_dice}")

    ability_increase_eligible = new_total_level % 4 == 0
    if body.ability_increase is not None and not ability_increase_eligible:
        raise HTTPException(status_code=422, detail="ability_increase is only granted every 4th character level")
    if body.ability_increase is None and ability_increase_eligible:
        raise HTTPException(
            status_code=422, detail="This level grants an ability score increase — ability_increase is required"
        )
    # Snapshot the INT mod *before* applying this level's ability_increase:
    # PF1e ability-score bonuses are retroactive (unlike 3.5e's skill-point
    # exception — see http://paizo.com/threads/rzs2kpru&page=1?Int-and-Skills#9,
    # James Jacobs: "Skill ranks not being retroactive are a 3.5 convention we
    # specifically removed from the game"), so a permanent INT increase also
    # recomputes the skill points already-completed levels are owed. Feeding
    # the *old* mod into `classes_before`'s total below and the *new* mod
    # (post-mutation, further down) into `classes_after`'s total makes the
    # delta include that catch-up automatically, without tracking a separate
    # "already spent" counter.
    race_mods = race_ability_score_mods(db, character.race_id)
    pre_increase_int_mod = ability_mod(full_effective_ability_scores(db, character, race_mods)["IN"])

    if body.target.mode == "existing" and existing_level_options:
        if any(len(choices) > 1 for choices in existing_level_options.values()):
            raise HTTPException(
                status_code=422,
                detail="Only one pick is allowed per recurring option group at a single level-up",
            )
        # An existing class's level-up only submits *this* level's new
        # pick(s), not the character's full history (unlike creation/a new
        # class's initial level-up, `_validate_options`' docstring) - a
        # requires_choice_id prerequisite from an earlier level must be
        # checked against what's actually persisted already.
        already_chosen_ids = set(
            db.scalars(
                select(CharacterClassOption.choice_id).where(
                    CharacterClassOption.character_id == character.id,
                    CharacterClassOption.base_class_id == receiving_root.id,
                    CharacterClassOption.choice_id.is_not(None),
                )
            ).all()
        )
        current_archetype_ids = {a.id for a in receiving_archetypes}
        _validate_options(
            db,
            receiving_root,
            existing_level_options,
            receiving_class_level,
            already_chosen_ids,
            race_id=character.race_id,
            archetype_ids=current_archetype_ids,
        )

    seen_replaced_ability_ids = _character_replaced_ability_ids(db, character)
    # race_mods computed above, before the ability_increase mutation, for
    # pre_increase_int_mod — race doesn't change here, so it's reused as-is.
    # Unlike `create_character`'s own `_effective_ability_mod` (race/flex
    # only — a brand-new character owns no gear yet), a level-up character
    # can already have equipped ability-boosting gear (e.g. a "Gürtel der
    # großen Intelligenz") or ability damage, so this budget must read the
    # same full effective score `sheet.py`'s display and `_ability_context`
    # above already do — otherwise the skill/spell budget this endpoint
    # enforces silently diverges from what the wizard shows and the
    # character sheet displays.
    # This level's increase isn't on a level row yet (`new_level` below).
    effective_scores = full_effective_ability_scores(
        db, character, race_mods, pending_increase=body.ability_increase
    )

    def _effective_ability_mod(ability: str) -> int:
        return ability_mod(effective_scores[ability])

    race_skill_bonus = (
        1 if race_grants_bonus_skill_point_per_level(db, character.race_id, seen_replaced_ability_ids) else 0
    )
    favored_skill_bonus = 1 if body.favored_class_bonus == "skill" else 0
    skill_budget_delta = (
        _skill_points_total(classes_after, roots_after, _effective_ability_mod("IN"), race_skill_bonus)
        - _skill_points_total(classes_before, roots_before, pre_increase_int_mod, race_skill_bonus)
        + favored_skill_bonus
    )
    background_budget_delta = (
        background_skill_points_total(new_total_level) - background_skill_points_total(new_total_level - 1)
        if character.use_background_skills
        else 0
    )
    if _skill_ranks_exceed_budget(
        db, body.skill_ranks, skill_budget_delta, background_budget_delta, character.use_background_skills
    ):
        raise HTTPException(status_code=422, detail="skill_ranks exceed the skill points gained at this level")

    skills_by_id = {skill.id: skill for skill in db.scalars(select(BaseSkill)).all()}
    existing_skill_ranks = {
        (entry["skill_id"], entry["specialization_id"], entry["custom_specialization"]): entry["ranks"]
        for entry in character.skill_rank_details
    }
    for selection in body.skill_ranks:
        skill = skills_by_id.get(selection.skill_id)
        if skill is None:
            raise HTTPException(status_code=422, detail=f"Unknown skill id '{selection.skill_id}'")
        _validate_skill_specialization(db, skill, selection)
        # Per PF1e (http://prd.5footstep.de/Grundregelwerk/Fertigkeiten-erwerben):
        # the only cap on a single skill/specialization is total ranks <=
        # character level - a previously-untrained skill/specialization may
        # legally gain more than 1 new rank in one level-up, not just +1.
        key = (selection.skill_id, selection.specialization_id, selection.custom_specialization)
        if existing_skill_ranks.get(key, 0) + selection.ranks > new_total_level:
            raise HTTPException(status_code=422, detail=f"Ranks for skill '{skill.name}' would exceed character level")

    feat_budget_delta = _feat_max(
        db, character.race_id, classes_after, seen_replaced_ability_ids, character.secondary_base_class_id
    ) - _feat_max(db, character.race_id, classes_before, seen_replaced_ability_ids, character.secondary_base_class_id)
    if len(body.feats) > feat_budget_delta:
        raise HTTPException(status_code=422, detail="Too many feats chosen for this level")
    feats_by_id: dict[UUID, BaseFeat] = {}
    if body.feats:
        selected_feat_ids = {selection.feat_id for selection in body.feats}
        feats_by_id = {
            feat.id: feat for feat in db.scalars(select(BaseFeat).where(BaseFeat.id.in_(selected_feat_ids))).all()
        }
        known_spell_schools = set(db.scalars(select(BaseSpell.school).distinct()).all())
        already_known = {
            (
                entry["feat_id"],
                entry["chosen_weapon_id"],
                entry["chosen_skill_id"],
                entry["chosen_skill_id_2"],
                entry["chosen_spell_school"],
                entry["chosen_manifestation"],
            )
            for entry in character.feats
        }
        natural_attack_names = natural_weapon_facts(db, character).natural_attack_names
        for selection in body.feats:
            feat = feats_by_id.get(selection.feat_id)
            if feat is None:
                raise HTTPException(status_code=422, detail=f"Unknown feat id '{selection.feat_id}'")
            _validate_feat_sub_choice(db, feat, selection, known_spell_schools, natural_attack_names)
            key = (
                selection.feat_id,
                selection.chosen_weapon_id,
                selection.chosen_skill_id,
                selection.chosen_skill_id_2,
                selection.chosen_spell_school,
                selection.chosen_manifestation,
            )
            if key in already_known and not feat.is_repeatable:
                raise HTTPException(status_code=422, detail=f"'{feat.name}' with this sub-choice is already known")

    if body.spell_ids:
        class_def = _class_def(receiving_root.name) or {}
        spell_type = class_def.get("spellType", "none")
        if spell_type not in ("spontaneous", "arcane-prepared"):
            raise HTTPException(status_code=422, detail=f"{receiving_root.name} has no known-spell list to choose from")
        if len(set(body.spell_ids)) != len(body.spell_ids):
            raise HTTPException(status_code=422, detail="spell_ids contains a duplicate")

        grade_by_spell_id = {
            row.spell_id: row.grade
            for row in db.scalars(
                select(BaseClassSpell).where(
                    BaseClassSpell.base_class_id == receiving_root.effective_spell_list_class_id
                )
            ).all()
        }
        for spell_id in body.spell_ids:
            if spell_id not in grade_by_spell_id:
                raise HTTPException(status_code=422, detail=f"Spell not on {receiving_root.name}'s spell list")

        already_known_spells = set(character.spell_ids.get(str(receiving_root.id), []))
        if already_known_spells & set(body.spell_ids):
            raise HTTPException(status_code=422, detail="Spell is already known")

        # Persisted one-time picks from an earlier level (e.g. Mystiker's
        # heilfokus, chosen at 1st level and never resubmitted) plus this
        # level-up's own fresh submission, if any — same two sources
        # `receiving_choice_ids` further below reads, just needed earlier
        # here since the manual-pick rejection has to run before this
        # level's own options are persisted.
        persisted_choice_ids = set(
            db.scalars(
                select(CharacterClassOption.choice_id).where(
                    CharacterClassOption.character_id == character.id,
                    CharacterClassOption.base_class_id == receiving_root.id,
                    CharacterClassOption.choice_id.is_not(None),
                )
            ).all()
        )
        fresh_option_names = [
            name
            for names in (body.target.options if is_new_class else existing_level_options).values()
            for name in names
        ]
        chosen_choice_ids = persisted_choice_ids | _choice_ids_by_name(db, receiving_root.id, fresh_option_names)
        granted_spell_ids = granted_spell_ids_for_choices(db, receiving_root.id, chosen_choice_ids, receiving_class_level)
        for spell_id in body.spell_ids:
            if spell_id in granted_spell_ids:
                raise HTTPException(
                    status_code=422, detail=f"Spell already known automatically for {receiving_root.name}"
                )

        # A favored-class-bonus pick of "Halb-Ork (Mystiker)"/"Katzenvolk
        # (Mystiker)"/"Ork (Hexe)"/"Elf (Hexe)" grants one extra known spell
        # — but only once actually *spent* (used to justify a known spell
        # beyond the normal per-level delta) does it become a permanent
        # addition; a pick that goes unused this level-up is wasted, not
        # banked for a later one (deliberate, see `bonus_known_spell_slot`'s
        # docstring on why an unspent credit must not carry forward).
        # `this_level_bonus` is only ever this transaction's own *fresh*
        # pick — a bonus already spent at an earlier level is instead netted
        # back out, per grade, inside `spontaneous_grade_overflow`/
        # `arcane_prepared_overflows_budget` themselves (their own
        # `prior_surplus`/`prior_surplus_by_grade` parameters), not folded
        # into `bonus_available` here: a shared, cross-grade pool would let
        # a bonus already spent on one grade silently fund a brand-new pick
        # on a *different* grade at a later level-up, well beyond the one
        # extra spell it was ever worth (see those functions' own
        # docstrings — caught against real tester data, 2026-09-19).
        accessible_grades = known_grades(db, receiving_root.id, receiving_class_level)
        bonus_cap_grade = max(accessible_grades) - 1 if accessible_grades else -1
        this_level_bonus = 1 if bonus_known_spell_slot(receiving_root.name, body.favored_class_bonus) else 0
        prior_class_level = receiving_class_level - 1

        # A spell granted automatically by a chosen class option (e.g.
        # Mystiker's heilfokus/mystery/curse) never drew on the
        # spontaneous/arcane-prepared known-spell budget when it was
        # granted (same reasoning `create_character` already applies by
        # excluding these from `body.spell_ids` entirely) — so it must not
        # count as "already known" against that budget here either, even
        # though it lives in the same `character_spells` rows as a real
        # pick. Without this, a granted spell that happens to also be on
        # the class's own spell list (common — e.g. a heilfokus-granted
        # Cure Light Wounds is a genuine Mystiker spell) silently eats a
        # known-spell slot every level-up from then on.
        already_known_non_granted_spells = already_known_spells - granted_spell_ids

        if spell_type == "spontaneous":
            budget = spontaneous_known_budget(db, receiving_root.id, receiving_class_level)
            prior_budget = spontaneous_known_budget(db, receiving_root.id, prior_class_level)
            known_by_grade: dict[int, int] = {}
            for spell_id in already_known_non_granted_spells:
                grade = grade_by_spell_id.get(spell_id)
                if grade is not None:
                    known_by_grade[grade] = known_by_grade.get(grade, 0) + 1
            prior_surplus_by_grade = {
                grade: max(0, count - prior_budget.get(grade, 0)) for grade, count in known_by_grade.items()
            }
            bonus_available = this_level_bonus
            picked_by_grade: dict[int, int] = {}
            for spell_id in body.spell_ids:
                grade = grade_by_spell_id[spell_id]
                picked_by_grade[grade] = picked_by_grade.get(grade, 0) + 1
            overflow_grade = spontaneous_grade_overflow(
                picked_by_grade, known_by_grade, budget, prior_surplus_by_grade, bonus_cap_grade, bonus_available
            )
            if overflow_grade is not None:
                raise HTTPException(
                    status_code=422, detail=f"No grade {overflow_grade} spell slots available at this level"
                )
        else:  # arcane-prepared
            if any(grade_by_spell_id[spell_id] == 0 for spell_id in body.spell_ids):
                raise HTTPException(status_code=422, detail="Grade-0 spells are already known automatically")
            for spell_id in body.spell_ids:
                if grade_by_spell_id[spell_id] not in accessible_grades:
                    raise HTTPException(
                        status_code=422,
                        detail=f"Grade {grade_by_spell_id[spell_id]} not yet accessible for {receiving_root.name}",
                    )
            casting_ability = _resolve_casting_ability(receiving_root, receiving_archetypes)
            casting_ability_mod = _effective_ability_mod(casting_ability) if casting_ability else 0
            budget = arcane_prepared_budget(receiving_class_level, casting_ability_mod)
            prior_budget_flat = arcane_prepared_budget(prior_class_level, casting_ability_mod)
            known_non_grade0 = sum(
                1 for spell_id in already_known_non_granted_spells if grade_by_spell_id.get(spell_id, 0) != 0
            )
            prior_surplus_flat = max(0, known_non_grade0 - prior_budget_flat)
            bonus_available = this_level_bonus
            if arcane_prepared_overflows_budget(
                known_non_grade0,
                (grade_by_spell_id[sid] for sid in body.spell_ids),
                budget,
                prior_surplus_flat,
                bonus_cap_grade,
                bonus_available,
            ):
                raise HTTPException(status_code=422, detail="No spellbook slots available at this level")

    favored_hp_bonus = 1 if body.favored_class_bonus == "hp" else 0
    new_level = CharacterLevel(
        level=new_total_level,
        base_class_id=receiving_root.id,
        hit_points=body.hit_points + favored_hp_bonus,
        ability_increase=body.ability_increase,
    )
    character.levels.append(new_level)

    if is_new_class:
        character.class_memberships.append(CharacterClass(base_class_id=receiving_root.id, is_favored=False))
        for archetype in new_archetypes:
            character.class_memberships.append(CharacterClass(base_class_id=archetype.id))
        for group_key, choices in body.target.options.items():
            for choice in choices:
                choice_row = db.scalar(
                    select(BaseClassOptionChoice)
                    .join(BaseClassOptionGroup, BaseClassOptionGroup.id == BaseClassOptionChoice.group_id)
                    .where(
                        BaseClassOptionGroup.base_class_id == receiving_root.id,
                        BaseClassOptionGroup.key == group_key,
                        BaseClassOptionChoice.name == choice,
                    )
                )
                character.class_options.append(
                    CharacterClassOption(
                        base_class_id=receiving_root.id,
                        group_key=group_key,
                        choice=choice,
                        choice_id=choice_row.id if choice_row is not None else None,
                        level=new_level,
                    )
                )
    elif existing_level_options:
        for group_key, choices in existing_level_options.items():
            for choice in choices:
                choice_row = db.scalar(
                    select(BaseClassOptionChoice)
                    .join(BaseClassOptionGroup, BaseClassOptionGroup.id == BaseClassOptionChoice.group_id)
                    .where(
                        BaseClassOptionGroup.base_class_id == receiving_root.id,
                        BaseClassOptionGroup.key == group_key,
                        BaseClassOptionChoice.name == choice,
                    )
                )
                character.class_options.append(
                    CharacterClassOption(
                        base_class_id=receiving_root.id,
                        group_key=group_key,
                        choice=choice,
                        choice_id=choice_row.id if choice_row is not None else None,
                        level=new_level,
                    )
                )

    # Fixed bonus spells this class's chosen option (e.g. Hexe's Schutzherr)
    # or the class itself (the Jäger's summon spells) grants automatically
    # at the level just reached (`granted_option_choice_spells`,
    # `rules/spells.py`) — the DB query below sees both this level-up's own
    # fresh picks (autoflushed) and any one-time pick (Schutzherr,
    # Blutlinie, ...) already made at an earlier level, since it's never
    # resubmitted at later level-ups.
    receiving_choice_ids = set(
        db.scalars(
            select(CharacterClassOption.choice_id).where(
                CharacterClassOption.character_id == character.id,
                CharacterClassOption.base_class_id == receiving_root.id,
                CharacterClassOption.choice_id.is_not(None),
            )
        ).all()
    )
    already_known = {
        (receiving_root.id, spell_id) for spell_id in character.spell_ids.get(str(receiving_root.id), [])
    }
    new_level.spells.extend(
        granted_option_choice_spells(
            db,
            receiving_root.id,
            receiving_class_level,
            receiving_choice_ids,
            already_known,
            min_level=receiving_class_level,
        )
    )

    for selection in body.skill_ranks:
        new_level.skill_ranks.append(
            CharacterSkillRank(
                skill_id=selection.skill_id,
                specialization_id=selection.specialization_id,
                custom_specialization=selection.custom_specialization,
                ranks=selection.ranks,
            )
        )
    for selection in body.feats:
        new_level.feats.append(
            CharacterFeat(
                feat_id=selection.feat_id,
                chosen_weapon_id=selection.chosen_weapon_id,
                chosen_skill_id=selection.chosen_skill_id,
                chosen_skill_id_2=selection.chosen_skill_id_2,
                chosen_spell_school=selection.chosen_spell_school,
                chosen_manifestation=selection.chosen_manifestation,
            )
        )
    for spell_id in body.spell_ids:
        new_level.spells.append(CharacterSpell(base_class_id=receiving_root.id, spell_id=spell_id))

    # A higher master level can raise a companion's effective level: add
    # its missing HD in this same transaction (roadmap slice 10 step 3).
    db.flush()
    sync_companion_hit_dice(db, character)

    db.commit()
    db.refresh(character)
    return character


def _complete_companion_level(db: Session, companion: Character, body: LevelUp) -> Character:
    """The level-up endpoint's companion mode (roadmap slice 10 step 3):
    makes the choices of the companion's lowest open HD (`choices_pending`,
    set by creation and the HD sync) instead of adding a level — a
    companion's HD follow its master, never its own level-up. Reuses the
    PC level-up's budget helpers with the pseudo class "Tiergefährte"; on
    top of them the companion's own rules: HP only if still open, no
    favored class/options/spells, skills limited to "Tierfertigkeiten"
    while IN < 3, and no GAB +1 feat as the first feat."""
    pending = pending_levels(companion)
    if not pending:
        raise HTTPException(status_code=422, detail="This companion has no open hit dice")
    level = pending[0]
    hit_die = level.level
    pseudo_class = companion_class(db)

    if body.target.mode != "existing" or body.target.base_class_id != pseudo_class.id:
        raise HTTPException(status_code=422, detail=f"A companion's target must be '{pseudo_class.name}'")
    if body.favored_class_bonus is not None or body.existing_level_options or body.spell_ids:
        raise HTTPException(status_code=422, detail="Companions have no favored class, class options or spells")

    if level.hit_points is None:
        if body.hit_points is None:
            raise HTTPException(status_code=422, detail="hit_points is required for this hit die")
        if not is_valid_rolled_hit_points(pseudo_class.hit_dice, body.hit_points):
            raise HTTPException(status_code=422, detail=f"hit_points must be between 1 and {pseudo_class.hit_dice}")
    elif body.hit_points is not None:
        raise HTTPException(status_code=422, detail="This hit die's hit points are already set")

    ability_increase_eligible = hit_die % 4 == 0
    if body.ability_increase is not None and not ability_increase_eligible:
        raise HTTPException(status_code=422, detail="ability_increase is only granted every 4th hit die")
    if body.ability_increase is None and ability_increase_eligible:
        raise HTTPException(
            status_code=422, detail="This hit die grants an ability score increase — ability_increase is required"
        )
    race_mods = race_ability_score_mods(db, companion.race_id)
    pre_increase_int_mod = ability_mod(full_effective_ability_scores(db, companion, race_mods)["IN"])
    # Stored on the level row further down (`level.ability_increase`).
    int_mod = ability_mod(
        full_effective_ability_scores(db, companion, race_mods, pending_increase=body.ability_increase)["IN"]
    )

    # Same per-HD formula as `_skill_points_total` (max(1, base + IN) per
    # HD, IN retroactive), for HD `hit_die` vs. the HD before it.
    base = pseudo_class.skill_points_base
    skill_budget = max(1, base + int_mod) * hit_die - max(1, base + pre_increase_int_mod) * (hit_die - 1)
    if _skill_ranks_exceed_budget(db, body.skill_ranks, skill_budget, 0, False):
        raise HTTPException(status_code=422, detail="skill_ranks exceed the skill points gained at this hit die")
    allowed = allowed_skill_ids(pseudo_class, companion_intelligence(db, companion))
    skills_by_id = {skill.id: skill for skill in db.scalars(select(BaseSkill)).all()}
    existing_skill_ranks = {
        (entry["skill_id"], entry["specialization_id"], entry["custom_specialization"]): entry["ranks"]
        for entry in companion.skill_rank_details
    }
    for rank in body.skill_ranks:
        skill = skills_by_id.get(rank.skill_id)
        if skill is None:
            raise HTTPException(status_code=422, detail=f"Unknown skill id '{rank.skill_id}'")
        _validate_skill_specialization(db, skill, rank)
        if allowed is not None and skill.id not in allowed:
            raise HTTPException(
                status_code=422, detail=f"'{skill.name}' isn't a companion skill (only with IN 3 or more)"
            )
        key = (rank.skill_id, rank.specialization_id, rank.custom_specialization)
        if existing_skill_ranks.get(key, 0) + rank.ranks > hit_die:
            raise HTTPException(status_code=422, detail=f"Ranks for skill '{skill.name}' would exceed the hit dice")

    if len(body.feats) > base_feat_count(hit_die) - base_feat_count(hit_die - 1):
        raise HTTPException(status_code=422, detail="Too many feats chosen for this hit die")
    if body.feats:
        feats_by_id = {
            feat.id: feat
            for feat in db.scalars(select(BaseFeat).where(BaseFeat.id.in_({f.feat_id for f in body.feats}))).all()
        }
        known_spell_schools = set(db.scalars(select(BaseSpell.school).distinct()).all())
        natural_attack_names = natural_weapon_facts(db, companion).natural_attack_names
        already_known = {
            (entry["feat_id"], entry["chosen_weapon_id"], entry["chosen_skill_id"], entry["chosen_skill_id_2"],
             entry["chosen_spell_school"], entry["chosen_manifestation"])
            for entry in companion.feats
        }
        bab_required = {
            row.feat_id
            for row in db.scalars(select(BaseFeatRequiredBab).where(BaseFeatRequiredBab.minimum_bab >= 1))
        }
        for feat_selection in body.feats:
            feat = feats_by_id.get(feat_selection.feat_id)
            if feat is None:
                raise HTTPException(status_code=422, detail=f"Unknown feat id '{feat_selection.feat_id}'")
            _validate_feat_sub_choice(db, feat, feat_selection, known_spell_schools, natural_attack_names)
            key = (
                feat_selection.feat_id,
                feat_selection.chosen_weapon_id,
                feat_selection.chosen_skill_id,
                feat_selection.chosen_skill_id_2,
                feat_selection.chosen_spell_school,
                feat_selection.chosen_manifestation,
            )
            if key in already_known and not feat.is_repeatable:
                raise HTTPException(status_code=422, detail=f"'{feat.name}' with this sub-choice is already known")
            if is_first_feat_level(hit_die) and feat.id in bab_required:
                raise HTTPException(
                    status_code=422,
                    detail=f"A companion's first feat can't require GAB +1 ('{feat.name}')",
                )

    if level.hit_points is None:
        level.hit_points = body.hit_points
    level.ability_increase = body.ability_increase
    for rank in body.skill_ranks:
        level.skill_ranks.append(
            CharacterSkillRank(
                skill_id=rank.skill_id,
                specialization_id=rank.specialization_id,
                custom_specialization=rank.custom_specialization,
                ranks=rank.ranks,
            )
        )
    for feat_selection in body.feats:
        level.feats.append(
            CharacterFeat(
                feat_id=feat_selection.feat_id,
                chosen_weapon_id=feat_selection.chosen_weapon_id,
                chosen_skill_id=feat_selection.chosen_skill_id,
                chosen_skill_id_2=feat_selection.chosen_skill_id_2,
                chosen_spell_school=feat_selection.chosen_spell_school,
                chosen_manifestation=feat_selection.chosen_manifestation,
            )
        )
    level.choices_pending = False
    db.commit()
    db.refresh(companion)
    return companion


router.include_router(play_router, prefix="/{character_id}")
