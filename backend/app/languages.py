"""A character's languages (roadmap slice 12): gathers the inputs for
`rules/languages.py` from the database, builds the view the sheet shows and
validates picks.

- automatic: race standard languages, minus what a chosen racial trait
  removes, plus the `standard` grants of the character's racial traits and
  class abilities (Druidisch);
- chosen: `CharacterLanguage` rows, each in one slot group;
- open: per slot group, count minus chosen, with the allowed pool.
"""

from collections import Counter
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import (
    BaseClassAbilityLanguage,
    BaseLanguage,
    BaseRace,
    BaseRaceAbilityLanguage,
    BaseRaceLanguage,
    Character,
    CharacterLanguage,
)
from .routers.races import effective_race_ability_ids, race_ability_score_mods
from .rules.languages import SPRACHENKUNDE_SKILL_ID, LanguageInputs, LanguageSlot, language_slots
from .rules.progression import effective_ability_scores
from .rules.secondary_class import secondary_granted_ability_ids_and_levels
from .sheet import granted_class_ability_ids_with_roots


class LanguageError(ValueError):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def _creation_int(db: Session, character: Character) -> int:
    """IN at creation: point-buy column + race modifier + flex pick — the
    level increases on `character_levels` deliberately don't count."""
    base = {
        "ST": character.ability_score_st,
        "GE": character.ability_score_ge,
        "KO": character.ability_score_ko,
        "IN": character.ability_score_in,
        "WE": character.ability_score_we,
        "CH": character.ability_score_ch,
    }
    scores = effective_ability_scores(base, race_ability_score_mods(db, character.race_id), character.flex_ability)
    return scores["IN"]


def _class_ability_levels(db: Session, character: Character) -> dict[UUID, int]:
    """Every granted class ability id (Sekundärklasse included) -> the level
    in the class that granted it (the highest, if several did)."""
    level_counts: dict[UUID, int] = Counter(level.base_class_id for level in character.levels)
    ids, roots_by_ability = granted_class_ability_ids_with_roots(db, character, level_counts)
    levels = {
        ability_id: max((level_counts.get(root_id, 0) for root_id in roots_by_ability.get(ability_id, ())), default=0)
        for ability_id in ids
    }
    secondary_ids, secondary_levels = secondary_granted_ability_ids_and_levels(db, character)
    secondary_level = max(secondary_levels.values(), default=0)
    for ability_id in secondary_ids:
        levels[ability_id] = max(levels.get(ability_id, 0), secondary_level)
    return levels


def _links(db: Session, model: type, owner_ids: set[UUID]) -> list:
    if not owner_ids:
        return []
    owner_column = model.race_id if model is BaseRaceLanguage else model.ability_id
    return list(db.scalars(select(model).where(owner_column.in_(list(owner_ids)))))


class _State:
    """Everything resolved once per request."""

    def __init__(self, db: Session, character: Character) -> None:
        race = db.get(BaseRace, character.race_id)
        race_ability_ids = effective_race_ability_ids(
            db, character.race_id, {choice.ability_id for choice in character.racial_choices}
        )
        class_ability_levels = _class_ability_levels(db, character)
        class_ability_ids = set(class_ability_levels)
        links = [
            *_links(db, BaseRaceLanguage, {character.race_id}),
            *_links(db, BaseRaceAbilityLanguage, race_ability_ids),
            *_links(db, BaseClassAbilityLanguage, class_ability_ids),
        ]
        self.languages: dict[UUID, BaseLanguage] = {row.id: row for row in db.scalars(select(BaseLanguage))}
        open_languages = {row.id: row.name for row in self.languages.values() if not row.is_secret}

        removed = {link.language_id for link in links if link.kind == "removes"}
        self.automatic: set[UUID] = {link.language_id for link in links if link.kind == "standard"} - removed
        bonus_pool = {link.language_id for link in links if link.kind == "bonus_option"}
        if race is not None and race.any_bonus_language:
            bonus_pool |= set(open_languages)

        other_player_races = select(BaseRace.id).where(
            BaseRace.companion_kind.is_(None), BaseRace.id != character.race_id, BaseRace.any_bonus_language.is_(False)
        )
        other_race_languages = {
            row.language_id
            for row in db.scalars(
                select(BaseRaceLanguage).where(
                    BaseRaceLanguage.kind == "standard", BaseRaceLanguage.race_id.in_(other_player_races)
                )
            )
        } & set(open_languages)

        inputs = LanguageInputs(
            creation_int=_creation_int(db, character),
            linguistics_ranks=character.skill_ranks.get(str(SPRACHENKUNDE_SKILL_ID), 0),
            feat_pick_counts=dict(Counter(character.feat_ids)),
            trait_ids=frozenset(character.trait_ids),
            race_ability_ids=frozenset(race_ability_ids),
            open_languages=open_languages,
            race_bonus_pool=frozenset(bonus_pool),
            other_race_languages=frozenset(other_race_languages),
            class_ability_levels=class_ability_levels,
        )
        self.slots: list[LanguageSlot] = language_slots(inputs)
        self.chosen: list[CharacterLanguage] = list(character.languages)

    def known_ids(self) -> set[UUID]:
        return self.automatic | {row.language_id for row in self.chosen}


def _language(state: _State, language_id: UUID) -> dict:
    row = state.languages[language_id]
    return {"id": str(row.id), "name": row.name}


def _by_name(state: _State, ids) -> list[dict]:
    return sorted((_language(state, language_id) for language_id in ids), key=lambda item: item["name"])


def build_languages(db: Session, character: Character) -> dict:
    state = _State(db, character)
    known = state.known_ids()
    slot_keys = {slot.key for slot in state.slots}
    slots = []
    for slot in state.slots:
        chosen = [row for row in state.chosen if row.slot == slot.key]
        slots.append(
            {
                "key": slot.key,
                "label": slot.label,
                "count": slot.count,
                "chosen": _by_name(state, [row.language_id for row in chosen]),
                "open": max(0, slot.count - len(chosen)),
                "overfilled": max(0, len(chosen) - slot.count),
                "options": _by_name(state, slot.pool - known),
            }
        )
    # Picks whose slot group no longer exists (e.g. the feat was removed).
    orphaned = [row for row in state.chosen if row.slot not in slot_keys]
    return {
        "automatic": _by_name(state, state.automatic),
        "slots": slots,
        "orphaned": [{**_language(state, row.language_id), "slot": row.slot} for row in orphaned],
        "openTotal": sum(slot["open"] for slot in slots),
        "all": _by_name(state, known),
    }


def choose_language(db: Session, character: Character, slot_key: str, language_id: UUID) -> dict:
    state = _State(db, character)
    slot = next((slot for slot in state.slots if slot.key == slot_key), None)
    if slot is None:
        raise LanguageError(f"unknown language slot {slot_key!r}", status=404)
    if language_id in state.known_ids():
        raise LanguageError("language already known", status=409)
    if language_id not in slot.pool:
        raise LanguageError(f"language not allowed for slot {slot.label}")
    if sum(1 for row in state.chosen if row.slot == slot_key) >= slot.count:
        raise LanguageError(f"no open slot left in {slot.label}", status=409)
    character.languages.append(CharacterLanguage(language_id=language_id, slot=slot_key))
    db.commit()
    db.refresh(character)
    return build_languages(db, character)


def remove_language(db: Session, character: Character, language_id: UUID) -> dict:
    row = next((row for row in character.languages if row.language_id == language_id), None)
    if row is None:
        raise LanguageError("language not chosen by this character", status=404)
    character.languages.remove(row)
    db.commit()
    db.refresh(character)
    return build_languages(db, character)
