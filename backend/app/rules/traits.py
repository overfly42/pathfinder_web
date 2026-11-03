"""Handler registry for trait effects that need real computation, not just
composition — mirrors `rules/feats.py` (same "first entry" scale, same
"merged into `rules/handlers.py`'s `HANDLERS` since ids are globally unique
across every family" integration). Empty until now because every trait in
this catalog was flavor-only (see `todos.md`'s "Volksspezifische Optionen
zur Bevorzugten Klasse" entry's sibling note on traits, 2026-08-21).

First entry: "Gewitztes Wortspiel" (Clever Wordplay, `scripts/
import_trait_clever_wordplay.py`), the first trait in this catalog with a
`BaseTrait.skill_choice_abilities`-gated sub-choice (`CharacterTrait.
chosen_skill_id`, validated in `routers/characters.py`)."""

from collections.abc import Callable
from uuid import UUID

from .context import CharacterContext
from .modifiers import Modifier, ModifierTarget
from .progression import ability_mod

# `base_traits.json`'s "Gewitztes Wortspiel" row id.
GEWITZTES_WORTSPIEL = UUID("d190edc6-d19d-5db8-8eb6-3a38fb1eea1c")

# `base_traits.json`'s "Fokussierter Verstand" row id ("Du erhältst einen
# Wesenszugbonus von +2 auf Konzentrationswürfe.") — unconditional (unlike
# Zäher Zauberer's defensive-cast-only +4 or Arkane Konzentration's
# underwater-only +2, neither of which is a `HANDLERS` entry since neither
# has a trigger this sheet can detect, see `sheet.py`'s
# `_build_concentration` docstring), so it's a perfectly ordinary flat
# `Modifier` like any other trait bonus, needing no special-casing outside
# the standard composition (trait exists) / computation (this handler) /
# stacking (`rules/modifiers.py`'s `stack()`) pipeline.
FOKUSSIERTER_VERSTAND = UUID("f5a594bc-a429-587e-918c-b607caf20212")

# `base_traits.json`'s "Begabt" row id ("+1 Wesenszugbonus auf eine
# Auftretenfertigkeit deiner Wahl. Auftreten ist für dich stets eine
# Klassenfertigkeit."). No `skill_choice_abilities` sub-choice needed despite
# the "deiner Wahl" wording: Auftreten (`_AUFTRETEN_SKILL_ID` below) is
# modeled as one skill with specializations (`base_skill_specializations.json`:
# Gesang/Tanz/Schauspiel, plus a free-typed one), not as several sibling
# skills the way `skill_choice_abilities` picks between — the "choice" is which
# *specialization*, and `sheet.py`'s skill-bonus system already only targets
# a base skill id, never one specialization (same imprecision its existing
# class-skill bonus has, see `sheet.py`'s `_skill_entry` docstring) — so
# there's nothing left to disambiguate here, same reasoning `feats.py`'s
# `_einschuechternde_kraft` uses for hardcoding a single skill id outright.
BEGABT = UUID("8b17eb40-3e3d-59e2-b95a-ea6d591b4606")
# `base_skills.json`'s "Auftreten" row id.
_AUFTRETEN_SKILL_ID = "fa72f72e-b86a-4d93-9382-bbcee12fdfd9"


def _gewitztes_wortspiel(context: CharacterContext) -> list[Modifier]:
    """"Wähle eine charismabasierte Fertigkeit. Du legst Fertigkeitswürfe für
    diese Fertigkeit mit deinem IN-Modifikator anstelle deines
    CH-Modifikators ab." `sheet.py`'s `_build_skills` always folds a skill's
    normal `ability_mods[skill.ability]` (here: the CH modifier) into its
    base value first, the same as every other skill — this handler doesn't
    override that calculation, it adds the *delta* between the IN and CH
    modifiers as an extra untyped skill bonus on top, landing at the same
    total (CH mod + (IN mod - CH mod) = IN mod) without needing a special
    case in `_build_skills` itself. Untyped since no named PF1e bonus type
    fits a modifier substitution, same convention `rules/feats.py`'s
    `_einschuechternde_kraft` uses for its own off-ability skill bonus.
    Returns nothing if the trait wasn't taken (`context.trait_skill_choices`
    has no entry) or the delta happens to be exactly 0."""
    skill_id = context.trait_skill_choices.get(GEWITZTES_WORTSPIEL)
    if skill_id is None:
        return []
    delta = ability_mod(context.ability_scores.get("IN", 10)) - ability_mod(context.ability_scores.get("CH", 10))
    if delta == 0:
        return []
    return [
        Modifier(
            source="Gewitztes Wortspiel",
            type="untyped",
            value=delta,
            target=ModifierTarget.SKILL,
            target_id=str(skill_id),
        )
    ]


def _fokussierter_verstand(context: CharacterContext) -> list[Modifier]:
    # Unconditional (see `FOKUSSIERTER_VERSTAND`'s own docstring above),
    # same reasoning as `race_abilities.py`'s `_attribute_bonus`.
    del context
    return [Modifier(source="Fokussierter Verstand", type="trait", value=2, target=ModifierTarget.CONCENTRATION)]


def _begabt(context: CharacterContext) -> list[Modifier]:
    # Unconditional (see `BEGABT`'s own docstring above) — the class-skill
    # half of this trait isn't a `Modifier` at all, see `CLASS_SKILL_GRANTS`
    # below.
    del context
    return [
        Modifier(
            source="Begabt",
            type="trait",
            value=1,
            target=ModifierTarget.SKILL,
            target_id=_AUFTRETEN_SKILL_ID,
        )
    ]


# `base_traits.json`'s "Personifizierte Weisheit (RN)" row id: "Wähle eine
# auf Stärke, Geschicklichkeit oder Konstitution basierende Fertigkeit. Du
# benutzt fortan bei dieser Fertigkeit deinen Weisheits-Modifikator anstatt
# des normalerweise damit verbundenen Modifikators. Diese Fertigkeit ist
# zudem immer eine Klassenfertigkeit für dich." — the chosen skill
# (`CharacterTrait.chosen_skill_id`, `context.trait_skill_choices`) uses WE
# (`SKILL_ABILITY_SUBSTITUTIONS`) and is a class skill
# (`DYNAMIC_CLASS_SKILL_GRANT_TRAIT_IDS`).
PERSONIFIZIERTE_WEISHEIT = UUID("327e4d26-cd7e-5a21-8f4d-02654904b640")

# `base_traits.json`'s "Reaktionsschnell": "Du erhältst einen Wesenszugbonus
# von +2 auf deine Initiativewürfe."
REAKTIONSSCHNELL = UUID("bbd0da3e-07e6-5d9f-807b-3d7075e62cf1")


def _reaktionsschnell(context: CharacterContext) -> list[Modifier]:
    del context
    return [Modifier(source="Reaktionsschnell", type="trait", value=2, target=ModifierTarget.INITIATIVE)]


HANDLERS: dict[UUID, Callable[[CharacterContext], list[Modifier]]] = {
    GEWITZTES_WORTSPIEL: _gewitztes_wortspiel,
    FOKUSSIERTER_VERSTAND: _fokussierter_verstand,
    BEGABT: _begabt,
    REAKTIONSSCHNELL: _reaktionsschnell,
}

# Trigger id -> skill ids it makes a class skill regardless of the
# character's actual classes — the other half of any trait/feat shaped like
# "+bonus, and X is always a class skill" (Begabt is the first of at least 8
# traits in `base_traits.json` with this exact shape, e.g. "Machtvolle
# Präsenz", "Sucher" — those stay unimplemented until a future pass actually
# needs them, same "empty until now" convention this module's own docstring
# used before `HANDLERS` had its first entry). Kept separate from `HANDLERS`
# since class-skill status isn't a `Modifier` (`sheet.py`'s `class_skill_ids`
# is a set of ids, not a stat with a value) — merged into `rules/handlers.py`'s
# `granted_class_skill_ids` the same way `SITUATIONAL_SKILL_HANDLERS` merges
# per-family slices into one registry.
CLASS_SKILL_GRANTS: dict[UUID, frozenset[UUID]] = {
    BEGABT: frozenset({UUID(_AUFTRETEN_SKILL_ID)}),
}

# Trait id -> the ability its chosen skill (`context.trait_skill_choices`)
# uses instead of the skill's own one. Applied by `sheet.py`'s
# `_build_skills` itself — the skill's ability modifier is replaced there,
# so the breakdown shows "Attributsbonus (Weisheit)" rather than the normal
# modifier plus a correction (`_gewitztes_wortspiel` predates this and
# stays a delta modifier).
SKILL_ABILITY_SUBSTITUTIONS: dict[UUID, str] = {
    PERSONIFIZIERTE_WEISHEIT: "WE",
}

# Traits whose chosen skill (`context.trait_skill_choices`) is always a class
# skill — the trait counterpart of `rules/feats.py`'s
# `DYNAMIC_CLASS_SKILL_GRANT_FEAT_IDS` (Kosmopolit).
DYNAMIC_CLASS_SKILL_GRANT_TRAIT_IDS: frozenset[UUID] = frozenset({PERSONIFIZIERTE_WEISHEIT})


def skill_ability_substitutions(context: CharacterContext) -> dict[UUID, str]:
    """Chosen skill id -> the ability it uses instead of its own."""
    return {
        skill_id: ability
        for trait_id, ability in SKILL_ABILITY_SUBSTITUTIONS.items()
        if trait_id in context.trait_ids and (skill_id := context.trait_skill_choices.get(trait_id)) is not None
    }
