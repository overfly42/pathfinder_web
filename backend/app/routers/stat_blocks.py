"""The printed stat block of an imported monster (roadmap slice 14 step 5)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Character, CharacterStatBlock
from ..schemas.character import StatBlockCorrection
from ..sheet import build_character_sheet
from ..stat_blocks import set_correction, stat_block_payload

router = APIRouter(prefix="/api/characters/{character_id}/stat-block", tags=["stat blocks"])


def _stat_block(character_id: UUID, db: Annotated[Session, Depends(get_db)]) -> CharacterStatBlock:
    block = db.scalar(select(CharacterStatBlock).where(CharacterStatBlock.character_id == character_id))
    if block is None:
        raise HTTPException(status_code=404, detail="Character has no stat block")
    return block


@router.get("")
def get_stat_block(
    character_id: UUID,
    block: Annotated[CharacterStatBlock, Depends(_stat_block)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    """An imported monster's printed stat block next to the calculated values."""
    return stat_block_payload(block, build_character_sheet(db.get(Character, character_id), db))


@router.put("/corrections", status_code=204)
def correct_stat_block_value(
    body: StatBlockCorrection,
    block: Annotated[CharacterStatBlock, Depends(_stat_block)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    try:
        set_correction(block, body.key, body.value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"Can't correct '{body.key}'") from exc
    db.commit()
