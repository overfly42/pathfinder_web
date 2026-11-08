"""Defenses — Zauberresistenz, Schadensreduzierung, Energieresistenz — as
`Modifier`s on their own `ModifierTarget`s, the same shape as the senses
(`rules/senses.py`): every source is typed `DEFENSE_TYPE`, so of several
sources for the same slot only the highest counts (PF1e: SR and
resistances of the same kind don't stack). Schadensreduzierung carries
what overcomes it in `target_id` ("Böses"), Energieresistenz the energy
type ("Kälte").

First producer: the Celestische/Infernalische Schablone
(`rules/creature_templates.py`)."""

from .modifiers import Modifier, ModifierTarget, contributing, stack

DEFENSE_TYPE = "defense"

DEFENSE_TARGETS: frozenset[ModifierTarget] = frozenset(
    {ModifierTarget.SPELL_RESISTANCE, ModifierTarget.DAMAGE_REDUCTION, ModifierTarget.ENERGY_RESISTANCE}
)


def _entry(key: ModifierTarget, target_id: str | None, text: str, group: list[Modifier]) -> dict:
    return {
        "key": key.value,
        "targetId": target_id,
        "text": text,
        "sources": sorted({m.source for m in contributing(group)}),
    }


def build_defenses(groups: dict[tuple[ModifierTarget, str | None], list[Modifier]]) -> list[dict]:
    """The sheet's "Verteidigung" line: ZR first, then SR, then the energy
    resistances alphabetically — e.g. "ZR 11", "SR 5/Böses",
    "Resistenz Elektrizität 10"."""
    entries = []
    if group := groups.get((ModifierTarget.SPELL_RESISTANCE, None)):
        entries.append(_entry(ModifierTarget.SPELL_RESISTANCE, None, f"ZR {stack(group)}", group))
    for (target, target_id), group in sorted(groups.items(), key=lambda item: str(item[0][1])):
        if target is ModifierTarget.DAMAGE_REDUCTION and (value := stack(group)) > 0:
            entries.append(_entry(target, target_id, f"SR {value}/{target_id or '–'}", group))
    for (target, target_id), group in sorted(groups.items(), key=lambda item: str(item[0][1])):
        if target is ModifierTarget.ENERGY_RESISTANCE and (value := stack(group)) > 0:
            entries.append(_entry(target, target_id, f"Resistenz {target_id} {value}", group))
    return entries
