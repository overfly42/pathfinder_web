"""Admin endpoints (roadmap slice 11). No role check on purpose: the app runs
only locally while its owner plays, so `/admin` is a plain route (decided
2026-11-13; a role comes with real auth, see todos.md "Auth-/Login-Flow")."""

from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import admin_items, admin_lists
from ..admin_lists import ChoiceList, ChoiceListError
from ..db import get_db

router = APIRouter(prefix="/api/admin", tags=["admin"])


def get_seed_dir() -> Path:
    """Where admin writes land; tests override this with a temporary copy so
    they never touch the real fixtures."""
    return admin_lists.SEED_DIR


DbSession = Annotated[Session, Depends(get_db)]
SeedDir = Annotated[Path, Depends(get_seed_dir)]


def _choice_list(key: str) -> ChoiceList:
    try:
        return admin_lists.get_choice_list(key)
    except ChoiceListError as error:
        raise HTTPException(status_code=error.status, detail=str(error)) from error


ChoiceListDep = Annotated[ChoiceList, Depends(_choice_list)]


class EntryCreate(BaseModel):
    # None for a flat list without parents (languages).
    parent_id: UUID | None = None
    name: str


class EntryRename(BaseModel):
    name: str


class FreeTextPromote(BaseModel):
    parent_id: UUID
    text: str
    # Map onto an existing entry, or create one named `name` (default: `text`).
    target_id: UUID | None = None
    name: str | None = None


def _run(action):
    try:
        return action()
    except ChoiceListError as error:
        raise HTTPException(status_code=error.status, detail=str(error)) from error


@router.get("/lists")
def list_choice_lists() -> list[dict]:
    return [{"key": entry.key, "label": entry.label} for entry in admin_lists.CHOICE_LISTS.values()]


@router.get("/lists/{key}")
def get_choice_list(choice_list: ChoiceListDep, db: DbSession) -> dict:
    return admin_lists.list_entries(db, choice_list)


@router.get("/lists/{key}/free-text")
def get_free_text(choice_list: ChoiceListDep, db: DbSession) -> list[dict]:
    return admin_lists.list_free_text(db, choice_list)


@router.post("/lists/{key}/entries", status_code=201)
def create_entry(body: EntryCreate, choice_list: ChoiceListDep, db: DbSession, seed_dir: SeedDir) -> dict:
    return _run(lambda: admin_lists.add_entry(db, seed_dir, choice_list, body.parent_id, body.name))


@router.patch("/lists/{key}/entries/{entry_id}")
def rename_entry(entry_id: UUID, body: EntryRename, choice_list: ChoiceListDep, db: DbSession, seed_dir: SeedDir) -> dict:
    return _run(lambda: admin_lists.rename_entry(db, seed_dir, choice_list, entry_id, body.name))


@router.post("/lists/{key}/free-text/promote")
def promote_free_text(body: FreeTextPromote, choice_list: ChoiceListDep, db: DbSession, seed_dir: SeedDir) -> dict:
    return _run(
        lambda: admin_lists.promote_free_text(
            db, seed_dir, choice_list, body.parent_id, body.text, target_id=body.target_id, name=body.name
        )
    )


# --- item catalog (`app/admin_items.py`) ------------------------------------
# Bodies are plain dicts of column -> value: `admin_items.ITEM_FIELDS` is the
# one place that knows the editable columns and validates them, so a pydantic
# mirror here would only be a second list to keep in sync.


@router.get("/items/fields")
def get_item_fields() -> dict:
    return admin_items.describe_fields()


@router.get("/items")
def list_items(db: DbSession) -> list[dict]:
    return admin_items.list_items(db)


@router.post("/items", status_code=201)
def create_item(body: dict, db: DbSession, seed_dir: SeedDir) -> dict:
    return _run(lambda: admin_items.create_item(db, seed_dir, body))


@router.patch("/items/{item_id}")
def update_item(item_id: UUID, body: dict, db: DbSession, seed_dir: SeedDir) -> dict:
    return _run(lambda: admin_items.update_item(db, seed_dir, item_id, body))
