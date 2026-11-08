"""Simple creature templates (Monsterhandbuch, "Monster verbessern"):
Celestische und Infernalische Kreatur. Both share one shape —

- Sinne: Dunkelsicht 18 m
- SR and energy resistance by hit dice ("Verteidigungsfähigkeiten einer
  Celestischen/Infernalischen Kreatur"): 1–4 TW resistance 5, no SR;
  5–10 TW resistance 10, SR 5; 11+ TW resistance 15, SR 10. Celestial:
  Säure, Kälte, Elektrizität, SR …/Böses; infernal: Feuer, Kälte,
  SR …/Gutes.
- ZR = new HG + 5
- Böses (Gutes) niederstrecken 1/Tag as a swift action: CH bonus on
  attack rolls and the hit dice on damage rolls against an evil (good)
  target, until it is dead or the creature rests.

The template itself carries no catalog row: whoever grants it (today the
Göttlicher Jäger's Außerweltlicher Gefährte, `rules/companions.py`) picks
the template and the effective HG and calls `template_modifiers`/
`smite_note` here."""

from dataclasses import dataclass

from .context import CharacterContext
from .defenses import DEFENSE_TYPE
from .modifiers import Modifier, ModifierTarget
from .senses import SENSE_TYPE
from .progression import ability_mod


@dataclass(frozen=True)
class CreatureTemplate:
    name: str
    resistances: tuple[str, ...]
    reduction_bypass: str
    smite_label: str
    smite_target: str


CELESTIAL = CreatureTemplate(
    name="Celestische Schablone",
    resistances=("Elektrizität", "Kälte", "Säure"),
    reduction_bypass="Böses",
    smite_label="Böses niederstrecken",
    smite_target="ein böses Ziel",
)
INFERNAL = CreatureTemplate(
    name="Infernalische Schablone",
    resistances=("Feuer", "Kälte"),
    reduction_bypass="Gutes",
    smite_label="Gutes niederstrecken",
    smite_target="ein gutes Ziel",
)


def _resistance(hit_dice: int) -> int:
    return 5 if hit_dice <= 4 else 10 if hit_dice <= 10 else 15


def _damage_reduction(hit_dice: int) -> int:
    return 0 if hit_dice <= 4 else 5 if hit_dice <= 10 else 10


def template_modifiers(template: CreatureTemplate, hit_dice: int, challenge_rating: int) -> list[Modifier]:
    source = template.name
    modifiers = [
        Modifier(source=source, type=SENSE_TYPE, value=18, target=ModifierTarget.DARKVISION),
        Modifier(source=source, type=DEFENSE_TYPE, value=challenge_rating + 5, target=ModifierTarget.SPELL_RESISTANCE),
        *(
            Modifier(
                source=source, type=DEFENSE_TYPE, value=_resistance(hit_dice),
                target=ModifierTarget.ENERGY_RESISTANCE, target_id=element,
            )
            for element in template.resistances
        ),
    ]
    if reduction := _damage_reduction(hit_dice):
        modifiers.append(
            Modifier(
                source=source, type=DEFENSE_TYPE, value=reduction,
                target=ModifierTarget.DAMAGE_REDUCTION, target_id=template.reduction_bypass,
            )
        )
    return modifiers


def smite_note(template: CreatureTemplate, hit_dice: int, context: CharacterContext) -> str:
    """"darf ihren CH-Bonus auf Angriffswürfe … addieren" — a bonus, so a
    negative CH modifier adds nothing."""
    charisma_bonus = max(0, ability_mod(context.ability_scores.get("CH", 10)))
    return (
        f"{template.smite_label} 1/Tag (Schnelle Aktion): +{charisma_bonus} Angriff, +{hit_dice} Schaden "
        f"gegen {template.smite_target}, bis es tot ist oder der Gefährte ruht"
    )
