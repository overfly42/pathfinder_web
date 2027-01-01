"""The printed stat block of an imported monster (roadmap slice 14 step 5)."""

import uuid

from sqlalchemy import JSON, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class CharacterStatBlock(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """What the book says about a monster: the parts its sheet has no place
    for, the text as printed, and the values to check the sheet against.

    - `special_abilities`: `[{"name", "text"}]`, shown as text.
    - `printed`: `[{"key", "label", "value"}]` in book order, the values
      `app/stat_blocks.py` compares with the calculated sheet.
    - `corrections`: `{key: delta}` the game master accepted, for the keys
      `CORRECTION_TARGETS` can change. Kept by a re-import."""

    __tablename__ = "character_stat_blocks"

    character_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("characters.id", ondelete="CASCADE"), unique=True
    )
    challenge_rating: Mapped[str] = mapped_column(String(8))
    experience: Mapped[int] = mapped_column(Integer)
    environment: Mapped[str | None] = mapped_column(Text, nullable=True)
    organization: Mapped[str | None] = mapped_column(Text, nullable=True)
    treasure: Mapped[str | None] = mapped_column(Text, nullable=True)
    special_abilities: Mapped[list] = mapped_column(JSON)
    printed: Mapped[list] = mapped_column(JSON)
    corrections: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    text: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(255))
    prd_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
