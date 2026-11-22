"""Language catalog (roadmap slice 12) — pure composition data: which
languages exist, which a race speaks or may pick, and which racial traits or
class abilities add, offer or take away a language. How many languages a
character may pick, and from which pool, is computed in `rules/languages.py`
(not stored); only the *chosen* languages end up on the character.

`kind` on the link tables is one of:
- `standard` — spoken automatically (race start languages, Druidisch).
- `bonus_option` — may be picked with a bonus-language slot.
- `removes` (racial traits only) — the trait takes a standard language away
  (Spross der Menschheit: Celestisch; Bestialisch: all of the Ork's).
"""

import uuid

from sqlalchemy import Boolean, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, TimestampMixin, UUIDPrimaryKeyMixin

LANGUAGE_KINDS = ("standard", "bonus_option", "removes")


class BaseLanguage(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """One language (Gemeinsprache, Elfisch, ...). `is_secret` languages
    (Druidisch) are never part of an "any language" pool; they only come from
    an explicit grant. Extendable from the admin page (slice 11 registry)."""

    __tablename__ = "base_languages"

    name: Mapped[str] = mapped_column(String(255), unique=True)
    is_secret: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str | None] = mapped_column(String(255), nullable=True)


class BaseRaceLanguage(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A race's start language (`standard`) or bonus-language option
    (`bonus_option`). Races that may pick any non-secret language (Mensch)
    carry `BaseRace.any_bonus_language` instead of one row per language."""

    __tablename__ = "base_race_languages"
    __table_args__ = (UniqueConstraint("race_id", "language_id"),)

    race_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_races.id"))
    language_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_languages.id"))
    kind: Mapped[str] = mapped_column(String(16))


class BaseRaceAbilityLanguage(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Language effect of a racial trait (usually an alternate one), applied
    only when the character has that trait: Wasserverbundenheit offers Aqual,
    Spross der Menschheit removes Celestisch."""

    __tablename__ = "base_race_ability_languages"
    __table_args__ = (UniqueConstraint("ability_id", "language_id"),)

    ability_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_race_abilities.id"))
    language_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_languages.id"))
    kind: Mapped[str] = mapped_column(String(16))


class BaseClassAbilityLanguage(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Language granted (`standard`) or offered (`bonus_option`) by a class
    ability — keyed by the ability id, so it applies at whatever level the
    class grants that ability (Druide "Bonussprachen": Druidisch + Sylvanisch;
    Kleriker: Abyssisch/Celestisch/Infernalisch)."""

    __tablename__ = "base_class_ability_languages"
    __table_args__ = (UniqueConstraint("ability_id", "language_id"),)

    ability_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_class_abilities.id"))
    language_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("base_languages.id"))
    kind: Mapped[str] = mapped_column(String(16))
