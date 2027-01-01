import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, OccurrenceStateMixin, TimestampMixin, UUIDPrimaryKeyMixin, occurrence_link, unique_per_played


class BaseSpell(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Identity-only global spell catalog — one row per spell regardless of
    which class(es) can cast it (a spell's grade is per-class, see
    `BaseClassSpell`, not a property of the spell itself). Replaces
    `spells_by_class.json`'s bare per-class name lists.

    `is_persistent_effect` (roadmap slice 5) marks spells that create a
    tracked `CharacterEffect` row when cast — most spells are instantaneous
    (damage, a single save-or-nothing) and don't; buffs/debuffs with a real
    duration (Vergrößern Person, Person betäuben) do.

    `casting_time`/`range`/`target_or_area`/`duration`/`saving_throw`/
    `spell_resistance` are the PRD stat-block fields (Zeitaufwand/Reichweite/
    Ziel-Effekt-Bereich/Wirkungsdauer/Rettungswurf/Zauberresistenz) — free
    text, not structured, since PF1e phrases them too irregularly to be
    worth decomposing further (e.g. `range` mixes fixed distances with
    formulas like "Nah (7,50 m + 1,50 m/2 Stufen)"). All nullable: a spell
    that's just a "funktioniert wie X, außer ..." variant of a base spell
    often has no stat block of its own on its PRD page at all.

    `duration_rounds_per_level` (2026-09-05) is `duration`'s one structured
    sibling: for a persistent-effect spell whose free-text duration is
    "X/Stufe" (Magierrüstung's "1 Stunde/Stufe" = 600, Schild des Glaubens'
    "1 Min./Stufe" = 10), this is that per-level round count, letting the
    activation popup pre-fill/recompute the duration field as the player
    types a caster level — unlike `BaseClassAbility.default_duration_rounds`
    (a flat, level-independent constant, e.g. Kampfmagus's Arkaner Vorrat),
    a spell's "X/Stufe" duration has no single constant to pre-fill with, it
    scales with whatever level the player enters in that same form. `None`
    for every non-"/Stufe" duration (instantaneous spells, a flat duration,
    or simply not parsed yet) — the popup falls back to a blank field the
    same way it already does for every persistent-effect spell today."""

    __tablename__ = "base_spells"

    name: Mapped[str] = mapped_column(String(255))
    school: Mapped[str] = mapped_column(String(64))
    description: Mapped[str] = mapped_column(Text)
    is_persistent_effect: Mapped[bool] = mapped_column(Boolean, default=False)
    casting_time: Mapped[str | None] = mapped_column(String(255), nullable=True)
    range: Mapped[str | None] = mapped_column(String(255), nullable=True)
    target_or_area: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration: Mapped[str | None] = mapped_column(String(255), nullable=True)
    saving_throw: Mapped[str | None] = mapped_column(String(255), nullable=True)
    spell_resistance: Mapped[str | None] = mapped_column(String(64), nullable=True)
    duration_rounds_per_level: Mapped[int | None] = mapped_column(Integer, nullable=True)


class BaseSpellComponent(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Verbal/somatic/material/focus components, keyed by `(spell_id,
    tradition)` rather than by spell alone — the same spell's arcane and
    divine version can require different components (material vs. divine
    focus in particular). `tradition` is `'arcane'` or `'divine'`, matching
    `BaseClass.spell_tradition`. Pure descriptive data for now — nothing
    computes off it yet; it exists so a later "available actions" pass
    (roadmap slice 6) can check for a component pouch/holy symbol without a
    schema change."""

    __tablename__ = "base_spell_components"
    __table_args__ = (UniqueConstraint("spell_id", "tradition"),)

    spell_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_spells.id"))
    tradition: Mapped[str] = mapped_column(String(16))
    verbal: Mapped[bool] = mapped_column(Boolean, default=False)
    somatic: Mapped[bool] = mapped_column(Boolean, default=False)
    material: Mapped[bool] = mapped_column(Boolean, default=False)
    material_description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    focus: Mapped[bool] = mapped_column(Boolean, default=False)
    focus_description: Mapped[str | None] = mapped_column(String(255), nullable=True)


class BaseClassSpell(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Which classes can cast a spell, and at what grade — a spell's grade is
    per-class in PF1e (e.g. Cleric 3rd / Bard 2nd for the same spell), not a
    spell-level constant. Mirrors `BaseClassSkill`'s join shape.
    `base_class_id` is always a root class's id, same simplification as
    `BaseClassSkill`/`BaseClassAbilityGrant` (archetypes don't change a
    class's spell list yet)."""

    __tablename__ = "base_class_spells"
    __table_args__ = (UniqueConstraint("base_class_id", "spell_id"),)

    base_class_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_classes.id"))
    spell_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_spells.id"))
    grade: Mapped[int] = mapped_column(Integer)

    spell: Mapped["BaseSpell"] = relationship()


class BaseClassSpellsKnown(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """The classic per-class "spells known by level" table (e.g. a 3rd-level
    Sorcerer knows 4 grade-0 and 2 grade-1 spells) — one row per
    `(base_class_id, level, grade)` combination that exists at all; row
    *presence* is also the grade-accessibility gate: if no row exists for a
    given level/grade, that grade isn't castable yet at that level, for any
    casting style.

    `count` is the cumulative known-spells cap at that level for spontaneous
    casters (`BaseClass`s whose `classes.json` `spellType` is
    `'spontaneous'`) — a level-up grants only the *delta* versus the
    previous level's count for the same grade, never re-grants the whole
    total. For arcane-prepared (Wizard-style) classes, `count` is unused
    (nullable) — the spellbook has no known-spell cap, so only row
    *presence* matters there, purely for the grade gate."""

    __tablename__ = "base_class_spells_known"
    __table_args__ = (UniqueConstraint("base_class_id", "level", "grade"),)

    base_class_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_classes.id"))
    level: Mapped[int] = mapped_column(Integer)
    grade: Mapped[int] = mapped_column(Integer)
    count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Real daily spell-slot count at this (class, level, grade) — the piece
    # `build_arcane_prepared_spells_known_seed.py`'s docstring explicitly
    # said this app didn't track yet. Unlike `count` (spontaneous casters'
    # known-spell cap), this is populated for *every* prepared class (arcane
    # and divine) as well as spontaneous ones — same row, disjoint-purpose
    # columns, since both are already keyed by exactly `(base_class_id,
    # level, grade)`. `rules/spells.py`'s `total_spell_slots` adds the
    # ability-modifier bonus on top of this base value at read time.
    spells_per_day: Mapped[int | None] = mapped_column(Integer, nullable=True)


class BaseClassSpellGrant(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A fixed, level-gated bonus spell a class (or one of its
    `BaseClassOptionChoice`s) grants automatically — no player choice
    involved, unlike `BaseClassAbilitySpellOption` (`base_class.py`).
    Concretely: Hexenmeister's "Zauber des Blutes" (each bloodline grants
    one specific spell at each of a fixed set of odd levels). Same shape as
    `BaseClassAbilityGrant` but for a spell instead of an ability — a
    character gaining this just gets an ordinary `CharacterSpell` row
    auto-inserted at the matching level, nothing new needed on that side.

    `option_choice_id` is null for a class-wide fixed spell (no class
    currently needs that shape, but the column matches
    `BaseClassAbilityGrant`'s optionality for consistency) and set for the
    bloodline/domain/etc. that grants this specific spell at this level.

    `grade` is null when the spell keeps its grade from the class's own list
    (`BaseClassSpell`). It is set when the grant fixes the grade itself: the
    Göttlicher Jäger's domain spells are known at their domain grade, and
    most of them aren't on the Jäger's list at all
    (`scripts/build_divine_hunter_domain_spells.py`). Set wins over the
    list's grade (`rules/spells.py`'s `granted_spell_grades`)."""

    __tablename__ = "base_class_spell_grants"
    __table_args__ = (UniqueConstraint("base_class_id", "option_choice_id", "spell_id", "level"),)

    base_class_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_classes.id"))
    option_choice_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("base_class_option_choices.id"), nullable=True
    )
    spell_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_spells.id"))
    level: Mapped[int] = mapped_column(Integer)
    grade: Mapped[int | None] = mapped_column(Integer, nullable=True)


class CharacterSpell(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A spell known/in the spellbook, granted at one specific
    `CharacterLevel` — same per-level audit shape as `CharacterFeat`/
    `CharacterTrait`, but also keyed by `base_class_id` since a multiclassed
    character's known-spell budget is tracked separately per class (the same
    spell could in principle be known via two different classes). The in-play
    "add to spellbook" action (`requirements_v2.md` §2.2, arcane-prepared
    classes only) collapses onto the character's current highest
    `CharacterLevel`, same pattern used for multi-level creation elsewhere."""

    __tablename__ = "character_spells"
    __table_args__ = (UniqueConstraint("level_id", "base_class_id", "spell_id"),)

    level_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("character_levels.id"))
    base_class_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_classes.id"))
    spell_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_spells.id"))

    spell: Mapped["BaseSpell"] = relationship()


class CharacterSpellPreparation(Base, UUIDPrimaryKeyMixin, TimestampMixin, OccurrenceStateMixin):
    """How many copies of a spell a character has prepared *today*, and how
    many of those have been cast today — the roadmap-slice-6 piece
    `CharacterSpell` can't cover itself, since that table's own
    `(level_id, base_class_id, spell_id)` uniqueness is about the permanent
    known-list/spellbook and actively forbids more than one row per spell
    (see that model's docstring). Preparing the same spell more than once a
    day is legal in PF1e, so this is a *count* per `(character, base_class,
    spell, slot_grade)` rather than one row per copy — a stepper's `+`/`-`,
    not N rows to juggle. The spell's own grade isn't stored here: it's a
    property of the `(base_class, spell)` pair (`BaseClassSpell`), looked up
    the same way `sheet.py` already does, not duplicated onto this row.

    `slot_grade` (roadmap "Zauber in einem höheren Slot vorbereiten" concept,
    `roadmap.md`) is the grade of the *slot pool* this prepared copy draws
    from — equal to the spell's own grade in the ordinary case, but PF1e RAW
    lets a prepared caster (arcane or divine) prepare a spell into a slot of
    a *higher* grade than the spell's own (never lower). A character can
    therefore have two rows for the same spell (e.g. one in its own grade-1
    slot, a second borrowed from a grade-2 slot) — hence `slot_grade` being
    part of the uniqueness key below rather than a size-1 assumption.
    `routers/characters.py`'s `prepare_spell` is the only place that creates
    a row with `slot_grade != class_spell.grade`; every reader that cares
    "how many of grade N's slots are spent" groups by `slot_grade`, while
    anything computing the spell's own mechanics (its save DC) must keep
    using the spell's real grade, never `slot_grade` — see `sheet.py`'s
    `_build_prepared_spell_grades` docstring for that distinction.

    Arcane-prepared classes only allow `spell_id`s already in the
    character's spellbook (`CharacterSpell`); divine-prepared classes allow
    any spell on the class's full list at an accessible grade (no spellbook)
    — see `routers/characters.py`'s `prepare_spell`. `used_count <=
    prepared_count` is a routers-enforced invariant, not a DB constraint:
    casting increments `used_count`, unpreparing is blocked once it would
    drop `prepared_count` below `used_count`.

    Rows are wiped outright (not zeroed) on a rest/day-tick
    (`rules/daily_limits.py`'s `reset_spell_preparations`) — `requirements_v2.md`
    §2.2 is explicit that prepared spells reset along with consumed ones, so
    a new day means re-preparing from scratch, same "missing row means
    nothing prepared" lazy-default convention `CharacterAbilityUsage` uses
    for its own daily reset."""

    __tablename__ = "character_spell_preparations"
    __table_args__ = (
        unique_per_played("base_class_id", "spell_id", "slot_grade", name="uq_character_spell_preparation"),
        occurrence_link("character_spell_preparations"),
    )

    character_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("characters.id"))
    base_class_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_classes.id"))
    spell_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_spells.id"))
    slot_grade: Mapped[int] = mapped_column(Integer)
    prepared_count: Mapped[int] = mapped_column(Integer, default=0)
    used_count: Mapped[int] = mapped_column(Integer, default=0)


class CharacterSpellSlotUsage(Base, UUIDPrimaryKeyMixin, TimestampMixin, OccurrenceStateMixin):
    """Per-day spell-slot consumption for spontaneous casters (Barde/
    Hexenmeister/Mystiker) — the counterpart to `CharacterSpellPreparation`
    for the caster type that has no per-spell preparation step at all,
    only a shared pool of slots per grade (`requirements_v2.md` §2.2's
    "spontanes Zauberwirken"). One row per `(character, base_class, grade)`,
    not per spell: any known spell of that class can be cast from any slot
    of its own grade *or higher* (PF1e's universal "a higher slot can cast a
    lower-grade spell" rule), so the pool is never keyed to a specific
    spell. `used_today` only ever counts up; the remaining amount at a given
    grade is always `total_spell_slots(...) - used_today`, computed at read
    time. Same lazy-default convention as `CharacterAbilityUsage`/
    `CharacterSpellPreparation`: a missing row means 0 used today, and a
    rest/day-tick deletes rows outright rather than zeroing them
    (`rules/daily_limits.py`'s `reset_spell_preparations`).

    Deliberately not `CharacterAbilityUsage` itself: that table's `source_id`
    is a UUID keyed to a catalog ability row, and a spell grade is a bare
    int with no natural UUID to key on — a dedicated table avoids a
    synthetic-UUID workaround for that one mismatch.

    Per-spell "is this castable right now" is never stored anywhere for
    this caster type (see `sheet.py`'s `_build_prepared_spell_grades`
    spontaneous branch) — it's derived fresh from this table on every read,
    so there's no explicit reset step needed when a slot frees back up
    (there's nothing per-spell to reset)."""

    __tablename__ = "character_spell_slot_usages"
    __table_args__ = (
        unique_per_played("base_class_id", "grade", name="uq_character_spell_slot_usage"),
        occurrence_link("character_spell_slot_usages"),
    )

    character_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("characters.id"))
    base_class_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_classes.id"))
    grade: Mapped[int] = mapped_column(Integer)
    used_today: Mapped[int] = mapped_column(Integer, default=0)
