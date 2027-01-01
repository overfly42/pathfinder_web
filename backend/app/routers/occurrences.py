"""One NPC or monster in a campaign (`app/occurrences.py`): its sheet, and
every endpoint of a character's play (`characters.py`'s `play_router`)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..occurrences import Occurrence, get_occurrence
from ..sheet import build_character_sheet
from .characters import play_router

router = APIRouter(prefix="/api/occurrences/{occurrence_id}", tags=["occurrences"])
router.include_router(play_router)


@router.get("")
def get_occurrence_sheet(
    occurrence: Annotated[Occurrence, Depends(get_occurrence)], db: Annotated[Session, Depends(get_db)]
) -> dict:
    return build_character_sheet(occurrence, db)
