import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKeyConstraint, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class UUIDPrimaryKeyMixin:
    """UUID primary key, per the `readme.md` ER diagram convention. Mix into every table."""

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


class TimestampMixin:
    """`created_at`/`updated_at` for tables whose rows are mutated after creation."""

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class OccurrenceStateMixin:
    """For tables holding what changes in play (gear, effects, usages, ...).
    `campaign_character_id` `None` = the character's own row; set = the row
    belongs to one occurrence of an NPC or monster (`CampaignCharacter`), and
    `Character`'s collections leave it out. Needs `occurrence_link` in the
    table's `__table_args__`."""

    campaign_character_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)


def occurrence_link(table: str) -> ForeignKeyConstraint:
    """Includes `character_id`, so a row can't belong to one character and
    another character's occurrence."""
    return ForeignKeyConstraint(
        ["campaign_character_id", "character_id"],
        ["campaign_characters.id", "campaign_characters.character_id"],
        name=f"fk_{table}_occurrence",
        ondelete="CASCADE",
    )


def unique_per_played(*columns: str, name: str) -> UniqueConstraint:
    """Unique per character and, separately, per occurrence."""
    return UniqueConstraint(
        "character_id", "campaign_character_id", *columns, name=name, postgresql_nulls_not_distinct=True
    )
