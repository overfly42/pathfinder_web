"""Creature catalog and form-spell table (roadmap slice 13) — pure
composition data for Tiergestalt and the cast polymorph spells.

- `base_creatures` are concrete, importable creatures (Grizzlybär, Leopard,
  …; `scripts/import_creatures.py` reads them off the PRD Monsterhandbuch
  pages). No free-form assembly (decided 2026-11-13). A form is always the
  creature at its own size, so its natural attacks carry the creature's own
  dice — no per-size dice.
- `base_form_spell_sizes` / `base_form_spell_transfers` say, per form spell
  (Bestiengestalt I–III so far), which creature types and sizes it allows,
  with which ability modifiers and natural armor, and which of a creature's
  movement modes and abilities it passes on, up to which range. The spell
  sets the cap and the fly maneuverability, not the creature.

What a form actually does is computed from creature × spell row
(`rules/forms.py`), never stored per form. Tiergestalt reuses the same
spell rows: it "works like Bestiengestalt I except …", so only its
unlocking, cost and duration differ (decided 2026-11-28).
"""

import uuid

from sqlalchemy import JSON, CheckConstraint, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, TimestampMixin, UUIDPrimaryKeyMixin

# Movement-mode keys, the same as `BaseCompanionSpeciesStage.speeds`.
SPEED_MODES = ("land", "climb", "fly", "swim", "burrow")


class BaseCreature(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """One creature as printed in its statblock.

    - `creature_type`: "Tier", "Magische Bestie", … (the statblock's type
      line, subtypes like "(Aquatisch)" dropped).
    - `speeds`: `{"land": 12, "swim": 18, …}` in meters; a creature without a
      land speed (Hai) has no `land` key.
    - `natural_attacks`: `[{name, count, dice, damage_type, secondary, note,
      alternative}]`, the same shape as `BaseCompanionSpeciesStage`; `dice`
      is `None` for an attack that only carries a rider (Oktopus: "Tentakel
      (Ergreifen)").
    - `ability_scores` and `natural_armor` are the creature's own — a form
      spell doesn't use them (it grants its own bonuses), kept for display
      and for later uses of the catalog (summoning, a GM view)."""

    __tablename__ = "base_creatures"

    name: Mapped[str] = mapped_column(String(255), unique=True)
    creature_type: Mapped[str] = mapped_column(String(64))
    size: Mapped[str] = mapped_column(String(32))
    speeds: Mapped[dict] = mapped_column(JSON)
    fly_maneuverability: Mapped[str | None] = mapped_column(String(32), nullable=True)
    natural_attacks: Mapped[list] = mapped_column(JSON)
    natural_armor: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    ability_scores: Mapped[dict] = mapped_column(JSON)
    source: Mapped[str] = mapped_column(String(255))
    prd_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # Set for a creature that can be played as a monster: a `Character` of
    # this race gets its size, movement, natural attacks, natural armor and
    # abilities from here (`app/creatures.py`).
    race_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("base_races.id"), nullable=True, unique=True
    )
    # The good saves of its racial hit dice (`["fort", "ref"]`) where they
    # differ from its creature type's; `None` = as its type.
    good_saves: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)

    abilities: Mapped[list["BaseCreatureAbility"]] = relationship(lazy="selectin", cascade="all, delete-orphan")


class BaseCreatureAbility(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A special ability or sense of a creature — a `BaseRaceAbility` row,
    the catalog the companion species already use (Dämmersicht, Geruchssinn,
    Anspringen, Ergreifen, …). `range_m` for ranged senses/movement
    abilities (Blindgespür 9 m, Wasserstoß 60 m), `detail` for the
    statblock's own parameters (Gift: SG, frequency, effect)."""

    __tablename__ = "base_creature_abilities"
    __table_args__ = (UniqueConstraint("creature_id", "ability_id", name="uq_creature_ability"),)

    creature_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("base_creatures.id", ondelete="CASCADE")
    )
    ability_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_race_abilities.id"))
    range_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)


class BaseFormSpellSize(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """One creature type × size a form spell allows. `ability_modifiers`
    (`{"ST": 4, "GE": -2}`): positive values are *size* bonuses (the PRD's
    "Größenbonus"), negative ones untyped penalties (its "Malus")."""

    __tablename__ = "base_form_spell_sizes"
    __table_args__ = (
        UniqueConstraint("spell_id", "creature_type", "size", name="uq_form_spell_size"),
    )

    spell_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_spells.id"))
    creature_type: Mapped[str] = mapped_column(String(64))
    size: Mapped[str] = mapped_column(String(32))
    ability_modifiers: Mapped[dict] = mapped_column(JSON)
    natural_armor: Mapped[int] = mapped_column(Integer)


class BaseFormSpellTransfer(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """One movement mode or ability a form spell passes on *if the creature
    has it* — exactly one of `speed_mode` / `ability_id` is set.
    `max_range_m` caps it (Bestiengestalt I: Klettern 9 m, Dunkelsicht 18 m);
    `None` means the spell names no cap — the creature's own range applies
    (Wasserstoß 60 m), or the ability has none (Dämmersicht, Anspringen). `fly_maneuverability`
    only on a `fly` row: the spell's, not the creature's. Each spell lists
    its full set (II repeats I's rows with higher caps) — no inheritance to
    resolve at read time."""

    __tablename__ = "base_form_spell_transfers"
    __table_args__ = (
        CheckConstraint("(speed_mode IS NULL) <> (ability_id IS NULL)", name="ck_form_transfer_one_kind"),
        UniqueConstraint("spell_id", "speed_mode", "ability_id", name="uq_form_spell_transfer"),
    )

    spell_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_spells.id"))
    speed_mode: Mapped[str | None] = mapped_column(String(16), nullable=True)
    ability_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("base_race_abilities.id"), nullable=True
    )
    max_range_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    fly_maneuverability: Mapped[str | None] = mapped_column(String(32), nullable=True)
