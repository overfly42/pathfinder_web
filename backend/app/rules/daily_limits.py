"""Per-day resource consumption for class/race abilities whose daily
allowance is itself computed rather than a fixed catalog number (contrast
`BaseItem.uses_per_day`/`CharacterGear.uses_remaining_today`, which cover
the fixed-number item case already). Composition-vs-computation split
(CLAUDE.md): *that* an ability is daily-limited, and how many per day, is a
handler function keyed by the ability's own id (`DAILY_LIMITS`, merged the
same three-tier way `HANDLERS` is — class file -> `rules/classes/__init__.py`
-> `rules/handlers.py`); *tracking consumption* is the one generic
`CharacterAbilityUsage` row this module reads/writes.

First (and so far only) entry: Kampfrausch's rounds/day
(`rules/classes/barbarian.py`), consumed a round at a time while its
`CharacterEffect` stays active (`routers/characters.py`'s `advance_time`).
A future discrete N/day ability (Channel Energy, Smite Evil, ...) would call
`record_usage` with `amount=1` at activation time instead — same table, same
functions, no schema change.

`POOL_SOURCE_ID` (`rules/handlers.py`) is the one wrinkle on top of that:
several abilities can draw down the *same* pool under different ability ids
(Kampfmagus's Arkaner Vorrat, e.g., is also spent by "Heldentat" and
"Opportune Parade und Riposte", not just its own headline "Waffe
verbessern" action — `rules/classes/kampfmagus.py`'s own docstring). Each
consumer id still needs its own `DAILY_LIMITS` entry (so `remaining_today`/
`record_usage` know it's daily-limited at all, and what the pool's size is),
but the `CharacterAbilityUsage` row they read/write is looked up under the
*pool's* id, not the consumer's own — `POOL_SOURCE_ID.get(source_id,
source_id)` below, defaulting to the consumer's own id when it isn't
sharing a pool with anything else, which is every entry before Arkaner
Vorrat's."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Character, CharacterAbilityUsage
from .context import CharacterContext


def _get_usage(
    db: Session, character: Character, source_id: UUID, source_type: str
) -> CharacterAbilityUsage | None:
    return db.scalar(
        select(CharacterAbilityUsage).where(
            CharacterAbilityUsage.character_id == character.id,
            CharacterAbilityUsage.campaign_character_id == character.occurrence_id,
            CharacterAbilityUsage.source_type == source_type,
            CharacterAbilityUsage.source_id == source_id,
        )
    )


def remaining_today(
    db: Session,
    character: Character,
    context: CharacterContext,
    source_id: UUID,
    source_type: str = "class_ability",
) -> int | None:
    """`None` if `source_id` isn't a daily-limited ability at all; otherwise
    this day's remaining allowance, which may be `<= 0` once exhausted.

    `source_type` defaults to `"class_ability"` (every caller before
    Betäubender Schlag, 2026-09-27, was one) — a feat with its own
    `DAILY_LIMITS`/`SAVE_DC_HANDLERS` entry (`rules/feats.py`) passes
    `source_type="feat"` instead, matching `CharacterEffect.source_type`'s
    existing "feat" vs "class_ability" discriminator."""
    # Deferred import: `rules/handlers.py` merges every family's registries
    # (including this one's `DAILY_LIMITS`), and `models/character.py`
    # imports `rules/handlers.py` at module level — a module-level import
    # here would be circular (same reasoning `rules/speed.py`'s
    # `class_speed_bonus` documents for its own merged-`HANDLERS` import).
    from .handlers import DAILY_LIMITS, POOL_SOURCE_ID

    handler = DAILY_LIMITS.get(source_id)
    if handler is None:
        return None
    pool_id = POOL_SOURCE_ID.get(source_id, source_id)
    usage = _get_usage(db, character, pool_id, source_type)
    used = usage.used_today if usage is not None else 0
    return handler(context) - used


def record_usage(
    db: Session,
    character: Character,
    source_id: UUID,
    amount: int,
    context: CharacterContext,
    source_type: str = "class_ability",
) -> int | None:
    """`None` if `source_id` isn't a daily-limited ability at all (same
    sentinel convention as `remaining_today`, so callers can tell "not
    applicable" apart from "exhausted"); otherwise adds `amount` to its
    usage today (get-or-create the row) and returns the new remaining
    allowance (may go negative — callers decide what that means, e.g.
    `advance_time` ending the effect once it's `<= 0`). `source_type` — see
    `remaining_today`'s own docstring."""
    from .handlers import DAILY_LIMITS, POOL_SOURCE_ID

    handler = DAILY_LIMITS.get(source_id)
    if handler is None:
        return None
    pool_id = POOL_SOURCE_ID.get(source_id, source_id)
    usage = _get_usage(db, character, pool_id, source_type)
    if usage is None:
        usage = CharacterAbilityUsage(
            character_id=character.id,
            campaign_character_id=character.occurrence_id,
            source_type=source_type,
            source_id=pool_id,
            used_today=0,
        )
        db.add(usage)
    usage.used_today += amount
    return handler(context) - usage.used_today


def reset_all(db: Session, character: Character) -> None:
    """Full rest: every tracked daily use resets (`CharacterGear.rest`'s
    counterpart for class/race abilities)."""
    for usage in character.ability_usages:
        db.delete(usage)


def reset_spell_preparations(db: Session, character: Character) -> None:
    """Full rest/day-tick: every `CharacterSpellPreparation` row is deleted
    outright, not zeroed — `requirements_v2.md` §2.2 is explicit that both
    "verbraucht" and "vorbereitet" spells reset together, so a new day means
    re-preparing from scratch, not keeping yesterday's selection with a
    refreshed use count. Same lazy-default convention as `reset_all`: a
    missing row means nothing prepared.

    Also wipes every `CharacterSpellSlotUsage` row (the spontaneous-caster
    counterpart — Barde/Hexenmeister/Mystiker have no preparations to reset,
    only a per-grade slot pool) for the same reason and by the same
    delete-not-zero convention; one function since both are "this
    character's spellcasting resets for the day," not two separate
    concerns callers need to remember to invoke together."""
    for preparation in character.spell_preparations:
        db.delete(preparation)
    for usage in character.spell_slot_usages:
        db.delete(usage)
