"""Keeps the number of queries behind a character sheet down: a build runs
every distinct query once and loads its characters' rows together."""

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import event, select
from sqlalchemy.orm import ORMExecuteState, Session, selectinload

from .models import Character, CharacterClass, CharacterGear, CharacterLevel, CharacterRacialChoice

_RESULTS = "read_once_results"
_PRELOADED = "read_once_preloaded"

_PLAY_STATE = ("wands", "effects", "ability_usages", "ability_damage", "spell_preparations", "spell_slot_usages")


@contextmanager
def read_once(db: Session) -> Iterator[dict]:
    """Within this block, a query that already ran returns its first result
    again. Only for code that writes nothing. Nested blocks share the
    outermost one's results, which end with it; callers may add their own."""
    if _RESULTS in db.info:
        yield db.info[_RESULTS]
        return
    db.info[_RESULTS] = {}
    db.info[_PRELOADED] = set()
    try:
        yield db.info[_RESULTS]
    finally:
        del db.info[_RESULTS], db.info[_PRELOADED]


@event.listens_for(Session, "do_orm_execute")
def _reuse_result(state: ORMExecuteState):
    results = state.session.info.get(_RESULTS)
    if results is None or not state.is_select or state.is_column_load or state.is_relationship_load:
        return None
    cache_key = state.statement._generate_cache_key()
    if cache_key is None or isinstance(state.parameters, list):
        return None
    key = (
        cache_key.key,
        tuple(_hashable(bind.effective_value) for bind in cache_key.bindparams),
        tuple(sorted((state.parameters or {}).items())),
    )
    if key not in results:
        results[key] = state.invoke_statement().freeze()
    return results[key]()


def _hashable(value: object) -> object:
    return tuple(value) if isinstance(value, (list, set, frozenset)) else value


def play_state_options(model: type) -> list:
    """Loads what changes in play of a `Character` or `CampaignCharacter`."""
    gear = selectinload(model.gear)
    return [
        gear.selectinload(CharacterGear.special_abilities),
        gear.joinedload(CharacterGear.material),
        *(selectinload(getattr(model, name)) for name in _PLAY_STATE),
    ]


def preload_characters(db: Session, character_ids: Iterable[UUID | None]) -> None:
    """Loads everything a sheet reads from these characters' own rows with
    one query per table, instead of one per character and level. Only inside
    `read_once`; who was loaded there already is skipped."""
    missing = {character_id for character_id in character_ids if character_id} - db.info[_PRELOADED]
    if not missing:
        return
    db.info[_PRELOADED] |= missing
    levels = selectinload(Character.levels)
    # The session keeps its objects only as long as someone refers to them.
    db.info[_RESULTS][("characters", frozenset(missing))] = list(
        db.scalars(
            select(Character)
            .where(Character.id.in_(missing))
            .options(
                levels.joinedload(CharacterLevel.base_class),
                levels.selectinload(CharacterLevel.skill_ranks),
                levels.selectinload(CharacterLevel.feats),
                levels.selectinload(CharacterLevel.traits),
                levels.selectinload(CharacterLevel.spells),
                selectinload(Character.class_memberships).joinedload(CharacterClass.base_class),
                selectinload(Character.racial_choices).joinedload(CharacterRacialChoice.ability),
                selectinload(Character.class_options),
                selectinload(Character.class_ability_weapon_choices),
                selectinload(Character.companion_tricks),
                selectinload(Character.languages),
                *play_state_options(Character),
            )
        )
    )
