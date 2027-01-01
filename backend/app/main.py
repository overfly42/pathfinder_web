import json
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .db import get_db
from .models import (
    BaseClass,
    BaseClassAbility,
    BaseClassAbilityFeatOption,
    BaseClassAbilityGrant,
    BaseClassOptionChoice,
    BaseClassOptionGroup,
    BaseClassSkill,
    BaseClassSpellsKnown,
    BaseFeat,
    Character,
)
from .routers import (
    admin,
    campaigns,
    characters,
    combat,
    companion_tricks,
    conditions,
    feats,
    items,
    languages,
    materials,
    occurrences,
    races,
    skills,
    spells,
    stat_blocks,
    traits,
    users,
    weapon_abilities,
)
from .rules.class_options import ability_ids_by_name, archetype_replaced_grant_ids, group_occurrence_levels
from .rules.feat_slots import BONUS_FEAT_SLOT_ABILITY_IDS, bonus_feat_slot_levels
from .rules.handlers import has_mechanical_effect, partial_effect_note
from .sheet import (
    build_character_history,
    build_character_progression,
    build_character_sheet,
    build_favored_class_bonus_options,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures"

# id -> fixture filename. No database yet; this is a static mock data source.
CHARACTER_FIXTURES = {
    "1": "character_1.json",
    "2": "character_2.json",
}

# id -> fixture filename for the level-up wizard's baseline "character being
# leveled" view. Kept separate from CHARACTER_FIXTURES/character_1.json since
# it's a different shape (raw classes/base ability scores for progression,
# not the sheet's computed/display shape) until the backend has one real
# character domain model instead of two mock views of the same character.
PROGRESSION_FIXTURES = {
    "1": "progression_1.json",
    "2": "progression_2.json",
}

app = FastAPI(title="Pathfinder Web API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=["*"],
)

app.include_router(admin.router)
app.include_router(users.router)
app.include_router(races.router)
app.include_router(skills.router)
app.include_router(feats.router)
app.include_router(traits.router)
app.include_router(spells.router)
app.include_router(items.router)
app.include_router(weapon_abilities.router)
app.include_router(materials.router)
app.include_router(conditions.router)
app.include_router(companion_tricks.router)
app.include_router(languages.router)
app.include_router(characters.router)
app.include_router(campaigns.router)
app.include_router(combat.router)
app.include_router(occurrences.router)
app.include_router(stat_blocks.router)


def load_fixture(filename: str) -> Any:
    with open(FIXTURES_DIR / filename, encoding="utf-8") as f:
        return json.load(f)


@app.get("/api/health")
def get_health(db: Annotated[Session, Depends(get_db)]) -> dict:
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.get("/api/characters/{character_id}")
def get_character(character_id: str, db: Annotated[Session, Depends(get_db)]) -> dict:
    filename = CHARACTER_FIXTURES.get(character_id)
    if filename is not None:
        return load_fixture(filename)

    # Not one of the two mock sheet fixtures — try a real (slice 2) character.
    # Its shape is minimal (no computed AC/abilities/etc. yet — that's a later
    # "thick" pass), unlike the fixtures above.
    try:
        parsed_id = UUID(character_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Character not found") from exc

    character = db.get(Character, parsed_id)
    if character is None:
        raise HTTPException(status_code=404, detail="Character not found")
    return build_character_sheet(character, db)


@app.get("/api/characters/{character_id}/progression")
def get_character_progression(character_id: str, db: Annotated[Session, Depends(get_db)]) -> dict:
    filename = PROGRESSION_FIXTURES.get(character_id)
    if filename is not None:
        return load_fixture(filename)

    # Not one of the two mock progression fixtures — try a real character,
    # same dual-path pattern as get_character above.
    try:
        parsed_id = UUID(character_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Character not found") from exc

    character = db.get(Character, parsed_id)
    if character is None:
        raise HTTPException(status_code=404, detail="Character not found")
    return build_character_progression(character, db)


@app.get("/api/characters/{character_id}/history")
def get_character_history(character_id: str, db: Annotated[Session, Depends(get_db)]) -> list:
    """Standalone level-up history log (roadmap.md slice 7, thin) — the level-
    up wizard itself reads history off `.../progression`'s `history` field,
    but this exposes the same reconstruction on its own. The two mock
    fixture ids have no real `CharacterLevel` rows to reconstruct from, so
    they just return an empty log rather than 404ing."""
    if character_id in PROGRESSION_FIXTURES:
        return []

    try:
        parsed_id = UUID(character_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Character not found") from exc

    character = db.get(Character, parsed_id)
    if character is None:
        raise HTTPException(status_code=404, detail="Character not found")
    return build_character_history(character, db)


# Reference data for the character-creation and level-up wizards.
# One resource endpoint per entity rather than a single bundle, so a screen
# only fetches what it needs (e.g. level-up needs classes/feats/skills but
# not races/items) and each resource can grow independently. Still static
# fixture reads for now, no DB, no filtering/query params — except races
# (roadmap slice 2, see routers/races.py), skills (roadmap slice 3, see
# routers/skills.py) and feats (roadmap slice 3, see routers/feats.py),
# which are real database tables; classes' identity/hit_dice/archetype-
# hierarchy/class-skills/option-groups are also DB-backed
# (BaseClass/BaseClassSkill/BaseClassOptionGroup/BaseClassOptionChoice) even
# though this endpoint still layers that onto the rest of classes.json's
# fixture content (skill points, spell type, archetype names).


@app.get("/api/classes")
def get_classes(db: Annotated[Session, Depends(get_db)]) -> list:
    """`classes.json`'s content (only `spellType` left, as of 2026-08-16)
    stays fixture, joined by `name`, except `classSkills`, `optionGroups`,
    `bonusFeatLevels`, `skillPointsBase` and `archetypes`: those fields are
    overwritten here with real rows from `base_classes`, `base_class_skills`,
    `base_class_option_groups`/`base_class_option_choices` and
    `base_class_ability_grants` (roadmap slice 3) instead of the fixture's
    own copies, now that they're real tables — see `routers/skills.py`,
    `app/seed/class_option_seed.py` and `app/seed/class_ability_seed.py`.
    `bonusFeatLevels` (which levels of this class grant a bonus feat slot,
    e.g. Kämpfer's 1st and every even level) lets the frontend compute
    `featMax` without hardcoding a class name — see `rules/feat_slots.py`.
    `id` (the root `BaseClass` id — `null` if this class name has no
    matching root row) is exposed so the frontend can key
    `CharacterCreate.spell_ids`/`spellbook` calls by `base_class_id`, same
    reasoning as `castingAbility`/`spellTradition`/`spellsKnownByLevel`
    (roadmap slice 3's spellbook pass, see `rules/spells.py`). `babProgression`/
    `fortSave`/`refSave`/`willSave` (roadmap slice 3's HP/BAB/save item)
    likewise come straight from `BaseClass`, letting a future sheet/level-up
    UI mirror `rules/progression.py`'s math without hardcoding per-class
    progression. Each `optionGroups` entry also carries `occurrenceLevels`
    (`rules/class_options.py`'s `group_occurrence_levels`, 2026-08-16) — empty
    for a one-time pick, otherwise the levels at which the frontend should
    treat the group as newly available/countable; `ClassStep.tsx` uses this
    purely as backend-computed data (which levels exist), `_validate_options`
    (`routers/characters.py`) is what actually enforces it.

    `archetypes` (2026-08-16) was still a hand-maintained `classes.json` list
    until the Seeräuber archetype shipped with a `BaseClass` row and a
    `base_class_ability_*` seed but no matching `classes.json` entry — a
    real archetype the creation wizard simply couldn't offer, because this
    one field was the sole exception never promoted off the fixture even
    though `BaseClass.arch_class_of` already fully modeled it. Now computed
    the same way every other field above already is: `["Keiner", *sorted
    names of every BaseClass row whose arch_class_of is this root's id]` —
    one archetype only ever needs a seed script from here on, not a second,
    easy-to-forget fixture edit.

    `archetypeWeaponChoiceAbilityId` (2026-08-25) — same sparse per-archetype
    delta shape, for archetypes granting a class ability whose
    `BaseClassAbility.requires_weapon_choice` is set (Kensai's free
    martial/exotic weapon choice, `rules/classes/kampfmagus.py`).

    `archetypeBonusFeatOptionsByLevel` — same sparse per-archetype delta
    shape again, for an archetype whose own class ability replaces the base
    class's `bonusFeatOptionsByLevel` (Meister aller Kampfstile replacing
    Mönch's closed Bonustalent list with an open `kampfkunst`-type pick, see
    `rules/feat_slots.py`)."""
    classes = load_fixture("classes.json")
    all_base_classes = db.scalars(select(BaseClass)).all()
    roots = [row for row in all_base_classes if row.arch_class_of is None]
    root_id_by_name = {root.name: root.id for root in roots}
    roots_by_id = {root.id: root for root in roots}

    archetype_names_by_root_id: dict = {}
    archetypes_by_root_id: dict = {}
    # Sparse, only populated where an archetype actually overrides its
    # parent's casting ability (e.g. Hexe's Narbiger Hexendoktor casts on KO
    # instead of IN, see BaseClass.effective_casting_ability) — same "delta
    # the frontend applies once that archetype is selected" shape as
    # archetype_option_overrides_by_root_id below, not a full per-archetype
    # class_def.
    archetype_casting_ability_by_root_id: dict = {}
    for row in all_base_classes:
        if row.arch_class_of is not None:
            archetype_names_by_root_id.setdefault(row.arch_class_of, []).append(row.name)
            archetypes_by_root_id.setdefault(row.arch_class_of, []).append(row)
            if row.casting_ability is not None:
                archetype_casting_ability_by_root_id.setdefault(row.arch_class_of, {})[row.name] = row.casting_ability
    for names in archetype_names_by_root_id.values():
        names.sort()

    # archetype name -> id of the class ability whose `requires_weapon_choice`
    # is set (2026-08-25, Kensai's own free martial/exotic weapon choice) —
    # sparse, same "delta the frontend applies once that archetype is
    # selected" shape as `archetype_casting_ability_by_root_id` above. Lets
    # `ClassStep.tsx` know to render a weapon picker and which ability id to
    # submit the pick under (`CharacterCreate.class_weapon_choices`) without
    # hardcoding "Kensai" — `rules/class_options.py`'s
    # `weapon_choice_required_ability_ids` is the backend-enforced
    # counterpart, resolved the same way from real data.
    weapon_choice_ability_ids = set(
        db.scalars(select(BaseClassAbility.id).where(BaseClassAbility.requires_weapon_choice.is_(True)))
    )
    archetype_weapon_choice_ability_id_by_root_id: dict = {}
    if weapon_choice_ability_ids:
        for root_id, archetypes in archetypes_by_root_id.items():
            for archetype in archetypes:
                grant = db.scalar(
                    select(BaseClassAbilityGrant).where(
                        BaseClassAbilityGrant.base_class_id == archetype.id,
                        BaseClassAbilityGrant.ability_id.in_(weapon_choice_ability_ids),
                    )
                )
                if grant is not None:
                    archetype_weapon_choice_ability_id_by_root_id.setdefault(root_id, {})[archetype.name] = str(
                        grant.ability_id
                    )

    # archetype name -> combined description text of its own class features
    # (2026-08-30) — every archetype's own `BaseClassAbilityGrant` rows,
    # level-sorted, descriptions joined. Added because the creation wizard
    # never showed any archetype's flavor/restriction text at all (not even
    # Narbiger Hexendoktor's) — only the bare archetype name as a picker
    # chip — so e.g. Kräuterhexe's "only nature-aligned Schutzherren, and
    # Kessel is mandatory at 2nd level" text (documented in its own
    # `BaseClassAbility.description`) was never actually visible anywhere.
    archetype_descriptions_by_root_id: dict = {}
    all_archetype_ids = [archetype.id for archetypes in archetypes_by_root_id.values() for archetype in archetypes]
    if all_archetype_ids:
        own_grants = db.scalars(
            select(BaseClassAbilityGrant)
            .where(BaseClassAbilityGrant.base_class_id.in_(all_archetype_ids))
            .order_by(BaseClassAbilityGrant.level)
        ).all()
        ability_by_id = {
            ability.id: ability
            for ability in db.scalars(
                select(BaseClassAbility).where(BaseClassAbility.id.in_({grant.ability_id for grant in own_grants}))
            ).all()
        }
        descriptions_by_archetype_id: dict = {}
        seen: set = set()
        for grant in own_grants:
            ability = ability_by_id.get(grant.ability_id)
            # One text per ability, even when it's granted at several levels
            # (a Tierschamane's Bonustalent at 9th/13th/17th).
            if ability is not None and (grant.base_class_id, ability.id) not in seen:
                seen.add((grant.base_class_id, ability.id))
                descriptions_by_archetype_id.setdefault(grant.base_class_id, []).append(ability.description)
        for root_id, archetypes in archetypes_by_root_id.items():
            for archetype in archetypes:
                texts = descriptions_by_archetype_id.get(archetype.id)
                if texts:
                    archetype_descriptions_by_root_id.setdefault(root_id, {})[archetype.name] = "\n\n".join(texts)

    # option_choice_id IS NULL only: a class's unconditional base skill list.
    # Mystery-conditional additions (Mystiker/Oracle - each Mysterium adds its
    # own extra class skills) live on the same table but are only real once a
    # character has actually picked that choice, same reasoning as why
    # optionGroups' choices aren't merged into this field either.
    class_skills = db.scalars(select(BaseClassSkill).where(BaseClassSkill.option_choice_id.is_(None))).all()
    skill_ids_by_root_id: dict = {}
    for row in class_skills:
        skill_ids_by_root_id.setdefault(row.base_class_id, []).append(str(row.skill_id))

    # Each choice carries its own `minLevel` (2026-08-17, `BaseClassOptionChoice.
    # min_level`) alongside its name — e.g. a Hexe's Major/Grand Hexes need
    # class level 10/18 respectively, same threshold `_validate_options`
    # already enforces server-side. `ClassStep.tsx`/`ClassLevelStep.tsx` use
    # this to only ever render choices the character-row's current level
    # actually qualifies for, instead of listing every choice a group will
    # ever offer across a whole career.
    # `requiresChoice` (`BaseClassOptionChoice.requires_choice_id`) names the
    # prerequisite choice by its group key + name — the same shape the
    # wizards keep their own picks in — so `lib/classOptions.ts` can hide a
    # choice until its prerequisite is picked (e.g. the Druide's
    # Naturdomäne only after the "Domäne (Natur)" bond). Display only;
    # `_validate_options` enforces it server-side.
    all_choices = db.scalars(select(BaseClassOptionChoice)).all()
    class_name_by_id = {str(row.id): row.name for row in all_base_classes}
    group_key_by_id = {group.id: group.key for group in db.scalars(select(BaseClassOptionGroup)).all()}
    choice_by_id = {choice.id: choice for choice in all_choices}
    choices_by_group_id: dict = {}
    for choice in all_choices:
        prerequisite = choice_by_id.get(choice.requires_choice_id) if choice.requires_choice_id else None
        choices_by_group_id.setdefault(choice.group_id, []).append(
            {
                "name": choice.name,
                "minLevel": choice.min_level,
                "requiresChoice": (
                    {"groupKey": group_key_by_id[prerequisite.group_id], "name": prerequisite.name}
                    if prerequisite is not None
                    else None
                ),
                # Archetype scoping by archetype *name* (`BaseClassOptionChoice.
                # only_for_archetype_ids`/`excluded_for_archetype_ids`), the
                # shape the wizards keep their archetype picks in.
                "onlyForArchetypes": _archetype_names(choice.only_for_archetype_ids, class_name_by_id),
                "excludedForArchetypes": _archetype_names(choice.excluded_for_archetype_ids, class_name_by_id),
                # `BaseClassOptionChoice.exclusion_keys` — the wizards hide a
                # choice sharing a key with another pick of the same group.
                "exclusionKeys": choice.exclusion_keys,
            }
        )
    ability_ids_by_name_map = ability_ids_by_name(db)
    option_groups_by_root_id: dict = {}
    # archetype name -> group key -> occurrence levels that archetype's own
    # BaseClassAbilityReplacement rows remove (2026-08-17, e.g. Ork's
    # Narbiger Hexendoktor archetype replaces Hexe's level-1 "Hexerei" grant
    # with its own Narbenschild, so the level-1 occurrence of the `hexerei`
    # group is no longer available once that archetype is chosen). Sparse -
    # only populated where an archetype actually changes something, most
    # archetypes contribute nothing here (their replaced features aren't
    # tied to any option group at all, e.g. Raufbold's Waffentraining/
    # Tapferkeit swaps are automatic class features, not player choices).
    # `/api/classes` stays archetype-agnostic otherwise (one payload for
    # every character), so this is exposed as a delta the frontend applies
    # once a specific archetype is actually selected for a class row -
    # `ClassStep.tsx`'s `availableOptionGroups` is what actually applies it;
    # `_validate_options` (`routers/characters.py`) enforces the same thing
    # server-side via `group_occurrence_levels`'s own `replaced_grant_ids`.
    archetype_option_overrides_by_root_id: dict = {}
    for group in db.scalars(select(BaseClassOptionGroup).order_by(BaseClassOptionGroup.key)).all():
        # "favored_class_bonus" (2026-08-18) is deliberately excluded from
        # this generic, checkbox-style option-group payload: it isn't tied
        # to any recurring BaseClassAbility grant (group_occurrence_levels
        # would return [] for it, treating it as an always-available,
        # 20-choice one-time pick — wrong, since it's actually "exactly one
        # required, race-filtered pick per level in the favored class", a
        # different shape ClassStep.tsx's OptionGroupPicker can't express).
        # The creation wizard's dedicated favored-class-bonus picker uses
        # `GET /api/favored-class-bonus-options` instead (`sheet.py`'s
        # `build_favored_class_bonus_options`, same helpers the level-up
        # wizard's HitPointsStep.tsx already relies on).
        if group.key == "favored_class_bonus":
            continue
        occurrence_levels = group_occurrence_levels(db, group, ability_ids_by_name_map)
        option_groups_by_root_id.setdefault(group.base_class_id, []).append(
            {
                "key": group.key,
                "label": group.label,
                "max": group.max_choices,
                "choices": choices_by_group_id.get(group.id, []),
                # Empty for a one-time creation-time pick (domain/bloodline/
                # school - always available); non-empty for a recurring pick
                # (Kampfrauschkraft/Trick/Offenbarung) - the levels (in this
                # root class) at which one more occurrence opens up. The
                # frontend uses this purely as backend-computed data (which
                # occurrence levels exist, full stop) to decide whether to
                # render the group at a given class-row level and to cap how
                # many picks are legal so far - `_validate_options`
                # (`routers/characters.py`) is what actually enforces both,
                # server-side, using this exact same function.
                "occurrenceLevels": occurrence_levels,
                # Whether this group is due immediately at 1st level when this
                # class is picked as someone's Sekundärklasse alternate-rule
                # choice (`BaseClassOptionGroup.is_secondary_class_initial_pick`
                # — e.g. Hexenmeister's `bloodline`), independent of
                # `occurrenceLevels` above (this class's own real per-level
                # progression). `ClassStep.tsx`'s Sekundärklasse picker filters
                # on this; `create_character` enforces the same set server-side.
                "isSecondaryInitialPick": group.is_secondary_class_initial_pick,
            }
        )
        if not occurrence_levels:
            continue
        for archetype in archetypes_by_root_id.get(group.base_class_id, []):
            replaced = archetype_replaced_grant_ids(db, {archetype.id})
            if not replaced:
                continue
            archetype_levels = group_occurrence_levels(
                db, group, ability_ids_by_name_map, replaced_grant_ids=replaced
            )
            removed_levels = sorted(set(occurrence_levels) - set(archetype_levels))
            if removed_levels:
                archetype_option_overrides_by_root_id.setdefault(group.base_class_id, {}).setdefault(
                    archetype.name, {}
                )[group.key] = removed_levels

    bonus_feat_levels_by_root_id: dict = {}
    bonus_feat_grants = db.scalars(
        select(BaseClassAbilityGrant).where(BaseClassAbilityGrant.ability_id.in_(BONUS_FEAT_SLOT_ABILITY_IDS))
    ).all()
    for grant in bonus_feat_grants:
        bonus_feat_levels_by_root_id.setdefault(grant.base_class_id, []).append(grant.level)

    # {root_id: {level: {"types": [...], "feats": [FeatDef, ...]}}} — what's
    # actually eligible for a class's bonus-feat slot at a given occurrence
    # level, resolved from the real `base_class_ability_feat_options` rows
    # instead of the frontend hardcoding "any combat-type feat" (only true
    # for Kämpfer; Mönch's Bonustalent is a closed, level-gated list, see
    # that ability's own seed data). `"types"` (from a row's `feat_type`
    # with `waives_prerequisites` false, the default) is a broad category
    # still subject to the character's normal prerequisite check —
    # `LevelFeatStep.tsx` intersects it with the already prereq-filtered
    # `/api/feats?character_id=` result, same as it does today. `"feats"`
    # (from a row's `feat_id`, or from a `feat_type` row whose
    # `waives_prerequisites` is true — see `BaseClassAbilityFeatOption`'s
    # docstring, e.g. Meister aller Kampfstile's "kampfkunst" slot) is a
    # closed, prerequisite-waived list, returned as full `FeatDef`-shaped
    # objects (same shape `/api/feats` uses) rather than bare names: a feat
    # here may be entirely absent from the prereq-filtered
    # `/api/feats?character_id=` result the rest of the picker uses — this
    # list must carry its own id/subChoiceType, not rely on that other list
    # to resolve them. `option_choice_id IS NULL` rows only — no
    # bonus-feat-slot ability seeded so far scopes its eligible list to a
    # sibling `BaseClassOptionChoice` (e.g. a bloodline), unlike
    # Hexenmeister's own "Talent des Blutes" ability, which isn't in
    # `BONUS_FEAT_SLOT_ABILITY_IDS`.
    feat_options = db.scalars(
        select(BaseClassAbilityFeatOption).where(
            BaseClassAbilityFeatOption.ability_id.in_(BONUS_FEAT_SLOT_ABILITY_IDS),
            BaseClassAbilityFeatOption.option_choice_id.is_(None),
        )
    ).all()
    waived_types = {opt.feat_type for opt in feat_options if opt.feat_type is not None and opt.waives_prerequisites}
    feats_by_id = {
        feat.id: feat
        for feat in db.scalars(
            select(BaseFeat).where(
                BaseFeat.id.in_({opt.feat_id for opt in feat_options if opt.feat_id is not None})
                | BaseFeat.type.in_(waived_types)
            )
        ).all()
    }
    feats_by_waived_type: dict = {}
    for feat in feats_by_id.values():
        if feat.type in waived_types:
            feats_by_waived_type.setdefault(feat.type, []).append(feat)
    options_by_ability_id: dict = {}
    for opt in feat_options:
        options_by_ability_id.setdefault(opt.ability_id, []).append(opt)

    def _feat_def(feat: BaseFeat) -> dict:
        return {
            "id": str(feat.id),
            "name": feat.name,
            "description": feat.description,
            "type": feat.type,
            "subChoiceType": feat.sub_choice_type,
            "manifestationOptions": feat.manifestation_options,
            "hasHandler": has_mechanical_effect(feat.id),
            "partialNote": partial_effect_note(feat.id),
        }

    bonus_feat_options_by_root_id: dict = {}
    for grant in bonus_feat_grants:
        types: set = set()
        feats_out: dict = {}
        for opt in options_by_ability_id.get(grant.ability_id, []):
            if opt.min_level is not None and opt.min_level > grant.level:
                continue
            if opt.feat_type is not None and opt.waives_prerequisites:
                for feat in feats_by_waived_type.get(opt.feat_type, []):
                    feats_out[feat.id] = _feat_def(feat)
            elif opt.feat_type is not None:
                types.add(opt.feat_type)
            elif opt.feat_id is not None and opt.feat_id in feats_by_id:
                feats_out[opt.feat_id] = _feat_def(feats_by_id[opt.feat_id])
        by_level = bonus_feat_options_by_root_id.setdefault(grant.base_class_id, {})
        by_level[grant.level] = {
            "types": sorted(types),
            "feats": sorted(feats_out.values(), key=lambda f: f["name"]),
        }

    # archetype name -> its own `{level: {"types": [...], "feats": [...]}}` —
    # sparse, same "delta the frontend applies once that archetype is
    # selected" shape as `archetype_casting_ability_by_root_id`. An archetype
    # whose own class ability replaces the base class's bonus-feat grants
    # (e.g. Meister aller Kampfstile replacing Mönch's Bonustalent with an
    # open pick from any `kampfkunst`-type feat, `rules/feat_slots.py`) has
    # its own `BaseClassAbilityGrant` rows keyed by the *archetype's* own
    # `BaseClass` id, not the root's — so `bonus_feat_options_by_root_id`
    # above already holds it under that id, just not yet reachable from the
    # root class's own payload. `ClassLevelStep.tsx`/`LevelFeatStep.tsx` look
    # this up first for the receiving class row's selected archetype
    # (`receivingArchetypeNames`), falling back to the root's own
    # `bonusFeatOptionsByLevel` otherwise — the replaced grant levels are
    # identical between base and archetype here, so only the *options* need
    # overriding, not `bonusFeatLevels` itself.
    archetype_bonus_feat_options_by_root_id: dict = {}
    for root_id, archetypes in archetypes_by_root_id.items():
        for archetype in archetypes:
            by_level = bonus_feat_options_by_root_id.get(archetype.id)
            if by_level:
                archetype_bonus_feat_options_by_root_id.setdefault(root_id, {})[archetype.name] = by_level

    # archetype name -> that archetype's full bonus-feat-slot level list
    # (`rules/feat_slots.py`'s `bonus_feat_slot_levels`), only where it
    # differs from the root's own `bonusFeatLevels` — an archetype can add
    # slots (a Tierschamane's Bonustalent at 9/13/17) or replace some (the
    # Wilder Jäger's Rudel herbeizaubern). The wizards' `featMax`/
    # `classBonusFeatGrantedThisLevel` apply each chosen archetype's
    # difference to the root list.
    archetype_bonus_feat_levels_by_root_id: dict = {}
    for root_id, archetypes in archetypes_by_root_id.items():
        root_levels = bonus_feat_slot_levels(db, root_id)
        for archetype in archetypes:
            levels = bonus_feat_slot_levels(db, root_id, {archetype.id})
            if levels != root_levels:
                archetype_bonus_feat_levels_by_root_id.setdefault(root_id, {})[archetype.name] = levels

    # {root_id: {level: {grade: count | None}}} — count is null for
    # arcane-prepared classes (grade-gating only, see rules/spells.py); the
    # frontend's spell-picker budget math (creationCalculations.ts) mirrors
    # the backend's rules/spells.py against this same table.
    known_by_root_id: dict = {}
    for row in db.scalars(select(BaseClassSpellsKnown)).all():
        by_level = known_by_root_id.setdefault(row.base_class_id, {})
        by_level.setdefault(str(row.level), {})[str(row.grade)] = row.count

    for class_def in classes:
        root_id = root_id_by_name.get(class_def["name"])
        root = roots_by_id.get(root_id) if root_id else None
        class_def["id"] = str(root_id) if root_id else None
        class_def["archetypes"] = ["Keiner", *archetype_names_by_root_id.get(root_id, [])] if root_id else ["Keiner"]
        class_def["classSkills"] = skill_ids_by_root_id.get(root_id, []) if root_id else []
        class_def["optionGroups"] = option_groups_by_root_id.get(root_id, []) if root_id else []
        class_def["archetypeOptionOverrides"] = (
            archetype_option_overrides_by_root_id.get(root_id, {}) if root_id else {}
        )
        class_def["archetypeCastingAbility"] = (
            archetype_casting_ability_by_root_id.get(root_id, {}) if root_id else {}
        )
        class_def["archetypeDescriptions"] = (
            archetype_descriptions_by_root_id.get(root_id, {}) if root_id else {}
        )
        class_def["bonusFeatLevels"] = sorted(bonus_feat_levels_by_root_id.get(root_id, [])) if root_id else []
        class_def["bonusFeatOptionsByLevel"] = bonus_feat_options_by_root_id.get(root_id, {}) if root_id else {}
        class_def["archetypeBonusFeatOptionsByLevel"] = (
            archetype_bonus_feat_options_by_root_id.get(root_id, {}) if root_id else {}
        )
        class_def["archetypeBonusFeatLevels"] = (
            archetype_bonus_feat_levels_by_root_id.get(root_id, {}) if root_id else {}
        )
        class_def["archetypeWeaponChoiceAbilityId"] = (
            archetype_weapon_choice_ability_id_by_root_id.get(root_id, {}) if root_id else {}
        )
        class_def["castingAbility"] = root.casting_ability if root else None
        class_def["spellTradition"] = root.spell_tradition if root else None
        class_def["spellsKnownByLevel"] = known_by_root_id.get(root_id, {}) if root_id else {}
        class_def["babProgression"] = root.bab_progression if root else None
        class_def["hitDice"] = root.hit_dice if root else None
        class_def["fortSave"] = root.fort_save if root else None
        class_def["refSave"] = root.ref_save if root else None
        class_def["willSave"] = root.wil_save if root else None
        # `BaseClass.allowed_alignments` (null = any) — the creation wizard
        # narrows its Gesinnung picker with it; `routers/characters.py`'s
        # `_check_alignment` is what enforces it.
        class_def["allowedAlignments"] = root.allowed_alignments if root else None
        # Offered only when creating or leveling an NPC or monster.
        class_def["npcClass"] = root.is_npc_class if root else False
        # archetype name -> its own list where it replaces the root's
        # (`rules/alignment.py`'s `alignment_conflicts`) — sparse.
        class_def["archetypeAllowedAlignments"] = {
            archetype.name: archetype.allowed_alignments
            for archetype in archetypes_by_root_id.get(root_id, [])
            if archetype.allowed_alignments is not None
        }
        if root is not None:
            class_def["skillPointsBase"] = root.skill_points_base
    return classes


def _archetype_names(archetype_ids: list[str] | None, class_name_by_id: dict[str, str]) -> list[str] | None:
    if archetype_ids is None:
        return None
    return sorted(class_name_by_id[archetype_id] for archetype_id in archetype_ids if archetype_id in class_name_by_id)


@app.get("/api/abilities")
def get_abilities() -> list:
    return load_fixture("abilities.json")


@app.get("/api/point-buy-costs")
def get_point_buy_costs() -> dict:
    return load_fixture("point_buy_costs.json")


@app.get("/api/favored-class-bonus-options")
def get_favored_class_bonus_options(
    base_class_name: str, race_id: UUID, db: Annotated[Session, Depends(get_db)]
) -> dict:
    """Which favored-class-bonus values (`"options"`) and short chip labels
    (`"shortLabels"`) are legal for one class+race combination — "hp"/"skill"
    plus this race's own Advanced Race Guide alternates (currently only
    Halb-Ork/Ork have any, see `scripts/import_favored_class_bonus_halbork.py`
    and its Ork counterpart). Lets the creation wizard's `ClassStep.tsx` offer
    the same picker the level-up wizard's `HitPointsStep.tsx` already has for
    every later level, for the character's 1st-level favored-class bonus
    (`base_class_name` is always `classRows[0]`, the favored class per
    `create_character`'s `favored_root_id` rule)."""
    # Reference data only, so NPC classes too; creation checks the role.
    root = characters.resolve_root_class(db, base_class_name, role="npc")
    return build_favored_class_bonus_options(db, root.id, race_id)


@app.get("/api/effects")
def get_effects() -> list:
    return load_fixture("effects.json")


# Recurring per-class choices gated by level (e.g. a barbarian's new
# Kampfrauschkraft at every even level), one occurrence at a time. Distinct
# from /api/classes' optionGroups, which exposes every occurrence's worth of
# choices flatly (creation submits every earned pick for a group in one go,
# not incrementally) — this endpoint is for the level-up wizard's
# ClassChoiceStep specifically, which picks exactly one new occurrence per
# level-up.
@app.get("/api/class-level-options")
def get_class_level_options(db: Annotated[Session, Depends(get_db)]) -> dict:
    """Computed from the real `base_class_option_groups`/
    `base_class_option_choices`/`base_class_ability_grants` tables — this
    used to read a static `class_level_options.json` fixture, which had gone
    stale against those tables (wrong group keys, a handful of leftover
    placeholder choices instead of e.g. Barbar's real ~54-choice
    Kampfrauschkraft catalog) and so silently under-offered or omitted
    picks in the level-up wizard.

    A `BaseClassOptionGroup` counts as "recurring" here if some
    `BaseClassAbility` whose *name* matches the group's own `label` has more
    than one unconditional (`option_choice_id IS NULL`) `BaseClassAbilityGrant`
    for this root class at different levels — the same "one shared slot
    ability, several per-level grant rows" pattern `BaseClassAbilityGrant`'s
    own docstring describes (Kämpfer's bonus feat, Schurke's Trick, Barbar's
    Kampfrauschkraft, ...). A group with only a single such grant (e.g.
    Waldläufer's one-time Bund des Jägers at level 4) is a one-time pick, not
    a recurring one, and is left out — same for a group with no matching
    ability at all (e.g. Kleriker's `domain`, Waldläufer's `enemy`/`terrain`,
    whose recurrence isn't backed by real grant data yet, see todos.md).
    Omitted rather than guessed at, the same "honest empty default, not
    fabricated content" convention `sheet.py` uses throughout.

    `"max"` is always 1 here, not the group's own `max_choices` — that field
    is the *lifetime* total across every occurrence in a character's whole
    career (e.g. Kampfrauschkraft's 10, one per even level 2-20), whereas
    each recurring *occurrence* (what this endpoint's `"levels"` enumerates)
    only ever grants exactly one pick in every class this heuristic has
    found so far (Kampfrauschkraft, Trick, Offenbarung) — conflating the two
    used to let the level-up wizard offer picking up to `max_choices` (10)
    choices in a single level-up instead of 1. `routers/characters.py`'s
    level-up endpoint enforces the same "at most 1 per group per level-up"
    rule server-side, and also checks each choice's
    `BaseClassOptionChoice.min_level` (e.g. Kampfrauschkraft's "Innere
    Zähigkeit" needs Barbar 8) — both were the not-yet-enforced "phase 5" in
    roadmap.md's "Pick from a restricted list" section, now done for the
    level-up path specifically (creation's own `_validate_options` call
    gained the same `min_level` check too). This is not a player-facing rules
    reference, so a choice gated behind a higher `min_level` (e.g.
    Kampfrauschkraft's "Innere Zähigkeit" needing Barbar 8) must not appear
    at all at an occurrence below that level — `"choices"` is keyed per
    occurrence level (`"choicesByLevel"`) rather than returned as one flat
    list, so `ClassChoiceStep` only ever renders what's actually legal to
    pick and has nothing left to filter itself."""
    choices_by_group_id: dict[UUID, list[BaseClassOptionChoice]] = {}
    for choice in db.scalars(select(BaseClassOptionChoice)).all():
        choices_by_group_id.setdefault(choice.group_id, []).append(choice)

    ability_ids_by_name_map = ability_ids_by_name(db)
    class_names_by_root_id = {root.id: root.name for root in db.scalars(select(BaseClass)).all()}

    result: dict[str, list[dict]] = {}
    for group in db.scalars(select(BaseClassOptionGroup)).all():
        class_name = class_names_by_root_id.get(group.base_class_id)
        if group.label not in ability_ids_by_name_map or class_name is None:
            continue
        levels = group_occurrence_levels(db, group, ability_ids_by_name_map)
        if len(levels) < 2:
            continue
        group_choices = choices_by_group_id.get(group.id, [])
        choices_by_level = {
            level: [choice.name for choice in group_choices if choice.min_level is None or choice.min_level <= level]
            for level in levels
        }
        result.setdefault(class_name, []).append(
            {
                "key": group.key,
                "label": group.label,
                # This occurrence's own pick count, not the group's lifetime
                # max_choices - see the docstring above.
                "max": 1,
                "choicesByLevel": choices_by_level,
                "levels": levels,
            }
        )
    return result
