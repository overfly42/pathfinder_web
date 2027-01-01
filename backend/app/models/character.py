import uuid
from typing import ClassVar

from sqlalchemy import CheckConstraint, JSON, Boolean, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..rules.context import CharacterContext
from ..rules.handlers import HANDLERS
from ..rules.modifiers import ModifierTarget
from ..rules.progression import class_bab, class_save_bonus
from .base import Base, OccurrenceStateMixin, TimestampMixin, UUIDPrimaryKeyMixin, occurrence_link, unique_per_played
from .base_class import BaseClass
from .effect import CharacterAbilityUsage, CharacterEffect
from .item import BaseMaterial, CharacterGearSpecialAbility
from .race import BaseRaceAbility
from .spell import CharacterSpellPreparation, CharacterSpellSlotUsage


def _own_rows(model: str) -> str:
    """Joins a character to its own state rows, leaving out its occurrences'."""
    return f"and_(Character.id == {model}.character_id, {model}.campaign_character_id.is_(None))"


class Character(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """"Thin" + ability-scores character row (roadmap slice 2 + slice 3's
    point-buy item): identity, race, hit points, base ability scores.
    Skills/feats/traits are still a later "thick" pass.

    Class + level are not columns here — they're derived from `levels`
    (one `CharacterLevel` row per character level, per readme.md's ER
    diagram), pulled forward from roadmap slice 7 for the same reason races
    were pulled forward in slice 2: storing this as history from the start
    avoids a redesign once level-up needs it.

    The six `ability_score_*` columns are the base point-buy scores only —
    the character's only stored ability-score state. Race/item/spell
    modifiers are never written back into these columns; they're applied on
    top at read time (see `rules/race_abilities.py`'s `HANDLERS`), the same
    composition-vs-computation split CLAUDE.md uses for everything else."""

    __tablename__ = "characters"
    __table_args__ = (
        CheckConstraint("role IN ('player', 'npc', 'monster')", name="ck_character_role"),
        CheckConstraint("(role = 'player') = (user_id IS NOT NULL)", name="ck_character_user_only_for_players"),
    )

    name: Mapped[str] = mapped_column(String(255))
    # Who plays it (roadmap slice 14 step 5): "player" belongs to a user, "npc"
    # and "monster" are the game master's and belong to nobody. A companion
    # has its master's role and user.
    role: Mapped[str] = mapped_column(String(16), default="player", server_default="player")
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    race_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_races.id"))
    # Damage taken so far, not remaining HP — see readme.md's ER diagram,
    # where max HP is derived from per-level CharacterLevel.hit_points rows,
    # not stored here either. Remaining HP is computed at read time
    # (`sheet.py`'s `hp_current = hp_max - damage_taken`), the same
    # composition-vs-computation split as everywhere else: storing damage
    # rather than remaining stays correct across max HP changing (level-up,
    # a Constitution-boosting effect) without this column needing to be
    # rewritten. Always >= 0 (`routers/characters.py`'s `adjust_hp` clamps
    # it there) — healing past `hp_max` is wasted, not banked as negative
    # damage; there is no temporary-HP buffer here (see roadmap.md's open
    # item on modeling that, e.g. Kampfrausch, as its own mechanism).
    # Nullable: a legacy character created before HP was computed at all
    # (this column's former name/meaning, "current_hit_points") may still be
    # null — treated as undamaged (0), not an error, same as before.
    damage_taken: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Temporary HP pool (Kampfrausch, various buff spells) — separate from
    # `damage_taken` on purpose (see that column's docstring, and
    # roadmap.md's Slice-3 "Class-ability computation" item): it must absorb
    # damage before `damage_taken` does and evaporate rather than convert to
    # real damage when its source ends, so it can't be folded into the same
    # number. `routers/characters.py`'s `adjust_hp` is the only writer:
    # damage drains this first, and a `temporary_hit_points` value in the
    # request body sets it directly (a spell/rage grant, not a delta).
    # Real healing never refills it. Not nullable — unlike `damage_taken`,
    # every row has had this column since creation, 0 always means "none".
    temporary_hit_points: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    # Coin purse (decision 2026-12-08): what the player actually carries, coin
    # by coin — not collapsed into one gold amount, since a character can hold
    # e.g. 30 SM without wanting them exchanged. 10 KM = 1 SM, 10 SM = 1 GM,
    # 10 GM = 1 PM (`rules/item_value.py`). Set by `PATCH .../coins`;
    # creation starts it with the start gold left after buying gear.
    coins_pp: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    coins_gp: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    coins_sp: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    coins_cp: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    ability_score_st: Mapped[int] = mapped_column(Integer)
    ability_score_ge: Mapped[int] = mapped_column(Integer)
    ability_score_ko: Mapped[int] = mapped_column(Integer)
    ability_score_in: Mapped[int] = mapped_column(Integer)
    ability_score_we: Mapped[int] = mapped_column(Integer)
    ability_score_ch: Mapped[int] = mapped_column(Integer)
    # Point-buy budget the scores above were purchased against (10/15/20/25);
    # kept alongside the scores for display/audit, not re-validated on read.
    point_budget: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Whether this character uses the "Hintergrundfertigkeiten" alternate
    # rule (http://prd.5footstep.de/Alternativregeln/Fertigkeiten/
    # Hintergrundfertigkeiten: +2 skill ranks per character level, spendable
    # only on `BaseSkill.is_background` skills — see todos.md's "2026-08-19"
    # entry for why this is a per-character creation-time choice rather than
    # always-on or a global setting). Set once at creation
    # (`CharacterCreate.use_background_skills`), never changed afterward —
    # every later level-up (`rules/skill_points.py`'s
    # `background_skill_points_total`, `routers/characters.py`'s skill-ranks
    # validation) reads this stored flag rather than re-accepting it.
    use_background_skills: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    # Opt-in to the "Sekundärklasse" alternate rule (http://prd.5footstep.de/
    # Alternativregeln/Fertigkeiten/AlternativesSystemfuerCharakteremitKlassenkombinationen):
    # a root `BaseClass` the character never takes real levels in, but which
    # grants a handful of its own features at total character level 3/7/11/
    # 15/19 instead of a talent on those levels (`rules/feat_slots.py`'s
    # `secondary_class_suppressed_feat_count`). Set once at creation, same
    # "permanent, no resubmission at level-up" shape as `use_background_skills`
    # above (this app has no retraining/"Umschulen" system to change it
    # later either). Nullable: most characters don't use this variant rule.
    secondary_base_class_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("base_classes.id"), nullable=True
    )

    # Alignment code (`rules/alignment.py`'s `ALIGNMENTS`, e.g. "LG"/"N") —
    # stored language-neutral, labelled by the frontend. Nullable: every
    # character created before roadmap slice 10 step 0b (2026-10-17) has
    # none, and a class restriction (`BaseClass.allowed_alignments`) is only
    # *required* at creation; for such a legacy character a level-up into a
    # restricted class is only rejected once an alignment has been set and
    # doesn't fit (`routers/characters.py`'s `_check_alignment`).
    alignment: Mapped[str | None] = mapped_column(String(2), nullable=True)

    # Set for a companion (roadmap slice 10 step 2b, `CharacterCompanion`):
    # its master. A companion has no point buy (`point_budget` is `None`),
    # takes the master's `user_id`, and is left out of the character picker.
    master_character_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("characters.id"), nullable=True
    )

    racial_choices: Mapped[list["CharacterRacialChoice"]] = relationship(cascade="all, delete-orphan")
    class_ability_weapon_choices: Mapped[list["CharacterClassAbilityWeaponChoice"]] = relationship(
        cascade="all, delete-orphan"
    )
    levels: Mapped[list["CharacterLevel"]] = relationship(
        order_by="CharacterLevel.level", cascade="all, delete-orphan"
    )
    class_options: Mapped[list["CharacterClassOption"]] = relationship(cascade="all, delete-orphan")
    class_memberships: Mapped[list["CharacterClass"]] = relationship(cascade="all, delete-orphan")
    # What changes in play. Only the character's own rows — an occurrence of it
    # in a campaign has its own (`OccurrenceStateMixin`, `app/occurrences.py`).
    occurrence_id: ClassVar[None] = None
    gear: Mapped[list["CharacterGear"]] = relationship(
        primaryjoin=_own_rows("CharacterGear"), cascade="all, delete-orphan"
    )
    wands: Mapped[list["CharacterWand"]] = relationship(
        primaryjoin=_own_rows("CharacterWand"), cascade="all, delete-orphan", order_by="CharacterWand.created_at"
    )
    effects: Mapped[list["CharacterEffect"]] = relationship(
        primaryjoin=_own_rows("CharacterEffect"), cascade="all, delete-orphan"
    )
    ability_usages: Mapped[list["CharacterAbilityUsage"]] = relationship(
        primaryjoin=_own_rows("CharacterAbilityUsage"), cascade="all, delete-orphan"
    )
    ability_damage: Mapped[list["CharacterAbilityDamage"]] = relationship(
        primaryjoin=_own_rows("CharacterAbilityDamage"), cascade="all, delete-orphan"
    )
    spell_preparations: Mapped[list["CharacterSpellPreparation"]] = relationship(
        primaryjoin=_own_rows("CharacterSpellPreparation"), cascade="all, delete-orphan"
    )
    spell_slot_usages: Mapped[list["CharacterSpellSlotUsage"]] = relationship(
        primaryjoin=_own_rows("CharacterSpellSlotUsage"), cascade="all, delete-orphan"
    )
    # Animal companions only (roadmap slice 10 step 5).
    companion_tricks: Mapped[list["CharacterCompanionTrick"]] = relationship(cascade="all, delete-orphan")
    languages: Mapped[list["CharacterLanguage"]] = relationship(cascade="all, delete-orphan")

    @property
    def level(self) -> int:
        """Total character level = sum of class levels = count of `levels` rows."""
        return len(self.levels)

    @property
    def classes(self) -> list[dict]:
        """Reconstructs the class-row shape the creation wizard submitted
        (`[{class_name, level, archetypes, is_favored, options}, ...]`) from
        `levels` (always a root `BaseClass` per row — see `CharacterLevel`)
        plus `class_memberships` (which root classes/archetypes the character
        has, and which root is favored) — not a separate stored list.

        Levels are grouped by root class regardless of position (not just
        consecutive runs): a future non-contiguous multiclass level-up
        (Fighter/Rogue/Fighter) should total "Fighter: 2", not split into two
        entries, since archetype selection no longer lives per-level."""
        options_by_root_id: dict[uuid.UUID, dict[str, list[str]]] = {}
        for option in self.class_options:
            group = options_by_root_id.setdefault(option.base_class_id, {})
            group.setdefault(option.group_key, []).append(option.choice)

        favored_by_root_id: dict[uuid.UUID, bool] = {}
        archetypes_by_root_id: dict[uuid.UUID, list[str]] = {}
        for membership in self.class_memberships:
            base_class = membership.base_class
            if base_class.arch_class_of is None:
                favored_by_root_id[base_class.id] = membership.is_favored
            else:
                archetypes_by_root_id.setdefault(base_class.arch_class_of, []).append(base_class.name)

        order: list[BaseClass] = []
        level_counts: dict[uuid.UUID, int] = {}
        for character_level in self.levels:
            root = character_level.base_class
            if root.id not in level_counts:
                order.append(root)
                level_counts[root.id] = 0
            level_counts[root.id] += 1

        return [
            {
                "id": str(root.id),
                "class_name": root.name,
                "level": level_counts[root.id],
                "archetypes": archetypes_by_root_id.get(root.id, []),
                "is_favored": favored_by_root_id.get(root.id, False),
                "options": options_by_root_id.get(root.id, {}),
            }
            for root in order
        ]

    def _class_level_counts(self) -> dict[BaseClass, int]:
        """How many `levels` rows this character has per root class taken —
        the shared grouping `bab`/`saves` need (each class's own progression
        is computed against its own level count, then summed, per
        `requirements_v2.md` §2's multiclass rule)."""
        counts: dict[uuid.UUID, int] = {}
        roots: dict[uuid.UUID, BaseClass] = {}
        for character_level in self.levels:
            root = character_level.base_class
            counts[root.id] = counts.get(root.id, 0) + 1
            roots[root.id] = root
        return {roots[root_id]: count for root_id, count in counts.items()}

    @property
    def bab(self) -> int:
        """Total base attack bonus, computed (not stored) from each class's
        own `bab_progression` and level count, summed across classes."""
        return sum(class_bab(root.bab_progression, count) for root, count in self._class_level_counts().items())

    @property
    def saves(self) -> dict[str, int]:
        """Total Fortitude/Reflex/Will save bonuses, computed (not stored)
        the same way as `bab` — each class's own good/poor progression
        against its own level count, summed across classes."""
        counts = self._class_level_counts()
        return {
            "fort": sum(class_save_bonus(root.fort_save, count) for root, count in counts.items()),
            "ref": sum(class_save_bonus(root.ref_save, count) for root, count in counts.items()),
            "will": sum(class_save_bonus(root.wil_save, count) for root, count in counts.items()),
        }

    @property
    def ability_scores(self) -> dict[str, int]:
        """Base scores plus every level's ability increase. The
        `ability_score_*` columns hold only the point-buy (or companion
        species) scores; an increase is stored once, on its
        `CharacterLevel.ability_increase` (migration `e4b7c1d9a2f6`)."""
        scores = {
            "ST": self.ability_score_st,
            "GE": self.ability_score_ge,
            "KO": self.ability_score_ko,
            "IN": self.ability_score_in,
            "WE": self.ability_score_we,
            "CH": self.ability_score_ch,
        }
        for level in self.levels:
            if level.ability_increase:
                scores[level.ability_increase] += 1
        return scores

    @property
    def skill_ranks(self) -> dict[str, int]:
        """Current ranks per skill, summed from every `CharacterSkillRank`
        row across all levels — never stored as its own total (CLAUDE.md).

        Deliberately collapses every specialization of a `has_specialization`
        skill (Handwerk/Beruf/Auftreten) into one skill-level total. That's
        correct for this property's actual consumers — feat prerequisites
        (`rules/feat_prerequisites.py`) and `HANDLERS` skill-rank threshold
        checks (`routers/feats.py`, `sheet.py`'s `CharacterContext`) — since
        PF1e prerequisites are always phrased against the base skill, never a
        specific specialization (matches this pass's decision to leave
        Skill-Focus-style specialization targeting out of scope). Use
        `skill_rank_details` instead for anything that needs the
        per-specialization breakdown (the sheet, the level-up wizard)."""
        totals: dict[str, int] = {}
        for level in self.levels:
            for entry in level.skill_ranks:
                key = str(entry.skill_id)
                totals[key] = totals.get(key, 0) + entry.ranks
        return totals

    @property
    def skill_rank_details(self) -> list[dict]:
        """Current ranks per (skill, specialization), summed from every
        `CharacterSkillRank` row across all levels — the granular sibling of
        `skill_ranks` (see that property's docstring for why the two don't
        merge into one shape). Feeds `sheet.py`'s per-specialization skill
        rows and `build_character_progression`'s `skillRankDetails` (what the
        level-up wizard reads to pre-seed a character's existing
        specializations as addable-to rows)."""
        totals: dict[tuple[uuid.UUID, uuid.UUID | None, str | None], int] = {}
        for level in self.levels:
            for entry in level.skill_ranks:
                key = (entry.skill_id, entry.specialization_id, entry.custom_specialization)
                totals[key] = totals.get(key, 0) + entry.ranks
        return [
            {
                "skill_id": skill_id,
                "specialization_id": specialization_id,
                "custom_specialization": custom_specialization,
                "ranks": ranks,
            }
            for (skill_id, specialization_id, custom_specialization), ranks in totals.items()
        ]

    @property
    def feat_ids(self) -> list[uuid.UUID]:
        """Every feat granted across all levels, flattened — never stored as
        its own list (CLAUDE.md), same reasoning as `skill_ranks`. Bare ids
        only, for callers that don't care about a feat's sub-choice (e.g.
        `sheet.py`'s catalog join) — see `feats` for the full pick including
        `chosen_weapon_id`/`chosen_skill_id`/`chosen_spell_school`/
        `chosen_manifestation`."""
        return [entry.feat_id for level in self.levels for entry in level.feats]

    @property
    def feats(self) -> list[dict]:
        """Every feat pick across all levels, flattened, each paired with its
        sub-choice if any (roadmap.md's "Talent-Sub-Wahl-Schema") — same
        never-stored-as-its-own-list reasoning as `feat_ids`, just the richer
        shape `CharacterRead`/`CharacterCreate.feats` (schemas/character.py)
        need."""
        return [
            {
                "feat_id": entry.feat_id,
                "chosen_weapon_id": entry.chosen_weapon_id,
                "chosen_skill_id": entry.chosen_skill_id,
                "chosen_skill_id_2": entry.chosen_skill_id_2,
                "chosen_spell_school": entry.chosen_spell_school,
                "chosen_manifestation": entry.chosen_manifestation,
            }
            for level in self.levels
            for entry in level.feats
        ]

    @property
    def feat_skill_pair_choices(self) -> dict[uuid.UUID, frozenset[uuid.UUID]]:
        """`feat_id -> {chosen_skill_id, chosen_skill_id_2}`, for every taken
        feat that actually has both (`CharacterFeat.chosen_skill_id_2`,
        `sub_choice_type == "skill_pair"`, e.g. "Kosmopolit") — feeds
        `rules.context.CharacterContext.feat_skill_pair_choices` (`sheet.py`),
        same reasoning as `trait_skill_choices` above."""
        return {
            entry.feat_id: frozenset({entry.chosen_skill_id, entry.chosen_skill_id_2})
            for level in self.levels
            for entry in level.feats
            if entry.chosen_skill_id_2 is not None
        }

    @property
    def feat_manifestation_choices(self) -> dict[uuid.UUID, str]:
        """`feat_id -> chosen_manifestation`, for every taken feat with one
        (`CharacterFeat.chosen_manifestation`, `sub_choice_type ==
        "manifestation"`, e.g. "Inbegriff des Katzenvolkes") — feeds
        `rules.context.CharacterContext.feat_manifestation_choices`
        (`sheet.py`), same reasoning as `feat_skill_pair_choices` above."""
        return {
            entry.feat_id: entry.chosen_manifestation
            for level in self.levels
            for entry in level.feats
            if entry.chosen_manifestation is not None
        }

    @property
    def trait_ids(self) -> list[uuid.UUID]:
        """Every trait taken across all levels, flattened — same reasoning
        as `feat_ids`."""
        return [entry.trait_id for level in self.levels for entry in level.traits]

    @property
    def trait_skill_choices(self) -> dict[uuid.UUID, uuid.UUID]:
        """`trait_id -> chosen_skill_id`, for every taken trait that actually
        has one (`CharacterTrait.chosen_skill_id`, e.g. "Gewitztes
        Wortspiel") — feeds `rules.context.CharacterContext.trait_skill_choices`
        (`sheet.py`)."""
        return {
            entry.trait_id: entry.chosen_skill_id
            for level in self.levels
            for entry in level.traits
            if entry.chosen_skill_id is not None
        }

    @property
    def spell_ids(self) -> dict[str, list[uuid.UUID]]:
        """Every spell known/in the spellbook, flattened across all levels and
        grouped by `base_class_id` (stringified — UUID keys aren't valid JSON
        object keys, same convention as `CharacterCreate.skill_ranks`) — same
        per-level-audit-but-never-stored-as-its-own-list reasoning as
        `feat_ids`/`trait_ids`, but grouped since a multiclassed character's
        known spells are tracked separately per class."""
        result: dict[str, list[uuid.UUID]] = {}
        for level in self.levels:
            for entry in level.spells:
                result.setdefault(str(entry.base_class_id), []).append(entry.spell_id)
        return result

    @property
    def flex_ability(self) -> str | None:
        """Which attribute the race's flex "+2 to any" bonus (if any) was put
        on, resolved from `racial_choices` via the same `HANDLERS` registry
        used everywhere else — not a stored column. See `routers/races.py`'s
        `resolve_flex_ability_id` for how a choice gets recorded. An
        ability-score-bonus alternate is always the flex pick, never a
        flavor alt-trait (see `alt_traits`)."""
        for choice in self.racial_choices:
            if (attribute := _flex_attribute(choice.ability_id)) is not None:
                return attribute
        return None

    @property
    def alt_traits(self) -> list[str]:
        """Names of chosen optional alternate racial traits — flavor swaps
        (e.g. Elf's Keen Senses variant), distinct from the mandatory flex
        ability-score pick above. Resolved as every `racial_choices` row
        that isn't an ability-score bonus, the mirror image of
        `flex_ability` — not "has no `HANDLERS` entry": alt-traits like
        Bestiensinne or an Elf's Dunkelsicht have handlers of their own."""
        return [choice.ability.name for choice in self.racial_choices if _flex_attribute(choice.ability_id) is None]


def _flex_attribute(ability_id: uuid.UUID) -> str | None:
    """The attribute a racial choice's ability-score bonus goes to, `None`
    for any other alt-trait. Every flex pick resolves to `_attribute_bonus`
    (`rules/race_abilities.py`), which ignores `context` — an empty one is
    correct here, not a shortcut. The explicit `target == SCORE` check
    matters because `HANDLERS` is the merged registry: skill bonuses
    (Bestiensinne) and senses (Dunkelsicht) are reachable from a
    `racial_choices` row too."""
    handler = HANDLERS.get(ability_id)
    if handler is None:
        return None
    modifier = handler(CharacterContext())[0]
    if modifier.target == ModifierTarget.SCORE and modifier.target_id is not None:
        return modifier.target_id
    return None


class CharacterRacialChoice(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Which specific alternate ability a character picked, for any racial
    grant that requires a choice among several `RaceAbilityReplacement`
    options scoped to the character's race: the mandatory "+2 to any
    attribute" flex bonus (Human/Half-Elf/Half-Orc) and optional
    alternate-trait swaps (e.g. Elf's Keen Senses variant) both persist here
    — one shared table rather than a second one per roadmap slice 3, since
    both are "pick one ability id from this race's alternates" the same way."""

    __tablename__ = "character_racial_choices"
    __table_args__ = (UniqueConstraint("character_id", "ability_id"),)

    character_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("characters.id"))
    ability_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_race_abilities.id"))

    ability: Mapped["BaseRaceAbility"] = relationship()


class CharacterClassAbilityWeaponChoice(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Which weapon a character picked for a class ability whose
    `BaseClassAbility.requires_weapon_choice` is set (2026-08-25, Kensai's
    "one type of martial or exotic weapon he chooses at 1st level") — not
    level-scoped, same "made once, tied to the character overall" shape as
    `CharacterRacialChoice` (the ability grant itself is derived from
    `body.classes`, not a per-level pick like `CharacterFeat`/`CharacterTrait`).

    Read by `rules/class_weapon_choices.py`, which resolves the chosen
    weapon's id into both a proficiency (folded into `CharacterContext.
    chosen_weapon_ids`, `rules/proficiency.py`) and a free Weapon-Focus-
    equivalent attack bonus for that same weapon — Kensai's ability grants
    both from this one choice, with no feat spent on either."""

    __tablename__ = "character_class_ability_weapon_choices"
    __table_args__ = (UniqueConstraint("character_id", "ability_id"),)

    character_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("characters.id"))
    ability_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_class_abilities.id"))
    weapon_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_items.id"))


class CharacterLevel(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """One row per character level (readme.md's ER diagram): which class was
    taken at that level, and (once class hit-die data exists) the hit points
    rolled/gained at it. `base_class_id` always points at a root `BaseClass`
    row (`arch_class_of is None`) — never an archetype variant; archetype
    selection lives once per class-taken in `CharacterClass`, not per level,
    so a level-up only ever needs to record the base class. `Character.level`/
    `Character.classes` are derived from these rows rather than stored
    directly, so multiclassing and future level-up history need no schema
    change."""

    __tablename__ = "character_levels"
    __table_args__ = (UniqueConstraint("character_id", "level"),)

    character_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("characters.id"))
    level: Mapped[int] = mapped_column(Integer)
    base_class_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_classes.id"))
    hit_points: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Which ability key ("ST"/"GE"/...) got its +1 at this level, if any (PF1e
    # grants one every 4th character level). The score itself only ever lives
    # on Character.ability_score_* (bumped once, in place, at level-up) — this
    # column is purely the audit fact a level-up history log needs to say
    # *which* level an increase happened at, same per-level-audit convention
    # as skill_ranks/feats/traits/spells below.
    ability_increase: Mapped[str | None] = mapped_column(String(2), nullable=True)
    # A companion's HD whose choices (HP if still null, skill ranks, feats,
    # ability increase) haven't been made yet (roadmap slice 10 step 3):
    # set on every HD creation/the HD sync adds, cleared by the companion
    # mode of the level-up endpoint, lowest HD first. Always false for a PC.
    choices_pending: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    base_class: Mapped[BaseClass] = relationship()
    skill_ranks: Mapped[list["CharacterSkillRank"]] = relationship(cascade="all, delete-orphan")
    feats: Mapped[list["CharacterFeat"]] = relationship(cascade="all, delete-orphan")
    traits: Mapped[list["CharacterTrait"]] = relationship(cascade="all, delete-orphan")
    spells: Mapped[list["CharacterSpell"]] = relationship(cascade="all, delete-orphan")


class CharacterSkillRank(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Ranks granted to a skill by one specific `CharacterLevel` — an audit
    entry, not a running total. A character's current ranks in a skill is
    always SUM(ranks) across these rows (see `Character.skill_ranks`/
    `skill_rank_details`), computed rather than stored redundantly
    (CLAUDE.md). Multi-level creation collapses onto the highest
    `CharacterLevel` row created in that request (no per-level breakdown
    asked of the wizard); a later level-up (roadmap slice 7) instead adds
    one new row per skill tied to the new level, holding only that level's
    newly bought ranks — same table, same insert shape, just a smaller
    delta.

    Exactly one of `specialization_id`/`custom_specialization` is set when
    `skill.has_specialization` is true (Handwerk/Beruf/Auftreten — PF1e RAW
    requires a concrete specialization like "Beruf (Seemann)" before ranks
    mean anything), and both are null otherwise. Validated server-side
    (`routers/characters.py`'s `_validate_skill_specialization`), not by a DB
    constraint — same split as `CharacterFeat.chosen_weapon_id`/
    `chosen_skill_id`/`chosen_spell_school`. The widened
    `UniqueConstraint` below has the same limitation that pattern already
    accepts: Postgres treats `NULL` as distinct from `NULL`, so it doesn't by
    itself stop two rows for the same non-specialized skill at the same
    level — server-side validation is the real defense, not the constraint."""

    __tablename__ = "character_skill_ranks"
    __table_args__ = (
        UniqueConstraint(
            "level_id",
            "skill_id",
            "specialization_id",
            "custom_specialization",
            name="character_skill_ranks_specialization_uq",
        ),
    )

    level_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("character_levels.id"))
    skill_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_skills.id"))
    specialization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("base_skill_specializations.id"), nullable=True
    )
    custom_specialization: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ranks: Mapped[int] = mapped_column(Integer)


class CharacterClassOption(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A chosen value for one of a class's `optionGroups` (domain, bloodline,
    mystery, arcane school, favored enemy/terrain, Rogue's trick, ...) from
    `classes.json`. One row per chosen value — a group allowing multiple
    picks (e.g. domains, max 2) is multiple rows sharing `group_key`.
    `base_class_id` is always the root class's id (options apply to the
    class as a whole, same reasoning as `CharacterClass.is_favored`).

    `level_id` (FK `character_levels`) is the level this specific pick was
    made at — same per-level audit shape as `CharacterFeat`/
    `CharacterSkillRank`. For a one-time group (domain/bloodline/school/
    enemy/terrain), creation-time picks collapse onto the highest
    `CharacterLevel` row created in that request, same convention as
    `CharacterSkillRank`. For a repeated-pick group (see
    `BaseClassOptionGroup.max_choices`'s docstring), each pick's `level_id`
    is whichever level-up granted it.

    `grant_id` (FK `base_class_ability_grants`, nullable) is only set for a
    repeated-pick group: which specific recurring grant occurrence (e.g.
    *the level-12 Trick grant*, not just "a Trick pick") this choice fills.
    Null for one-time groups, which aren't tied to any single grant
    occurrence. Eligibility that depends on which occurrence it is (e.g.
    Rogue's "Verbesserte Tricks" pool only opening up from level 10 onward)
    is data now, not a hardcoded join: it's `BaseClassOptionChoice.min_level`
    on the tricks in that pool (`base_class.py`), checked against the
    occurrence's own `grant.level` — the same field also carries per-choice
    thresholds that don't line up with a single class-wide cutoff (Mystiker/
    Oracle's Offenbarung choices each have their own minimum Mystiker level).
    `BaseClassOptionChoice.requires_choice_id` is the sibling field for
    eligibility gated by an earlier pick in a *different* group (Oracle's
    Offenbarung choices being scoped to the chosen Mysterium).

    `choice_id` (FK `base_class_option_choices`, nullable) is the real
    reference to the picked option — resolved and stored at write time,
    since `_validate_options` (`routers/characters.py`) already guarantees
    every stored `choice` string matches a real `BaseClassOptionChoice.name`
    in that group before the row is created. `choice` (the free string)
    stays as a cheap display/debug mirror, not the source of truth."""

    __tablename__ = "character_class_options"

    character_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("characters.id"))
    base_class_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_classes.id"))
    group_key: Mapped[str] = mapped_column(String(64))
    choice: Mapped[str] = mapped_column(String(255))
    level_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("character_levels.id"), nullable=True
    )
    grant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("base_class_ability_grants.id"), nullable=True
    )
    choice_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("base_class_option_choices.id"), nullable=True
    )

    # Plain many-to-one, no back_populates/cascade — exists so a caller can
    # assign `level=some_level_row` instead of `level_id=some_level_row.id`.
    # The latter reads `None` when `some_level_row` hasn't been flushed yet
    # (its id is a client-side `uuid.uuid4` default, not applied until
    # flush); assigning the relationship lets SQLAlchemy resolve the FK from
    # object identity at flush time instead, same as `last_level_row.feats
    # .append(CharacterFeat(...))` already relies on for `level_id` there.
    level: Mapped["CharacterLevel | None"] = relationship()


class CharacterClass(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """One row per class-or-archetype a character has. Both root classes and
    archetype variants live in the same `base_classes` catalog (distinguished
    by `arch_class_of`), so this is a simple membership join: taking Fighter
    with one archetype is two rows — the Fighter root row and the archetype
    row — with no nested table needed to support any number of archetypes.
    `is_favored` only ever applies to root rows (a specific archetype isn't
    independently "favored" — the class as a whole is); nothing computes a
    favored-class bonus yet, this just records the choice."""

    __tablename__ = "character_classes"

    character_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("characters.id"))
    base_class_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_classes.id"))
    is_favored: Mapped[bool] = mapped_column(Boolean, default=False)

    base_class: Mapped[BaseClass] = relationship()


class CharacterGear(Base, UUIDPrimaryKeyMixin, TimestampMixin, OccurrenceStateMixin):
    """A character's current inventory: one row per distinct `BaseItem` held,
    with a quantity — not a per-`CharacterLevel` audit trail like
    `CharacterFeat`/`CharacterTrait` (gear is bought/found/dropped during
    play, not gained at level-up), so this is keyed by `character_id`
    directly, matching roadmap slice 4's character-scoped
    `POST/PATCH/DELETE .../gear` endpoints.

    `equipped_slot` (roadmap slice 4) is one of the paperdoll's slot keys
    (`"ruestung"`/`"schild"` today — the only two with a real mechanical
    effect, since `BaseItem.ac_bonus` only exists for armor/shield; see
    `sheet.py`) or null if carried but not worn. `enhancement` is the item
    instance's own magic "+N" bonus (two characters' "+1" and "+2" longswords
    are the same `BaseItem` row with different `enhancement`), folded
    directly into `BaseItem.ac_bonus` for armor/shield at AC-computation time
    rather than tracked as a separate stacking type — PF1e combines armor/
    shield enhancement into the one armor/shield bonus, it isn't distinct.
    `is_masterwork` is the same "instance state, not catalog state"
    convention as `enhancement` — whether *this* character's copy was bought
    as masterwork quality, priced by `BaseItem.masterwork_price_delta` (that
    field's docstring covers why the surcharge itself is catalog data but
    the boolean isn't: two characters' plain and masterwork "Diebeswerkzeug"
    are the same `BaseItem` row with a different flag here, same as two
    longswords with different `enhancement`). `sheet.py`'s
    `_build_weapon_attacks` applies its RAW +1 attack bonus only when no
    actual magical `enhancement` is already active on the same weapon (the
    two don't stack — a weapon with any enhancement bonus is already
    masterwork by RAW, so the flag stops contributing once one exists);
    tools carry the flag too (`_build_gear`'s `isMasterwork`) but nothing
    yet computes their +2 skill-check bonus (no tool-to-skill mapping
    exists in this app, see `todos.md`).
    `properties` (e.g. "Flammend") is descriptive freetext for anything not
    (yet) in the `BaseWeaponSpecialAbility` catalog; a named ability that
    *is* cataloged should go in `special_abilities` instead (structured,
    resolved via `app.rules.weapon_abilities`) rather than typed here too —
    same "not evaluated by rule logic yet" convention as `BaseItem.category`
    for whatever stays freetext.

    `stored_spell_id`/`charges_remaining`/`uses_remaining_today`/`is_active`
    (roadmap.md's "Wondrous-Item-Katalog mit echter Attributsboni-Wirkung",
    decided 2026-08-04) are the per-instance usage state for wondrous/ring/
    wand items — the catalog (`BaseItem.uses_per_day`/`max_charges`) only
    declares the maximum, these columns are the moving counters, same
    reasoning as `enhancement` above. `stored_spell_id` is only set for a
    wand instance (one generic `BaseItem` category "wand" catalog row covers
    every wand — which spell is stored is purely a per-instance fact).
    `charges_remaining` counts down for wands and never resets on its own.
    `uses_remaining_today` counts down for "N-mal pro Tag" items and is only
    reset by the character's rest endpoint (`routers/characters.py`) back to
    `BaseItem.uses_per_day` **times this row's `quantity`** — a deliberate,
    narrow pull-forward of roadmap slice 5's "rest" concept, not its full
    duration/effect tracking. The `× quantity` matters once a character owns
    more than one physical copy of the same activatable item (e.g. two
    Perlen der Macht of the same grade): this one row (unique per
    `character_id`+`item_id`, see above) is the *pooled* counter across every
    copy, not a single copy's own — `routers/characters.py`'s `add_gear`/
    `update_gear`/`rest` all scale by `quantity` for this reason, not just
    the reset.
    `is_active` is the on/off state for unlimited-use "aktivierbar" items
    whose effect is toggled rather than consumed (e.g. Energieschildring:
    +2 RK only while active) — needed even without a use limit, since a
    computed bonus still has to know whether the item is currently on."""

    __tablename__ = "character_gear"
    __table_args__ = (
        unique_per_played("item_id", name="uq_character_gear"),
        occurrence_link("character_gear"),
    )

    character_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("characters.id"))
    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_items.id"))
    quantity: Mapped[int] = mapped_column(Integer)
    equipped_slot: Mapped[str | None] = mapped_column(String(32), nullable=True)
    enhancement: Mapped[int] = mapped_column(Integer, default=0)
    is_masterwork: Mapped[bool] = mapped_column(Boolean, default=False)
    properties: Mapped[list[str]] = mapped_column(JSON, default=list)
    stored_spell_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("base_spells.id"), nullable=True
    )
    charges_remaining: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uses_remaining_today: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    # The one special material this copy is made of (`BaseMaterial`, PRD
    # "Besondere Materialien"; one per item by decision 2026-11-09 — the PRD
    # itself only gives an armor the best of several). Its effects are
    # `rules/materials.py`'s.
    material_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("base_materials.id"), nullable=True
    )

    special_abilities: Mapped[list["CharacterGearSpecialAbility"]] = relationship(cascade="all, delete-orphan")
    material: Mapped["BaseMaterial | None"] = relationship()


class CharacterWand(Base, UUIDPrimaryKeyMixin, TimestampMixin, OccurrenceStateMixin):
    """One physical wand a character owns — its stored spell and its own
    depleting charge counter. Deliberately *not* a `CharacterGear` row:
    that table is unique per `(character_id, item_id)` (a pooled `quantity`
    counter per catalog item), which can't hold two wands with different
    spells and independent charges. A wand is identified by its own `id`
    (the generic catalog "Zauberstab" row only prices/describes the item
    type). `max_charges` is copied from the PF1e default (50) at creation so
    a house-ruled or partially charged wand needs no catalog change;
    `charges_remaining` counts down on use and never resets. The wand's
    minimum caster level/spell grade is not stored — it is derived from
    `spell_id` when the sheet is built (`sheet._build_wands`)."""

    __tablename__ = "character_wands"
    __table_args__ = (occurrence_link("character_wands"),)

    character_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("characters.id"))
    spell_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_spells.id"))
    charges_remaining: Mapped[int] = mapped_column(Integer, default=50)
    max_charges: Mapped[int] = mapped_column(Integer, default=50)


class CharacterAbilityDamage(Base, UUIDPrimaryKeyMixin, TimestampMixin, OccurrenceStateMixin):
    """Running total of non-drain-from-score ability penalties per ability
    (roadmap.md §5). Written by a failed save against a custom poison/
    disease, the manual correction on the sheet and the day tick's natural
    healing (`rules/ability_damage.py`). PF1e has three distinct kinds
    (`kind`): temporary "damage" (heals 1 point/ability/day of full rest),
    permanent "drain" (needs restoration magic), and permanent "burn" (never
    heals) — same `ability_mod`-facing effect (subtract from the score at
    read time, alongside `Character.ability_score_*`, same
    composition-vs-computation split CLAUDE.md uses everywhere), but
    different recovery rules, so `kind` has to be its own column rather than
    folded into a single number.

    One row per (character, ability, kind) rather than one row per source
    application: PF1e ability damage/drain from multiple sources simply
    sums into one running total per ability (`roadmap.md`'s "ability damage
    from two sources sums") and heals as one pool, not per-source — so
    there's nothing a source-level row would let the rules do that summing
    into this row on `UPDATE` doesn't already cover. `amount` is always the
    current total, not a delta log."""

    __tablename__ = "character_ability_damage"
    __table_args__ = (
        unique_per_played("ability", "kind", name="uq_character_ability_damage"),
        occurrence_link("character_ability_damage"),
    )

    character_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("characters.id"))
    # "ST"/"GE"/"KO"/"IN"/"WE"/"CH" — same short codes as `Character.ability_scores`'s dict keys.
    ability: Mapped[str] = mapped_column(String(2))
    kind: Mapped[str] = mapped_column(String(16))
    amount: Mapped[int] = mapped_column(Integer, default=0)
