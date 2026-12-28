"""Language slots and pools (roadmap slice 12) — the computation half of the
language catalog (`models/language.py` is the composition half).

A character speaks its *automatic* languages (race standard languages minus
what a chosen alternate trait removes, plus class-ability grants such as
Druidisch) and fills *slots* with chosen ones (`CharacterLanguage`). Each
slot group has a stable key — stored on the chosen row — a count and a pool
of allowed languages:

- `int_bonus`: one per point of IN modifier **at creation** (point-buy +
  race + flex pick, no later increases — decided 2026-11-22, a later
  permanent IN increase grants no further bonus languages); pool = the
  race's bonus languages (any non-secret one for `any_bonus_language`
  races) plus the bonus options of the character's racial traits and class
  abilities (Druide: Sylvanisch).
- `linguistics`: one per rank in Sprachenkunde; any non-secret language.
- `feat:<id>` / `trait:<id>` / `race_ability:<id>` / `class_ability:<id>`:
  slots a feat, trait, racial trait or class ability adds, computed by `LANGUAGE_SLOT_HANDLERS` keyed by that
  element's own id (CLAUDE.md's composition-vs-computation split).

Nothing here touches the database: `app/languages.py` gathers the inputs.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from uuid import UUID

from .progression import ability_mod

INT_BONUS = "int_bonus"
LINGUISTICS = "linguistics"

SPRACHENKUNDE_SKILL_ID = UUID("042a33bd-ac38-403f-b8aa-d4cfeb4db3c3")

KOSMOPOLIT = UUID("8df9604c-0a73-505e-94c5-b753e3362911")
LINGUISTISCHE_BEGABUNG = UUID("fb476e90-381a-510e-9931-60ace384bd01")
MEHRSPRACHIGKEIT = UUID("67c46d63-8126-470a-8bc5-3cb9511f2fed")
FINDELKIND = UUID("4695689d-40aa-49ec-82d4-3b5db63c3edb")
SPRACHENMEISTER = UUID("67a751f6-2b89-4852-9d91-f369fe991749")
SPRACHBEGABT = UUID("4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b10")
# Mystiker curse "Zungen": one language from its list, a second at 5th level.
# Its 10th/15th-level clauses (understand/speak every language) stay text.
ZUNGEN = UUID("4e467073-c9d7-5634-8ce7-87a4ce4fdcb3")

# Linguistische Begabung's own list (Proteanisch is not in the catalog yet).
_LINGUISTISCHE_BEGABUNG_NAMES = frozenset(
    {"Abyssisch", "Aqual", "Celestisch", "Ignal", "Infernalisch", "Proteanisch", "Terral"}
)
# Zungen's list ("Aquatisch" in the curse text is Aqual).
_ZUNGEN_NAMES = frozenset({"Abyssisch", "Aklo", "Aqual", "Aural", "Celestisch", "Ignal", "Infernalisch", "Terral"})


@dataclass(frozen=True)
class LanguageInputs:
    """Everything the slot computation needs, already resolved to ids/names."""

    creation_int: int
    linguistics_ranks: int
    feat_pick_counts: dict[UUID, int]
    trait_ids: frozenset[UUID]
    race_ability_ids: frozenset[UUID]
    # id -> name of every non-secret language (the "any language" pool).
    open_languages: dict[UUID, str]
    # The int_bonus pool (race list, or every open language, plus extras).
    race_bonus_pool: frozenset[UUID]
    # Standard languages of the other player races (Findelkind's pick).
    other_race_languages: frozenset[UUID] = field(default_factory=frozenset)
    # Granted class ability id -> level in the class that granted it.
    class_ability_levels: dict[UUID, int] = field(default_factory=dict)


@dataclass(frozen=True)
class LanguageSlot:
    key: str
    label: str
    count: int
    pool: frozenset[UUID]


def _named(inputs: LanguageInputs, names: frozenset[str]) -> frozenset[UUID]:
    return frozenset(language_id for language_id, name in inputs.open_languages.items() if name in names)


def _any(inputs: LanguageInputs) -> frozenset[UUID]:
    return frozenset(inputs.open_languages)


# Keyed by feat/trait/racial-trait id; called only if the character has it.
LANGUAGE_SLOT_HANDLERS: dict[UUID, Callable[[LanguageInputs], LanguageSlot]] = {
    KOSMOPOLIT: lambda inputs: LanguageSlot(
        f"feat:{KOSMOPOLIT}", "Kosmopolit", 2 * inputs.feat_pick_counts.get(KOSMOPOLIT, 0), _any(inputs)
    ),
    LINGUISTISCHE_BEGABUNG: lambda inputs: LanguageSlot(
        f"trait:{LINGUISTISCHE_BEGABUNG}",
        "Linguistische Begabung",
        1,
        _named(inputs, _LINGUISTISCHE_BEGABUNG_NAMES),
    ),
    MEHRSPRACHIGKEIT: lambda inputs: LanguageSlot(
        f"race_ability:{MEHRSPRACHIGKEIT}", "Mehrsprachigkeit", 1, inputs.race_bonus_pool
    ),
    FINDELKIND: lambda inputs: LanguageSlot(
        f"race_ability:{FINDELKIND}", "Findelkind", 1, inputs.other_race_languages
    ),
    # Two languages per Sprachenkunde rank: the second one of each rank.
    SPRACHENMEISTER: lambda inputs: LanguageSlot(
        f"race_ability:{SPRACHENMEISTER}", "Sprachenmeister", inputs.linguistics_ranks, _any(inputs)
    ),
    # Gnom: one additional language per Sprachenkunde rank.
    SPRACHBEGABT: lambda inputs: LanguageSlot(
        f"race_ability:{SPRACHBEGABT}", "Sprachbegabt", inputs.linguistics_ranks, _any(inputs)
    ),
    ZUNGEN: lambda inputs: LanguageSlot(
        f"class_ability:{ZUNGEN}",
        "Zungen",
        2 if inputs.class_ability_levels.get(ZUNGEN, 0) >= 5 else 1,
        _named(inputs, _ZUNGEN_NAMES),
    ),
}


def language_slots(inputs: LanguageInputs) -> list[LanguageSlot]:
    """Every slot group the character has, in display order; groups with a
    count of 0 are left out."""
    slots = [
        LanguageSlot(INT_BONUS, "Intelligenz", max(0, ability_mod(inputs.creation_int)), inputs.race_bonus_pool),
        LanguageSlot(LINGUISTICS, "Sprachenkunde", inputs.linguistics_ranks, _any(inputs)),
    ]
    owned = (
        set(inputs.race_ability_ids)
        | set(inputs.class_ability_levels)
        | set(inputs.trait_ids)
        | {feat_id for feat_id, count in inputs.feat_pick_counts.items() if count > 0}
    )
    slots += [handler(inputs) for element_id, handler in LANGUAGE_SLOT_HANDLERS.items() if element_id in owned]
    return [slot for slot in slots if slot.count > 0]
