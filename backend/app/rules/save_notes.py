"""Reminders on the sheet's saving throws — effects that change what a
save *does* rather than its bonus, so they can't be folded into the value.

Entrinnen / Verbessertes Entrinnen (Schurke, Mönch, Waldläufer,
Tiergefährte, Vertrauter — one catalog row per class, same rule): a
successful Reflex save against an effect allowing one for half damage
deals no damage; Verbessertes Entrinnen also halves the damage on a
failed save. Verbessertes Entrinnen includes Entrinnen, so a character
with both shows only the improved note."""

from collections.abc import Iterable
from uuid import UUID

ENTRINNEN_IDS: frozenset[UUID] = frozenset(
    UUID(i)
    for i in (
        "1835b892-c354-424a-9e97-d16b7bb27849",  # Waldläufer
        "f905bfbc-1715-45d7-bc35-1e3ddcdbf481",  # Schurke
        "93fc49ee-625f-560a-98a9-c27b85d75863",  # Mönch
        "18d69c89-60be-54eb-8332-58f7e0187bf2",  # Tiergefährte
    )
)
VERBESSERTES_ENTRINNEN_IDS: frozenset[UUID] = frozenset(
    UUID(i)
    for i in (
        "cb2a7a2f-ee4e-41ca-8d4a-f1ad88048644",  # Waldläufer
        "5e986b93-11d9-53e1-995e-0b6ac0a83238",  # Schurke
        "5b52621d-96af-5287-a0a9-dbab05880427",  # Mönch
        "d613a371-31dd-5b6f-8a86-1b72902cba96",  # Tiergefährte
        "628a5400-3ca7-5735-a156-09458a70c919",  # Vertrauter
    )
)

_EVASION = "Entrinnen: bei gelungenem Reflexwurf gegen halben Schaden kein Schaden"
_IMPROVED_EVASION = (
    "Verbessertes Entrinnen: bei gelungenem Reflexwurf gegen halben Schaden kein Schaden, "
    "bei misslungenem nur halber Schaden"
)


def save_notes(ability_ids: Iterable[UUID]) -> dict[str, list[str]]:
    """Save key ("fort"/"ref"/"will") -> its reminders."""
    ids = set(ability_ids)
    if ids & VERBESSERTES_ENTRINNEN_IDS:
        return {"ref": [_IMPROVED_EVASION]}
    if ids & ENTRINNEN_IDS:
        return {"ref": [_EVASION]}
    return {}
