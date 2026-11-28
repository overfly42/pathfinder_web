"""The database side of forms (roadmap slice 13): loads the catalog rows a
Gestalt needs and hands them to `rules/forms.py`, which stays pure
computation — the same split as `app/companions.py`/`app/languages.py`.

- `form_choices`: what a source offers right now (form spells × allowed
  creatures), for the activation picker and for validation.
- `validate_form_pick`: checks one pick at activation.
- `active_form`: the active Gestalt as a resolved `FormState`, for the
  sheet.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models.creature import BaseCreature, BaseFormSpellSize, BaseFormSpellTransfer
from .models.spell import BaseSpell
from .rules.context import CharacterContext
from .rules.forms import (
    FormCreature,
    FormSizeRow,
    FormSource,
    FormState,
    FormTransfer,
    active_form_effect,
    resolve_form,
)
from .rules.handlers import FORM_SOURCE_HANDLERS


def form_source(context: CharacterContext, source_id: UUID) -> FormSource | None:
    handler = FORM_SOURCE_HANDLERS.get(source_id)
    return handler(context) if handler is not None else None


def _allowed(db: Session, source: FormSource, spell_id: UUID) -> set[tuple[str, str]]:
    return {
        (row.creature_type, row.size)
        for row in db.scalars(select(BaseFormSpellSize).where(BaseFormSpellSize.spell_id == spell_id))
        if source.creature_types is None or row.creature_type in source.creature_types
    }


def form_choices(db: Session, context: CharacterContext, source_id: UUID) -> dict | None:
    """`{"durationRounds", "forms": [{"spellId", "spellName", "creatures":
    [{"key", "name", "size", "creatureType"}]}]}` for a form source, strongest
    spell first; `None` for an id that isn't a form source, or one that
    offers nothing yet (Druide below 4th level)."""
    source = form_source(context, source_id)
    if source is None:
        return None
    spells = {spell.id: spell for spell in db.scalars(select(BaseSpell).where(BaseSpell.id.in_(source.spell_ids)))}
    creatures = db.scalars(select(BaseCreature).order_by(BaseCreature.name)).all()
    forms = []
    for spell_id in reversed(source.spell_ids):
        allowed = _allowed(db, source, spell_id)
        forms.append(
            {
                "spellId": str(spell_id),
                "spellName": spells[spell_id].name if spell_id in spells else "",
                "creatures": [
                    {"key": str(c.id), "name": c.name, "size": c.size, "creatureType": c.creature_type}
                    for c in creatures
                    if (c.creature_type, c.size) in allowed
                ],
            }
        )
    return {"durationRounds": source.duration_rounds, "forms": forms}


def validate_form_pick(
    db: Session, context: CharacterContext, source_id: UUID, spell_id: UUID | None, creature_id: UUID | None
) -> str | None:
    """`None` if the pick is legal, else the reason. A form source needs both
    a spell and a creature; any other source neither."""
    source = form_source(context, source_id)
    if source is None:
        if spell_id is not None or creature_id is not None:
            return "This effect is not a form"
        return None
    if spell_id is None or creature_id is None:
        return "A form needs a form spell and a creature"
    if spell_id not in source.spell_ids:
        return "This form spell isn't available from this source"
    creature = db.get(BaseCreature, creature_id)
    if creature is None:
        return "Unknown creature"
    if (creature.creature_type, creature.size) not in _allowed(db, source, spell_id):
        return f"{creature.name} isn't allowed by this form spell"
    return None


def active_form(db: Session, context: CharacterContext) -> FormState | None:
    effect = active_form_effect(context)
    if effect is None or effect.creature is None or effect.form_spell_id is None:
        return None
    creature = effect.creature
    size_row = db.scalars(
        select(BaseFormSpellSize).where(
            BaseFormSpellSize.spell_id == effect.form_spell_id,
            BaseFormSpellSize.creature_type == creature.creature_type,
            BaseFormSpellSize.size == creature.size,
        )
    ).first()
    if size_row is None:
        return None
    transfers = db.scalars(select(BaseFormSpellTransfer).where(BaseFormSpellTransfer.spell_id == effect.form_spell_id))
    spell = db.get(BaseSpell, effect.form_spell_id)
    return resolve_form(
        FormCreature(
            name=creature.name,
            creature_type=creature.creature_type,
            size=creature.size,
            speeds=creature.speeds,
            natural_attacks=creature.natural_attacks,
            abilities={a.ability_id: a.range_m for a in creature.abilities},
        ),
        spell.name if spell else "",
        FormSizeRow(size_row.creature_type, size_row.size, size_row.ability_modifiers, size_row.natural_armor),
        [FormTransfer(t.speed_mode, t.ability_id, t.max_range_m, t.fly_maneuverability) for t in transfers],
        # The source decides: Tiergestalt is a class ability, a cast form a
        # spell.
        is_tiergestalt=effect.source_type == "class_ability",
    )
