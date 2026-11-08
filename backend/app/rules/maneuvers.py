"""Situational combat-maneuver reminders on the sheet's KMB entry — bonuses
that only apply to one maneuver or against some targets, so they can't be
folded into the displayed value (same reasoning as `SkillNote`).

`CMB_NOTE_HANDLERS` is keyed by the granting ability's catalog id (race
ability, companion species ability, class ability) and gets the
character's displayed KMB, so the note can name the total.

Ergreifen (Monsterhandbuch, Allgemeine Monsterregeln): "Kreaturen mit dem
besonderen Angriff Ergreifen erhalten einen Bonus von +4 auf ihre
Kampfmanöverwürfe, mit denen sie einen Ringkampf beginnen und aufrecht
erhalten. Sofern es nicht anders angegeben ist, funktioniert Ergreifen
nur gegen Gegner, die mindestens eine Größenkategorie kleiner als die
angreifende Kreatur sind." """

from collections.abc import Callable, Iterable
from uuid import UUID

from .context import CharacterContext

ERGREIFEN = UUID("889478d8-5cd9-531d-a35e-a9b44cbdf0e0")
ERGREIFEN_BONUS = 4


def _fmt(value: int) -> str:
    return f"+{value}" if value >= 0 else str(value)


def _ergreifen(context: CharacterContext, cmb: int) -> str:
    del context
    return (
        f"Ergreifen: {_fmt(cmb + ERGREIFEN_BONUS)} ({_fmt(ERGREIFEN_BONUS)}) auf Kampfmanöverwürfe, um einen Ringkampf "
        "zu beginnen oder aufrechtzuerhalten; nur gegen mindestens eine Größenkategorie kleinere Gegner"
    )


CMB_NOTE_HANDLERS: dict[UUID, Callable[[CharacterContext, int], str]] = {
    ERGREIFEN: _ergreifen,
}


def cmb_notes(ability_ids: Iterable[UUID], context: CharacterContext, cmb: int) -> list[str]:
    return [CMB_NOTE_HANDLERS[ability_id](context, cmb) for ability_id in sorted(set(ability_ids), key=str)
            if ability_id in CMB_NOTE_HANDLERS]
