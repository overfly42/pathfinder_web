"""Kleriker (Cleric) domains and subdomains (`scripts/import_kleriker.py`,
`scripts/import_kleriker_unterdomaenen.py`). The same domain/subdomain
ability rows are granted by the Druide's Naturdomäne and the Göttlicher
Jäger's Domäne too, so whatever is computed here applies to all three.

- Unterdomäne der Federn: Fliegen as a class skill (`CLASS_SKILL_GRANTS` on
  its "Verliehene Fähigkeiten" row); the +1 manoeuvrability step for flight
  spells stays text (partial note).
- Domäne der Reisen: +3 m land speed (`HANDLERS` on its "Verliehene
  Fähigkeiten" row). Its subdomains (Erforschung, Handel) grant the same
  row, so they get it too. Untyped, like Schnelle Bewegung
  (`rules/speed.py`'s `fast_movement`): the PRD names no bonus type.
- Unterdomäne der Erforschung: Röntgenblick is an activatable effect (one
  use per activation, `POOL_COST_AT_ACTIVATION`; WE mod + 3 uses a day,
  `DAILY_LIMITS`) whose 10-minute viewing time `advance_time` counts down
  (`default_duration_rounds: 100` in `base_class_abilities.json`). The
  maximum surface thickness scales with the effective cleric level
  (`domain_cleric_level`) and is the feature's summary."""

from collections.abc import Callable
from uuid import UUID

from ..context import CharacterContext
from ..modifiers import Modifier, ModifierTarget
from ..progression import ability_mod
from ..skill_ids import FLIEGEN_SKILL_ID
from .druide import DRUIDE_ROOT_CLASS_ID, JAEGER_ROOT_CLASS_ID

KLERIKER_ROOT_CLASS_ID = UUID("1e6e60de-d72f-4910-b19d-55ca11e14190")

FEDERN_VERLIEHENE_FAEHIGKEITEN_ID = UUID("97073a45-991b-54a4-a598-b0f45fe4caec")
REISEN_VERLIEHENE_FAEHIGKEITEN_ID = UUID("14309059-14f1-5375-921d-8e25f147f256")


def _reisen_speed(context: CharacterContext) -> list[Modifier]:
    del context
    return [Modifier(source="Domäne der Reisen", type="untyped", value=3, target=ModifierTarget.SPEED)]


def domain_cleric_level(context: CharacterContext, ability_id: UUID) -> int:
    """The effective cleric level for a domain ability ("Stufe als
    Kleriker"), decided by the class that granted it
    (`context.granting_root_ids_by_ability`): the Kleriker's own level, the
    Druide's level for his Naturdomäne, the Jäger's level −2 for the
    Göttlicher Jäger ("Seine effektive Klerikerstufe hinsichtlich dieser
    Domäne entspricht seiner Jägerstufe -2, um zu bestimmen, [...] welche
    Effekte diese besitzen"). The highest counts when two classes grant it:
    the same domain from two classes is one ability, not two."""
    granting = context.granting_root_ids_by_ability.get(ability_id, frozenset())
    levels = context.level_counts_by_root_id
    candidates = [
        levels.get(KLERIKER_ROOT_CLASS_ID, 0) if KLERIKER_ROOT_CLASS_ID in granting else 0,
        levels.get(DRUIDE_ROOT_CLASS_ID, 0) if DRUIDE_ROOT_CLASS_ID in granting else 0,
        levels.get(JAEGER_ROOT_CLASS_ID, 0) - 2 if JAEGER_ROOT_CLASS_ID in granting else 0,
    ]
    return max(0, *candidates)


# Unterdomäne der Erforschung's Röntgenblick, replacing Flinkfuß: "Hierzu
# musst du die Oberfläche mindestens 1 Minute lang berühren. Anschließend
# kannst du bis zu 10 Minuten hindurchsehen [...] nicht dicker als 18
# Zentimeter plus 3 Zentimeter für jeweils eine deiner Stufen als Kleriker
# [...] täglich in Höhe deines WE-Modifikators +3 einsetzen." The effect's
# duration is the 10 minutes of looking through; the minute of touching
# comes before activating it.
ROENTGENBLICK_ID = UUID("324d26c9-d81c-579e-9f64-070cc6a12607")


def _roentgenblick_uses_per_day(context: CharacterContext) -> int:
    return max(0, ability_mod(context.ability_scores.get("WE", 10)) + 3)


def _roentgenblick_summary(context: CharacterContext) -> str:
    thickness = 18 + 3 * domain_cleric_level(context, ROENTGENBLICK_ID)
    return (
        f"Durch Oberflächen bis {thickness} cm Dicke sehen (wie Hellsehen): 1 Minute berühren, "
        "dann bis zu 10 Minuten hindurchsehen, Kontakt halten, keine anderen Aktionen"
    )


DAILY_LIMITS: dict[UUID, Callable[[CharacterContext], int]] = {
    ROENTGENBLICK_ID: _roentgenblick_uses_per_day,
}
POOL_COST_AT_ACTIVATION: dict[UUID, int] = {
    ROENTGENBLICK_ID: 1,
}
DAILY_LIMIT_UNIT_LABEL: dict[UUID, str] = {
    ROENTGENBLICK_ID: "Anwendungen",
}
FEATURE_SUMMARY_HANDLERS: dict[UUID, Callable[[CharacterContext], str]] = {
    ROENTGENBLICK_ID: _roentgenblick_summary,
}

HANDLERS: dict[UUID, Callable[[CharacterContext], list[Modifier]]] = {
    REISEN_VERLIEHENE_FAEHIGKEITEN_ID: _reisen_speed,
}

CLASS_SKILL_GRANTS: dict[UUID, frozenset[UUID]] = {
    FEDERN_VERLIEHENE_FAEHIGKEITEN_ID: frozenset({FLIEGEN_SKILL_ID}),
}
PARTIAL_EFFECT_NOTES: dict[UUID, str] = {
    FEDERN_VERLIEHENE_FAEHIGKEITEN_ID: "Manövrierfähigkeit beim Fliegen durch Zauber (+1 Stufe) nicht berechnet",
}
