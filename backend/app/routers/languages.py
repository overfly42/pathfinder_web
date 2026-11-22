"""A character's languages (roadmap slice 12, `app/languages.py`)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import languages
from ..db import get_db
from ..models import BaseLanguage, Character

router = APIRouter(tags=["languages"])

DbSession = Annotated[Session, Depends(get_db)]


class LanguageChoice(BaseModel):
    slot: str
    language_id: UUID


def _character(character_id: UUID, db: Session) -> Character:
    character = db.get(Character, character_id)
    if character is None:
        raise HTTPException(status_code=404, detail="Character not found")
    return character


def _run(action):
    try:
        return action()
    except languages.LanguageError as error:
        raise HTTPException(status_code=error.status, detail=str(error)) from error


@router.get("/api/languages")
def list_languages(db: DbSession) -> list[dict]:
    rows = db.scalars(select(BaseLanguage).order_by(BaseLanguage.name))
    return [{"id": str(row.id), "name": row.name, "isSecret": row.is_secret, "source": row.source} for row in rows]


@router.get("/api/characters/{character_id}/languages")
def get_character_languages(character_id: UUID, db: DbSession) -> dict:
    return languages.build_languages(db, _character(character_id, db))


@router.post("/api/characters/{character_id}/languages")
def choose_character_language(character_id: UUID, body: LanguageChoice, db: DbSession) -> dict:
    character = _character(character_id, db)
    return _run(lambda: languages.choose_language(db, character, body.slot, body.language_id))


@router.delete("/api/characters/{character_id}/languages/{language_id}")
def remove_character_language(character_id: UUID, language_id: UUID, db: DbSession) -> dict:
    character = _character(character_id, db)
    return _run(lambda: languages.remove_language(db, character, language_id))
