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
  (`rules/speed.py`'s `fast_movement`): the PRD names no bonus type."""

from collections.abc import Callable
from uuid import UUID

from ..context import CharacterContext
from ..modifiers import Modifier, ModifierTarget
from ..skill_ids import FLIEGEN_SKILL_ID

FEDERN_VERLIEHENE_FAEHIGKEITEN_ID = UUID("97073a45-991b-54a4-a598-b0f45fe4caec")
REISEN_VERLIEHENE_FAEHIGKEITEN_ID = UUID("14309059-14f1-5375-921d-8e25f147f256")


def _reisen_speed(context: CharacterContext) -> list[Modifier]:
    del context
    return [Modifier(source="Domäne der Reisen", type="untyped", value=3, target=ModifierTarget.SPEED)]


HANDLERS: dict[UUID, Callable[[CharacterContext], list[Modifier]]] = {
    REISEN_VERLIEHENE_FAEHIGKEITEN_ID: _reisen_speed,
}

CLASS_SKILL_GRANTS: dict[UUID, frozenset[UUID]] = {
    FEDERN_VERLIEHENE_FAEHIGKEITEN_ID: frozenset({FLIEGEN_SKILL_ID}),
}
PARTIAL_EFFECT_NOTES: dict[UUID, str] = {
    FEDERN_VERLIEHENE_FAEHIGKEITEN_ID: "Manövrierfähigkeit beim Fliegen durch Zauber (+1 Stufe) nicht berechnet",
}
