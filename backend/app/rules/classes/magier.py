"""Magier (Wizard) arcane school powers (`scripts/import_magier_schulen.py`).

- Elementarmagieschule der Luft/des Wassers: Luft-/Wasserüberlegenheit's
  enhancement bonus on Fliegen/Schwimmen, +2 and +1 per 5 Magier levels
  (`HANDLERS`); Luftüberlegenheit's at-will Federfall/Schweben/Fliegen are
  activatable spells (`SPELL_LIKE_ABILITY_HANDLERS`) — not cantrips, they
  keep their own grade; the rest of each power (a swim speed,
  the natural 20 at 20th, ...) stays text (partial note).
- Blendender Blitz: uses per day (IN mod + 3, `DAILY_LIMITS`) and Reflex DC
  (`SAVE_DC_HANDLERS`) make it an action with a daily counter; its damage
  is the feature's summary (`FEATURE_SUMMARY_HANDLERS`). Rolling the save
  and the blindness stay with the player."""

from collections.abc import Callable
from uuid import UUID

from ..context import CharacterContext
from ..modifiers import Modifier, ModifierTarget
from ..progression import ability_mod
from ..skill_ids import FLIEGEN_SKILL_ID, SCHWIMMEN_SKILL_ID

MAGIER_ROOT_CLASS_ID = UUID("3533626c-bcc9-41c6-a16b-0313bd5ddb9c")

LUFTUEBERLEGENHEIT_ID = UUID("cfd6a618-493b-5881-b0e3-e0fff81cb671")
WASSERUEBERLEGENHEIT_ID = UUID("2be6366a-6cbd-59c6-82da-f13eae7b442e")
BLENDENDER_BLITZ_ID = UUID("87c53066-7ff5-5db9-9c9f-cdc7a9b4054b")

FEDERFALL_SPELL_ID = UUID("ed2225eb-27aa-54be-a65e-9b0c3d83802e")
SCHWEBEN_SPELL_ID = UUID("5ae72667-f5b7-5a7d-a70b-85fc130b6015")
FLIEGEN_SPELL_ID = UUID("9d9e5756-1788-5f98-9503-d64f83816611")


def magier_level(context: CharacterContext) -> int:
    return context.level_counts_by_root_id.get(MAGIER_ROOT_CLASS_ID, 0)


def _elemental_skill_bonus(source: str, skill_id: UUID) -> Callable[[CharacterContext], list[Modifier]]:
    """"+2 ... Dieser Bonus steigt für jeweils 5 Stufen als Magier um weitere +1"."""
    return lambda context: [
        Modifier(source=source, type="enhancement", value=2 + magier_level(context) // 5,
                 target=ModifierTarget.SKILL, target_id=str(skill_id))
    ]


HANDLERS: dict[UUID, Callable[[CharacterContext], list[Modifier]]] = {
    LUFTUEBERLEGENHEIT_ID: _elemental_skill_bonus("Luftüberlegenheit", FLIEGEN_SKILL_ID),
    WASSERUEBERLEGENHEIT_ID: _elemental_skill_bonus("Wasserüberlegenheit", SCHWIMMEN_SKILL_ID),
}


def _luftueberlegenheit_spells(context: CharacterContext) -> frozenset[UUID]:
    """"nach Belieben Federfall ... Ab der 5. Stufe ... beliebig oft Schweben
    ... Ab der 10. Stufe ... beliebig oft Fliegen" — Schweben and Fliegen
    self-only, which activating them on this character's own sheet already
    implies."""
    level = magier_level(context)
    return frozenset(
        {FEDERFALL_SPELL_ID}
        | ({SCHWEBEN_SPELL_ID} if level >= 5 else set())
        | ({FLIEGEN_SPELL_ID} if level >= 10 else set())
    )


SPELL_LIKE_ABILITY_HANDLERS: dict[UUID, Callable[[CharacterContext], frozenset[UUID]]] = {
    LUFTUEBERLEGENHEIT_ID: _luftueberlegenheit_spells,
}
PARTIAL_EFFECT_NOTES: dict[UUID, str] = {
    LUFTUEBERLEGENHEIT_ID: "Natürliche 20 ab der 20. Stufe nicht berechnet",
    WASSERUEBERLEGENHEIT_ID: (
        "Atem anhalten, Schwimmbewegungsrate ab der 10. Stufe und natürliche 20 ab der 20. Stufe nicht berechnet"
    ),
}


def _int_mod(context: CharacterContext) -> int:
    return ability_mod(context.ability_scores.get("IN", 10))


def _blendender_blitz_uses_per_day(context: CharacterContext) -> int:
    """"täglich in Höhe seines IN-Modifikators +3"."""
    return _int_mod(context) + 3


def _blendender_blitz_dc(context: CharacterContext) -> int:
    """"SG 10 + ½ Stufe als Magier + IN-Modifikator des Magiers"."""
    return 10 + magier_level(context) // 2 + _int_mod(context)


def _blendender_blitz_summary(context: CharacterContext) -> str:
    """"1W6 Punkte Elektrizitätsschaden + 1 Punkt für jeweils zwei Stufen als
    Magier und blendet sie zusätzlich für 1W4 Runden"."""
    bonus = magier_level(context) // 2
    damage = f"1W6+{bonus}" if bonus else "1W6"
    return f"{damage} Elektrizität im 1,5-m-Umkreis, geblendet 1W4 Runden (Reflex SG {_blendender_blitz_dc(context)})"


DAILY_LIMITS: dict[UUID, Callable[[CharacterContext], int]] = {
    BLENDENDER_BLITZ_ID: _blendender_blitz_uses_per_day,
}
SAVE_DC_HANDLERS: dict[UUID, Callable[[CharacterContext], int]] = {
    BLENDENDER_BLITZ_ID: _blendender_blitz_dc,
}
FEATURE_SUMMARY_HANDLERS: dict[UUID, Callable[[CharacterContext], str]] = {
    BLENDENDER_BLITZ_ID: _blendender_blitz_summary,
}
