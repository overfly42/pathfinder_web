from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import BaseMaterial

router = APIRouter(prefix="/api/materials", tags=["materials"])


@router.get("")
def list_materials(db: Annotated[Session, Depends(get_db)]) -> list[dict]:
    """The special material catalog (`BaseMaterial`) for the gear dialog's
    material picker, filtered client-side by a gear entry's `materialKind`."""
    return [
        {
            "id": str(material.id),
            "name": material.name,
            "appliesTo": material.applies_to,
            "restrictionNote": material.restriction_note,
            "countsAsMasterwork": material.counts_as_masterwork,
            "priceModifiers": material.price_modifiers,
            "description": material.description,
        }
        for material in db.scalars(select(BaseMaterial).order_by(BaseMaterial.name)).all()
    ]
