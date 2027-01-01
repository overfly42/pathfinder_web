import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from .character import Character, CharacterAbilityDamage, CharacterGear, CharacterWand
from .effect import CharacterAbilityUsage, CharacterEffect
from .spell import CharacterSpellPreparation, CharacterSpellSlotUsage


class Campaign(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A group's campaign (roadmap slice 14). Never holds a player character's
    state: hit points, effects etc. stay on the character itself."""

    __tablename__ = "campaigns"

    name: Mapped[str] = mapped_column(String(255))

    memberships: Mapped[list["CampaignCharacter"]] = relationship(
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="CampaignCharacter.started_at, CampaignCharacter.id",
    )
    encounters: Mapped[list["Encounter"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by="Encounter.created_at, Encounter.id"
    )


def _state_check(name: str) -> CheckConstraint:
    return CheckConstraint("state IN ('prepared', 'active', 'done')", name=name)


class Encounter(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A fight the game master prepares: a name, a state and its opponents
    (`CampaignCharacter.encounter_id`). At most one per campaign is active."""

    __tablename__ = "encounters"
    __table_args__ = (
        Index("ix_encounters_campaign_id", "campaign_id"),
        Index("uq_encounter_active", "campaign_id", unique=True, postgresql_where=text("state = 'active'")),
        _state_check("ck_encounter_state"),
    )

    campaign_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("campaigns.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(255))
    state: Mapped[str] = mapped_column(String(16), default="prepared", server_default="prepared")
    # 0 = the fight hasn't begun.
    round: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    combatants: Mapped[list["EncounterCombatant"]] = relationship(cascade="all, delete-orphan", passive_deletes=True)


class EncounterCombatant(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """One row of the turn order (`app/combat.py`): a player character's
    membership or an opponent's occurrence. Exists only while the fight runs."""

    __tablename__ = "encounter_combatants"
    __table_args__ = (
        Index("ix_encounter_combatants_encounter_id", "encounter_id"),
        UniqueConstraint("campaign_character_id", name="uq_encounter_combatant"),
    )

    encounter_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("encounters.id", ondelete="CASCADE"))
    campaign_character_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("campaign_characters.id", ondelete="CASCADE")
    )
    initiative: Mapped[int] = mapped_column(Integer)
    # When joining; decides ties.
    initiative_bonus: Mapped[int] = mapped_column(Integer)
    # The turn order, which can be changed by hand.
    position: Mapped[int] = mapped_column(Integer)
    is_current: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    link: Mapped["CampaignCharacter"] = relationship()


def _state_rows(**options: str) -> Any:
    """One collection of an occurrence's own rows. Shares the `character_id`
    column with the collection of the same name on `Character`."""
    return relationship(cascade="all, delete-orphan", passive_deletes=True, **options)


class CampaignCharacter(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A character's link to a campaign, in one of two kinds:

    `name` `None`: one period a player character takes part. `ended_at`
    `None` = taking part now, at most once per character (the partial unique
    index). Ended rows stay as history; rejoining adds a new row. The state
    columns and collections below stay unused.

    `name` set: one occurrence of an NPC or monster ("Goblin 2"), any number
    per character. It has its own hit points, gear, effects etc.; everything
    else comes from the character (`app/occurrences.py`)."""

    __tablename__ = "campaign_characters"
    __table_args__ = (
        Index("ix_campaign_characters_campaign_id", "campaign_id"),
        Index(
            "uq_campaign_character_open",
            "character_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL AND name IS NULL"),
        ),
        # Target of the state tables' `occurrence_link`.
        UniqueConstraint("id", "character_id", name="uq_campaign_character_id_character"),
        _state_check("ck_campaign_character_state"),
    )

    campaign_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("campaigns.id", ondelete="CASCADE"))
    character_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("characters.id", ondelete="CASCADE"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    damage_taken: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    temporary_hit_points: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    # Of an occurrence only: how far its fight is, and which one it belongs to.
    state: Mapped[str] = mapped_column(String(16), default="prepared", server_default="prepared")
    encounter_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("encounters.id", ondelete="SET NULL"), nullable=True
    )

    character: Mapped[Character] = relationship()
    gear: Mapped[list[CharacterGear]] = _state_rows(overlaps="gear")
    wands: Mapped[list[CharacterWand]] = _state_rows(overlaps="wands", order_by="CharacterWand.created_at")
    effects: Mapped[list[CharacterEffect]] = _state_rows(overlaps="effects")
    ability_usages: Mapped[list[CharacterAbilityUsage]] = _state_rows(overlaps="ability_usages")
    ability_damage: Mapped[list[CharacterAbilityDamage]] = _state_rows(overlaps="ability_damage")
    spell_preparations: Mapped[list[CharacterSpellPreparation]] = _state_rows(overlaps="spell_preparations")
    spell_slot_usages: Mapped[list[CharacterSpellSlotUsage]] = _state_rows(overlaps="spell_slot_usages")

    @property
    def is_occurrence(self) -> bool:
        return self.name is not None
