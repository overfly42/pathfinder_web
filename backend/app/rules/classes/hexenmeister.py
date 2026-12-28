"""Hexenmeister (Sorcerer) handlers — one file per class (CLAUDE.md's
"Working Conventions"). Feeds `rules/handlers.py`'s unified `HANDLERS`/
`DAILY_LIMITS`/`SAVE_DC_HANDLERS`, same merge-only role `race_abilities.py`/
`speed.py` play for their own slices — this file owns every Hexenmeister
ability id and its computation; nothing outside it should reference these
ids directly.

First content: Meeresblutlinie's 1st-level bloodline power "Wasserstoß"
(also reachable via the Sekundärklasse alternate rule, see
`scripts/build_secondary_class_hexenmeister_seed.py` — this handler applies
identically either way, since `DAILY_LIMITS`/`SAVE_DC_HANDLERS`/
`rules/daily_limits.py` key off the ability id alone, not how it was
granted).

Second content: Meeresblutlinie's 3rd-level "Aquatische Anpassung" (also
reachable via Sekundärklasse, same as Wasserstoß above).

Third content: the Elementare Blutlinie and its variant, the Urzeitliche
Blutlinie. Their powers depend on the element picked at 1st level, an option
group of its own (`scripts/import_hexenmeister_element.py`): each element
grants a marker ability, looked up in `ELEMENTS` below."""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from ..context import CharacterContext
from ..defenses import DEFENSE_TYPE
from ..modifiers import Modifier, ModifierTarget
from ..progression import ability_mod
from ..race_abilities import GNOM_PYROMANE

# Hexenmeister's own root `BaseClass` id (`base_classes.json`).
HEXENMEISTER_ROOT_CLASS_ID = UUID("ceb02ad1-268c-4a1c-a7c9-ea8a1cbbe67e")

# Meeresblutlinie's 1st-level bloodline power (`base_class_abilities.json`).
# PRD text: "Mit einer Standard-Aktion kannst du einen Wasserstrahl auf
# einen Gegner innerhalb von 9 m als Berührungsangriff im Fernkampf
# abschießen. Der Feind wird zu Boden geworfen und kann 1,50 m von dir
# weggeschoben werden [...]. Bei einem erfolgreichen Reflexwurf gegen SG 10
# + deine ½ Stufe als Hexenmeister + deinen CH-Modifikator hat dieser Effekt
# keine Wirkung. Du kannst diese Fähigkeit täglich in Höhe deines
# CH-Modifikators +3 einsetzen."
#
# The daily-use count and the save DC are modeled here (`DAILY_LIMITS`/
# `SAVE_DC_HANDLERS` below) — same "player-reminder text only, not
# automation" scope `rules/classes/kampfmagus.py`'s own docstring already
# establishes for e.g. Perfekter Schlag beyond that: the ranged touch attack
# roll itself, rolling the target's Reflex save against the DC computed
# here, and the knockdown/1.5m-push effect all stay the player's own call —
# there's no attack-roll/save-resolution engine anywhere in this codebase to
# hang them on (`base_class_abilities.json`'s stored description already has
# the full rules text for the player to resolve manually).
WASSERSTOSS_ABILITY_ID = UUID("5223e8ec-aff8-58ef-8033-0499b9a530e5")


def _wasserstoss_uses_per_day(context: CharacterContext) -> int:
    """"täglich in Höhe deines CH-Modifikators +3" — flat CH-mod + 3,
    doesn't scale with Hexenmeister level (unlike e.g. Barbar's Kampfrausch
    rounds/day)."""
    return ability_mod(context.ability_scores.get("CH", 10)) + 3


def _wasserstoss_dc(context: CharacterContext) -> int:
    """"SG 10 + deine ½ Stufe als Hexenmeister + deinen CH-Modifikator" —
    `level_counts_by_root_id[HEXENMEISTER_ROOT_CLASS_ID]` already carries
    the right number for either source: a real Hexenmeister's own class
    level, or (Sekundärklasse) the synthetic effective level `rules/
    secondary_class.py` merges in there, which the alternate rule's own
    "Blutlinie" clause already defines as the character's full total level
    for every bloodline ability — no separate real-vs-secondary branch
    needed here."""
    hexenmeister_level = context.level_counts_by_root_id.get(HEXENMEISTER_ROOT_CLASS_ID, 0)
    return 10 + hexenmeister_level // 2 + ability_mod(context.ability_scores.get("CH", 10))


# Meeresblutlinie's 3rd-level bloodline power (`base_class_abilities.json`).
# PRD text: "Ab der 3. Stufe hat der Hexenmeister eine Schwimm-Bewegungsrate
# von 9 m. Ab der 9. Stufe erhält er die Besondere Eigenschaft Amphibie und
# entwickelt eine Fettschicht, die ihm einen Bonus auf seine natürliche
# Rüstung von +1 sowie Kälteresistenz 5 verleiht. Im Wasser erhält er
# Blindgespür 9 m. Auf der 15. Stufe steigt die Schwimm-Bewegungsrate auf
# 18 m und die Reichweite von Blindgespür im Wasser auf 18 m."
#
# Only the swim speed and the 9th-level natural armor bonus are modeled as
# `Modifier`s below — `ModifierTarget.SWIM_SPEED` and `.AC`'s "natural" type
# both already have a computed slot in the sheet (the same slots Katzenvolk's
# Kletterer/various feats' natural-armor bonuses use), so this ability's
# contribution to them can be resolved the normal way. Amphibie, Kälteresistenz
# 5, and Blindgespür have no equivalent slot anywhere in this codebase yet (no
# special-quality/energy-resistance/sense list exists at all) — same
# "player-reminder text only, not automation" scope this file's own
# `WASSERSTOSS_ABILITY_ID` docstring already draws around the touch attack
# roll/save resolution it leaves manual; `base_class_abilities.json`'s stored
# description already has the full rules text for the player to apply by hand.
AQUATISCHE_ANPASSUNG_ABILITY_ID = UUID("efab193d-31e6-5162-aa8b-81ce99c98884")


def _aquatische_anpassung(context: CharacterContext) -> list[Modifier]:
    """Thresholds against the character's effective Hexenmeister level, the
    same `level_counts_by_root_id` lookup `_wasserstoss_dc` above uses — it
    already carries the right number for either a real Hexenmeister's own
    class level or (Sekundärklasse) `rules/secondary_class.py`'s synthetic
    effective level, and this ability's own "Ab der 3./9./15. Stufe" tiers
    are keyed off that same class level in the source text (not the
    character's total level directly, even though for a real Hexenmeister
    those happen to be identical)."""
    hexenmeister_level = context.level_counts_by_root_id.get(HEXENMEISTER_ROOT_CLASS_ID, 0)
    modifiers = [
        Modifier(
            source="Aquatische Anpassung",
            type="base",
            value=18 if hexenmeister_level >= 15 else 9,
            target=ModifierTarget.SWIM_SPEED,
        )
    ]
    if hexenmeister_level >= 9:
        modifiers.append(
            Modifier(source="Aquatische Anpassung", type="natural", value=1, target=ModifierTarget.AC)
        )
    return modifiers


# ---- Elementare/Urzeitliche Blutlinie ----


@dataclass(frozen=True)
class Element:
    energy: str
    # Elementarbewegung (15th level): which movement mode, how many meters.
    movement: ModifierTarget
    meters: int
    maneuverability: str | None = None


ELEMENT_FEUER_ID = UUID("c2a0b1d4-52c7-4f0e-9a43-1f6f0f3f7a03")
# Marker ability id (granted by the element pick) -> what the element means.
ELEMENTS: dict[UUID, Element] = {
    UUID("c2a0b1d4-52c7-4f0e-9a43-1f6f0f3f7a01"): Element(  # Luft
        "Elektrizität", ModifierTarget.FLY_SPEED, 18, "gut"
    ),
    UUID("c2a0b1d4-52c7-4f0e-9a43-1f6f0f3f7a02"): Element("Säure", ModifierTarget.BURROW_SPEED, 9),  # Erde
    ELEMENT_FEUER_ID: Element("Feuer", ModifierTarget.SPEED, 9),
    UUID("c2a0b1d4-52c7-4f0e-9a43-1f6f0f3f7a04"): Element("Kälte", ModifierTarget.SWIM_SPEED, 18),  # Wasser
}
NO_ELEMENT = "Noch kein Element gewählt"

GEHEIMNIS_ELEMENTAR_ID = UUID("e50e9e1e-8f07-4ae7-ac19-6f230d6aeeb3")
GEHEIMNIS_URZEITLICH_ID = UUID("fc7927c4-165b-541b-995f-4cb3d584c567")
ELEMENTARSTRAHL_ID = UUID("cde553e9-b33b-464c-81d7-29de4182c805")
ELEMENTARRESISTENZ_ID = UUID("763c39b4-57fb-4c85-b93b-10b22e1673e0")
ELEMENTARE_VERWUESTUNG_ID = UUID("c6f133cf-a0c5-463e-8da3-dcb0990235ea")
ELEMENTARE_HERBEIZAUBERUNG_ID = UUID("0a89b468-190b-5e1a-bc74-ed4669f580f6")
ELEMENTARBEWEGUNG_ID = UUID("197208f9-54f6-407e-944f-4f4e3a66043e")
ELEMENTARKOERPER_ID = UUID("72006fb6-0d44-4cc2-826a-a62f140355ca")

# Favored-class-bonus choices "+1/2 tägliche Anwendung" of a 1st-level
# bloodline power usable 3 + CH times a day (Gnom, Elf, Katzenvolk). The
# rule lets the player choose the power; this bloodline has only the
# Elementarstrahl to choose, so no stored sub-pick is needed here.
_EXTRA_USE_CHOICE_IDS = (
    UUID("99c2c697-a120-5165-9b69-ee1c3e3df02f"),
    UUID("e7408b35-84a0-530e-9070-6c0ed7f53a87"),
    UUID("4f96404f-f62e-543e-b786-fbb2cb95373b"),
)


def _element(context: CharacterContext) -> Element | None:
    return next((element for marker, element in ELEMENTS.items() if marker in context.granted_ability_ids), None)


def _level(context: CharacterContext) -> int:
    return context.level_counts_by_root_id.get(HEXENMEISTER_ROOT_CLASS_ID, 0)


def _power_level(context: CharacterContext) -> int:
    """The level a power's numbers scale with: one higher for a Pyromane
    (Gnom) with the element fire. Not for level *thresholds* — "Diese
    Fähigkeit gibt ihnen keinen früheren Zugriff"."""
    pyromane = GNOM_PYROMANE in context.race_ability_ids and ELEMENT_FEUER_ID in context.granted_ability_ids
    return _level(context) + (1 if pyromane else 0)


def _elementarstrahl_uses_per_day(context: CharacterContext) -> int:
    """"(3 + CH-Modifikator) Mal am Tag"."""
    picks = sum(context.favored_class_bonus_pick_counts[choice_id] for choice_id in _EXTRA_USE_CHOICE_IDS)
    return max(0, 3 + ability_mod(context.ability_scores.get("CH", 10))) + picks // 2


def _elementarstrahl_summary(context: CharacterContext) -> str:
    """"1W6 Punkte Energieschaden seines Elements +1 für jeweils zwei Stufen"."""
    if (element := _element(context)) is None:
        return NO_ELEMENT
    bonus = _power_level(context) // 2
    damage = f"1W6+{bonus}" if bonus else "1W6"
    return f"{damage} {element.energy}, Berührungsangriff im Fernkampf, 9 m"


def _elementarresistenz(context: CharacterContext) -> list[Modifier]:
    if (element := _element(context)) is None:
        return []
    return [
        Modifier(
            source="Elementarresistenz",
            type=DEFENSE_TYPE,
            value=20 if _level(context) >= 9 else 10,
            target=ModifierTarget.ENERGY_RESISTANCE,
            target_id=element.energy,
        )
    ]


def _elementare_verwuestung_uses_per_day(context: CharacterContext) -> int:
    level = _level(context)
    return 3 if level >= 20 else 2 if level >= 17 else 1


def _elementare_verwuestung_dc(context: CharacterContext) -> int:
    return 10 + _power_level(context) // 2 + ability_mod(context.ability_scores.get("CH", 10))


def _elementare_verwuestung_summary(context: CharacterContext) -> str:
    if (element := _element(context)) is None:
        return NO_ELEMENT
    return (
        f"{_power_level(context)}W6 {element.energy} im 6-m-Radius, Reichweite 18 m "
        f"(Reflex SG {_elementare_verwuestung_dc(context)} halbiert)"
    )


def _elementarbewegung(context: CharacterContext) -> list[Modifier]:
    if (element := _element(context)) is None:
        return []
    return [
        Modifier(
            source="Elementarbewegung",
            # Feuer raises the land speed; the others are a mode of their own.
            type="untyped" if element.movement is ModifierTarget.SPEED else "base",
            value=element.meters,
            target=element.movement,
            detail=element.maneuverability,
        )
    ]


def _element_text(template: str) -> Callable[[CharacterContext], str]:
    """A feature read-out that only fills in the element's energy type."""

    def summary(context: CharacterContext) -> str:
        element = _element(context)
        return NO_ELEMENT if element is None else template.format(energy=element.energy)

    return summary


# This class's slice of `rules/handlers.py`'s merged `HANDLERS` — see that
# module's docstring for what this covers.
HANDLERS: dict[UUID, Callable[[CharacterContext], list[Modifier]]] = {
    AQUATISCHE_ANPASSUNG_ABILITY_ID: _aquatische_anpassung,
    ELEMENTARRESISTENZ_ID: _elementarresistenz,
    ELEMENTARBEWEGUNG_ID: _elementarbewegung,
}

# This class's slice of `rules/handlers.py`'s merged `DAILY_LIMITS` — see
# that module's docstring for what this covers.
DAILY_LIMITS: dict[UUID, Callable[[CharacterContext], int]] = {
    WASSERSTOSS_ABILITY_ID: _wasserstoss_uses_per_day,
    ELEMENTARSTRAHL_ID: _elementarstrahl_uses_per_day,
    ELEMENTARE_VERWUESTUNG_ID: _elementare_verwuestung_uses_per_day,
}

# This class's slice of `rules/handlers.py`'s merged `SAVE_DC_HANDLERS` —
# see that module's docstring for what this covers.
SAVE_DC_HANDLERS: dict[UUID, Callable[[CharacterContext], int]] = {
    WASSERSTOSS_ABILITY_ID: _wasserstoss_dc,
    ELEMENTARE_VERWUESTUNG_ID: _elementare_verwuestung_dc,
}

# This class's slice of `rules/handlers.py`'s merged
# `FEATURE_SUMMARY_HANDLERS`.
FEATURE_SUMMARY_HANDLERS: dict[UUID, Callable[[CharacterContext], str]] = {
    GEHEIMNIS_ELEMENTAR_ID: _element_text("Energieschaden eigener Zauber wahlweise als {energy}"),
    GEHEIMNIS_URZEITLICH_ID: _element_text("+1 Schaden pro Schadenswürfel bei eigenen Zaubern mit {energy}"),
    ELEMENTARSTRAHL_ID: _elementarstrahl_summary,
    ELEMENTARE_VERWUESTUNG_ID: _elementare_verwuestung_summary,
    ELEMENTARE_HERBEIZAUBERUNG_ID: _element_text(
        "Herbeigezauberte Kreaturen: Resistenz {energy} 10 (vorhandene +5), natürliche Angriffe +1W6 {energy}"
    ),
    ELEMENTARKOERPER_ID: _element_text(
        "Immun gegen kritische Treffer, Hinterhältige Angriffe und Schaden durch {energy}"
    ),
}

# The element markers have no effect of their own; the powers above read them.
APPLIED_OUTSIDE_HANDLERS_IDS: frozenset[UUID] = frozenset(ELEMENTS)
