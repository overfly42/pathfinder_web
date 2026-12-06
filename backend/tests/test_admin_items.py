"""Admin item catalog (`app/admin_items.py`): creating and editing `BaseItem`
rows, written to the database and to a temporary copy of `base_items.json`."""

import json
import shutil
from collections.abc import Generator
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import admin_lists
from app.main import app
from app.models import BaseItem
from app.routers.admin import get_seed_dir

ITEMS = "/api/admin/items"
SEED_FILE = "base_items.json"


@pytest.fixture
def seed_dir(tmp_path: Path) -> Generator[Path, None, None]:
    shutil.copy(admin_lists.SEED_DIR / SEED_FILE, tmp_path / SEED_FILE)
    app.dependency_overrides[get_seed_dir] = lambda: tmp_path
    try:
        yield tmp_path
    finally:
        app.dependency_overrides.pop(get_seed_dir, None)


def _seed_row(seed_dir: Path, item_id: str) -> dict | None:
    rows = json.loads((seed_dir / SEED_FILE).read_text(encoding="utf-8"))
    return next((row for row in rows if row["id"] == item_id), None)


def _item(db_session: Session, name: str) -> BaseItem:
    return db_session.scalars(select(BaseItem).where(BaseItem.name == name)).one()


def test_fields_describe_categories_and_choices(client: TestClient) -> None:
    body = client.get(f"{ITEMS}/fields").json()
    assert {"value": "weapon", "label": "Waffe"} in body["categories"]
    hands = next(f for f in body["fields"] if f["key"] == "hands")
    assert hands["categories"] == ["weapon"]
    assert {o["value"] for o in hands["options"]} == {"one", "two"}
    slot = next(f for f in body["fields"] if f["key"] == "slot")
    assert {"value": "ring", "label": "Ring"} in slot["options"]


def test_list_contains_catalog(client: TestClient) -> None:
    items = client.get(ITEMS).json()
    plate = next(i for i in items if i["name"] == "Plattenpanzer")
    assert plate["category"] == "armor"
    assert plate["ac_bonus"] == 8


def test_create_writes_db_and_seed(client: TestClient, db_session: Session, seed_dir: Path) -> None:
    response = client.post(
        ITEMS,
        json={
            "name": "  Testklinge  ",
            "category": "weapon",
            "price": "12,5",
            "weapon_type": "martial",
            "hands": "one",
            "damage_medium": "1W8",
            "is_light": False,
            "description": "",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["name"] == "Testklinge"
    assert body["price"] == 12.5

    row = db_session.get(BaseItem, UUID(body["id"]))
    assert row.hands == "one" and row.description is None
    seed = _seed_row(seed_dir, body["id"])
    assert seed == {
        "id": body["id"],
        "name": "Testklinge",
        "category": "weapon",
        "price": 12.5,
        "weapon_type": "martial",
        "hands": "one",
        "is_light": False,
        "damage_medium": "1W8",
    }
    # The new item is pickable through the normal catalog endpoint.
    assert "Testklinge" in {i["name"] for i in client.get("/api/items").json()}


def test_create_rejects_duplicates_and_bad_values(client: TestClient, seed_dir: Path) -> None:
    assert client.post(ITEMS, json={"name": "plattenpanzer", "category": "armor", "price": 1}).status_code == 409
    assert client.post(ITEMS, json={"name": "X", "category": "nope", "price": 1}).status_code == 400
    assert client.post(ITEMS, json={"name": "X", "category": "weapon"}).status_code == 400
    assert client.post(ITEMS, json={"name": "X", "category": "weapon", "price": -1}).status_code == 400
    assert client.post(ITEMS, json={"name": "X", "category": "weapon", "price": 1, "hands": "three"}).status_code == 400
    assert client.post(ITEMS, json={"name": "X", "category": "armor", "price": 1, "ac_bonus": 1.5}).status_code == 400
    assert client.post(ITEMS, json={"name": "X", "category": "armor", "price": 1, "colour": "red"}).status_code == 400
    assert client.post(ITEMS, json={"name": " ", "category": "armor", "price": 1}).status_code == 400


def test_update_changes_only_given_fields(client: TestClient, db_session: Session, seed_dir: Path) -> None:
    plate = _item(db_session, "Plattenpanzer")
    item_id = str(plate.id)
    before = _seed_row(seed_dir, item_id)

    response = client.patch(f"{ITEMS}/{item_id}", json={"price": 650, "max_dex_bonus": None, "name": "Plattenpanzer (neu)"})
    assert response.status_code == 200, response.text

    db_session.refresh(plate)
    assert (plate.name, plate.price, plate.max_dex_bonus, plate.ac_bonus) == ("Plattenpanzer (neu)", 650, None, 8)
    seed = _seed_row(seed_dir, item_id)
    # The cleared key stays as explicit null, so a re-seed clears it too; key order is kept.
    assert seed["max_dex_bonus"] is None
    assert list(seed) == list(before)
    assert seed["description"] == before["description"]


def test_update_rename_clash_and_missing(client: TestClient, db_session: Session, seed_dir: Path) -> None:
    plate = _item(db_session, "Plattenpanzer")
    assert client.patch(f"{ITEMS}/{plate.id}", json={"name": "Ritterrüstung"}).status_code == 409
    assert client.patch(f"{ITEMS}/{plate.id}", json={"price": None}).status_code == 400
    assert client.patch(f"{ITEMS}/00000000-0000-0000-0000-000000000000", json={"price": 1}).status_code == 404
    # A case-only rename of the item itself is fine.
    assert client.patch(f"{ITEMS}/{plate.id}", json={"name": "PLATTENPANZER"}).status_code == 200
