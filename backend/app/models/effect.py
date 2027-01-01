import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, OccurrenceStateMixin, TimestampMixin, UUIDPrimaryKeyMixin, occurrence_link, unique_per_played

if TYPE_CHECKING:
    from .base_class import BaseClassAbility
    from .creature import BaseCreature


class BaseCondition(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Identity-only catalog (roadmap slice 5) for conditions/poisons/
    diseases/curses that aren't already a `BaseSpell`/`BaseClassAbility` row
    — mirrors `BaseRaceAbility`/`BaseClassAbility`'s identity-only shape.
    Seeded 2026-08-05 via `scripts/build_conditions_seed.py` (33 standard
    conditions, 35 example poisons, 11 example diseases).

    `type` is a plain categorization tag ("condition"/"poison"/"disease") —
    same plain-string convention as `BaseFeat.type` — for grouping/filtering
    a picker UI and choosing sensible default activation fields (a
    poison/disease is frequency+successes-shaped, a plain condition is
    usually duration-shaped). SG/Inkubationszeit/Frequenz/Heilung stay in
    `description` as formatted text for display — same as
    `BaseSpell.description` holds a spell's full text — but where that text
    states a single fixed number (not a dice roll), it's additionally
    parsed into `default_*` below (round-normalized, same unit as
    `CharacterEffect`'s matching field) so the activation form can pre-fill
    it instead of making the player retype it. `None` means either the
    catalog entry doesn't have that shape (e.g. a condition's
    `default_frequency_rounds`) or the source text wasn't a fixed number
    (dice-based, e.g. "1W4 Tage", or "-"/not stated) — the player still
    types those in by hand, read off `description`."""

    __tablename__ = "base_conditions"

    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    type: Mapped[str] = mapped_column(String(32))
    default_incubation_rounds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    default_duration_rounds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    default_frequency_rounds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    default_successes_required: Mapped[int | None] = mapped_column(Integer, nullable=True)


class CharacterEffect(Base, UUIDPrimaryKeyMixin, TimestampMixin, OccurrenceStateMixin):
    """One applied instance of an effect on a character (roadmap slice 5) —
    a row per instance, not per character+effect, since the same effect can
    be active from two independent sources with two independent countdowns.

    `source_type`/`source_id` is a discriminated reference into whichever
    catalog the effect actually comes from (`base_spells`/
    `base_class_abilities`/`base_conditions`) — the same "plain-tag"
    convention as `BaseFeat.type`, not three nullable FK columns.

    `level` is the effect's potency/Stufe (e.g. the caster level behind an
    "X/level" duration) — asked of the player at activation time since
    nothing else in the data model can derive it, and fixed for the row's
    lifetime (a failed save does not escalate it).

    `incubation_remaining`/`duration_remaining` are plain round-based
    countdowns for effects with a flat duration. `frequency_rounds`/
    `next_check_in`/`successes_current`/`successes_required` are instead for
    effects resolved via repeated saves (poison/disease): `next_check_in`
    counts down to the next due save and resets to `frequency_rounds` after
    every save regardless of outcome; `successes_current` resets to 0 on a
    failure and the row is deleted once it reaches `successes_required`. An
    instance uses one countdown style or the other, not necessarily both.

    `target_item_id` (2026-08-26, Kampfmagus's Arkaner Vorrat) is a generic,
    optional reference to a `BaseItem` for an effect that temporarily buffs
    one specific held item rather than the character as a whole (e.g.
    "verleihe der geführten Waffe einen Verbesserungsbonus"). Deliberately a
    `BaseItem` id, not the owning `CharacterGear` row's own id: every other
    gear-addressing endpoint (`PATCH/DELETE .../gear/{item_id}`, the
    `hauptwaffe`/`nebenwaffe` slot endpoints) already keys off `item_id`
    (unique per character, `CharacterGear.__table_args__`), and
    `CharacterGear.id` itself is never exposed over the wire (`sheet.py`'s
    `_build_gear` docstring) — reusing that same key here means a caller can
    supply exactly the id it already has, and `sheet.py` resolves the
    target by matching a gear row's `item_id`, the same way the slot
    endpoints do. `None` for every effect that doesn't target a specific
    item (the overwhelming majority).

    `options` (2026-10-29, Tieraspekt) are the picks of an ability whose
    effect is "pick N of these options" (`BaseClassAbilityEffectOption`) —
    empty for every other effect.

    `creature_id`/`form_spell_id` (2026-11-28, roadmap slice 13) make the
    row a *form* (Gestalt): the creature taken and the form spell whose
    rules apply (Bestiengestalt II, …). Both set or both `None`. The row's
    own `source_id` stays the source — Tiergestalt or the cast spell — so a
    handler that only applies to Tiergestalt (Kraftvolle Tiergestalt, the
    Druide's favored-class bonus) can check it (`rules/forms.py`).

    `source_type="custom"` (2026-12-28) is a poison/disease the player typed
    in for this one character: no catalog row, `source_id` is a random id no
    handler knows, and the `custom_*`/`save_*`/`damage_*` columns describe it
    (`None` for every other source). `damage_dice` is a plain number ("1",
    applied automatically on a failed save) or a dice text ("1W3", rolled at
    the table and sent with the save result; the server never rolls).
    `saves_remaining` counts down with every save, whatever its outcome, and
    ends the effect at 0; `None` means no cap."""

    __tablename__ = "character_effects"
    __table_args__ = (occurrence_link("character_effects"),)

    character_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("characters.id"))
    source_type: Mapped[str] = mapped_column(String(32))
    source_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    target_item_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("base_items.id"), nullable=True
    )

    incubation_remaining: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_remaining: Mapped[int | None] = mapped_column(Integer, nullable=True)

    frequency_rounds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    next_check_in: Mapped[int | None] = mapped_column(Integer, nullable=True)
    successes_current: Mapped[int] = mapped_column(Integer, default=0)
    successes_required: Mapped[int | None] = mapped_column(Integer, nullable=True)

    creature_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("base_creatures.id"), nullable=True
    )
    form_spell_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("base_spells.id"), nullable=True
    )

    custom_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # "poison"/"disease", same tags as `BaseCondition.type`.
    custom_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # "fort"/"reflex"/"will".
    save_type: Mapped[str | None] = mapped_column(String(8), nullable=True)
    save_dc: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # "ST"/"GE"/... and "damage"/"drain", as on `CharacterAbilityDamage`.
    damage_ability: Mapped[str | None] = mapped_column(String(2), nullable=True)
    damage_kind: Mapped[str | None] = mapped_column(String(16), nullable=True)
    damage_dice: Mapped[str | None] = mapped_column(String(16), nullable=True)
    saves_remaining: Mapped[int | None] = mapped_column(Integer, nullable=True)

    options: Mapped[list["CharacterEffectOption"]] = relationship(cascade="all, delete-orphan", lazy="selectin")
    creature: Mapped["BaseCreature | None"] = relationship(lazy="selectin")

    @property
    def option_ids(self) -> list[uuid.UUID]:
        return [option.option_ability_id for option in self.options]


class CharacterEffectOption(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """One picked option on a `CharacterEffect` (e.g. "Bär" on an active
    Tieraspekt) — a `BaseClassAbilityEffectOption.option_ability_id` of the
    effect's own source ability, checked at activation."""

    __tablename__ = "character_effect_options"
    __table_args__ = (UniqueConstraint("effect_id", "option_ability_id"),)

    effect_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("character_effects.id", ondelete="CASCADE")
    )
    option_ability_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_class_abilities.id"))

    option: Mapped["BaseClassAbility"] = relationship(lazy="selectin")


class CharacterAbilityUsage(Base, UUIDPrimaryKeyMixin, TimestampMixin, OccurrenceStateMixin):
    """Per-day resource consumption for a class/race ability whose total
    uses (or, for round-based resources like Kampfrausch, total rounds) per
    day is itself computed rather than fixed (`rules/daily_limits.py`'s
    `DAILY_LIMITS`) — the class/race-ability counterpart to
    `CharacterGear.uses_remaining_today` (that one's catalog-fixed
    `BaseItem.uses_per_day`; this one's data-driven per character/level via
    a handler, same composition-vs-computation split as everywhere else).

    One row per (character, ability) pair (`source_type`/`source_id`, same
    discriminated-reference convention as `CharacterEffect`) — `used_today`
    only ever counts *up*; the remaining amount for a given moment is always
    `DAILY_LIMITS[source_id](context) - used_today`, computed at read time,
    never stored. A missing row means 0 used (lazy-default, same convention
    `temporary_hit_points`/`uses_remaining_today` already use), so a rest
    clears usage by deleting rows outright rather than zeroing them.

    Consumption model (rounds vs discrete uses) is up to whichever endpoint
    increments a given ability's row — Kampfrausch's rounds accrue once per
    round ticked while its `CharacterEffect` is active (`advance_time`); a
    future discrete N/day ability (Channel Energy, Smite Evil, ...) would
    instead increment by 1 at activation time, reusing this same table."""

    __tablename__ = "character_ability_usages"
    __table_args__ = (
        unique_per_played("source_type", "source_id", name="uq_character_ability_usage"),
        occurrence_link("character_ability_usages"),
    )

    character_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("characters.id"))
    source_type: Mapped[str] = mapped_column(String(32))
    source_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    used_today: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
