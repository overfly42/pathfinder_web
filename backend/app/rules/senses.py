"""Senses — Dunkelsicht, Dämmersicht, Geruchssinn — as `Modifier`s on their
own `ModifierTarget`s, the same shape as the non-land movement modes in
`rules/speed.py`: composition (which race/companion species grants which
sense) is the existing `BaseRaceAbility` catalog plus its grants; only the
range lives here, keyed by the catalog row's id.

Stacking reuses `stack()`: every grant is typed `SENSE_TYPE`, so two
sources of the same sense don't add up — the longest range counts
(Halb-Ork's Gesteigerte Dunkelsicht 27 m beats his base Dunkelsicht 18 m).
A later "Reichweite steigt um X m, falls bereits vorhanden" source
(Barbar's Kampfrauschkraft, Hexenmeister's Blutlinie) is an untyped
`Modifier` and adds on top.

Companion species share the same catalog rows (`base_companion_species_
stage_abilities.json`), and `sheet.py` folds a companion's species
abilities into its `race_ability_ids` — so the handlers below cover
Parzival's and Horus' Dämmersicht/Geruchssinn without companion-specific
code. Blindgespür isn't registered: its range differs per species and the
catalog row doesn't carry one."""

import functools
from collections.abc import Callable
from uuid import UUID

from .context import CharacterContext
from .modifiers import Modifier, ModifierTarget

SENSE_TYPE = "sense"

DUNKELSICHT = UUID("6670c6fd-ac89-468b-8072-3f6c68d43a35")
# Halb-Ork alternate trait, replaces Orkische Wildheit: 27 m instead of 18 m.
GESTEIGERTE_DUNKELSICHT = UUID("f845ca2e-acfb-4d0f-801a-091797ab961d")
# Elf alternate trait, replaces Dämmersicht — Dunkelsicht with light sensitivity.
DUNKELSICHT_LICHTEMPFINDLICH = UUID("cc97eb90-08c0-4bda-8d99-11a64ab312f9")
DAEMMERSICHT = UUID("753a04ab-cabf-4bcc-9377-f5da1d737ac5")
# Katzenvolk alternate trait, replaces Dämmersicht.
GERUCHSSINN_VOLK = UUID("d486df96-c9df-46ab-a583-403dc832f576")
# The companion species' special ability.
GERUCHSSINN = UUID("f5a4bb9b-3c0f-50e5-984d-10e627305523")

# Display order and labels on the sheet.
SENSE_LABELS: dict[ModifierTarget, str] = {
    ModifierTarget.DARKVISION: "Dunkelsicht",
    ModifierTarget.LOW_LIGHT_VISION: "Dämmersicht",
    ModifierTarget.SCENT: "Geruchssinn",
}
SENSE_TARGETS: frozenset[ModifierTarget] = frozenset(SENSE_LABELS)


def _sense(
    target: ModifierTarget, range_m: int, detail: str | None, source: str, context: CharacterContext
) -> list[Modifier]:
    del context
    return [Modifier(source=source, type=SENSE_TYPE, value=range_m, target=target, detail=detail)]


def _sense_handler(
    target: ModifierTarget, source: str, range_m: int = 0, detail: str | None = None
) -> Callable[[CharacterContext], list[Modifier]]:
    return functools.partial(_sense, target, range_m, detail, source)


# This module's own slice of `rules/handlers.py`'s merged `HANDLERS`.
HANDLERS: dict[UUID, Callable[[CharacterContext], list[Modifier]]] = {
    DUNKELSICHT: _sense_handler(ModifierTarget.DARKVISION, "Dunkelsicht", 18),
    GESTEIGERTE_DUNKELSICHT: _sense_handler(ModifierTarget.DARKVISION, "Gesteigerte Dunkelsicht", 27),
    DUNKELSICHT_LICHTEMPFINDLICH: _sense_handler(
        ModifierTarget.DARKVISION, "Dunkelsicht", 18, "lichtempfindlich"
    ),
    DAEMMERSICHT: _sense_handler(ModifierTarget.LOW_LIGHT_VISION, "Dämmersicht"),
    GERUCHSSINN_VOLK: _sense_handler(ModifierTarget.SCENT, "Geruchssinn"),
    GERUCHSSINN: _sense_handler(ModifierTarget.SCENT, "Geruchssinn"),
}
