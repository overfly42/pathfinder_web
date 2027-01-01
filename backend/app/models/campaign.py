import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from .character import Character


class Campaign(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A group's campaign (roadmap slice 14). Never holds character state:
    hit points, effects etc. stay on the character itself."""

    __tablename__ = "campaigns"

    name: Mapped[str] = mapped_column(String(255))

    memberships: Mapped[list["CampaignCharacter"]] = relationship(
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="CampaignCharacter.started_at, CampaignCharacter.id",
    )


class CampaignCharacter(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """One period a player character takes part in a campaign. `ended_at`
    `None` = taking part now, at most once per character (the partial unique
    index). Ended rows stay as history; rejoining adds a new row."""

    __tablename__ = "campaign_characters"
    __table_args__ = (
        Index("ix_campaign_characters_campaign_id", "campaign_id"),
        Index("uq_campaign_character_open", "character_id", unique=True, postgresql_where=text("ended_at IS NULL")),
    )

    campaign_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("campaigns.id", ondelete="CASCADE"))
    character_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("characters.id", ondelete="CASCADE"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    character: Mapped[Character] = relationship()
