"""Admin "Auswahllisten" (roadmap slice 11, `app/admin_lists.py`): adding and
renaming catalog entries (written to DB and seed JSON) and promoting typed
free-text specializations into catalog entries."""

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
from app.models import BaseSkill, CharacterLevel, CharacterSkillRank
from app.routers.admin import get_seed_dir
from test_armor import _character

LIST = "/api/admin/lists/skill_specializations"
SEED_FILE = "base_skill_specializations.json"


@pytest.fixture
def seed_dir(tmp_path: Path) -> Generator[Path, None, None]:
    """A copy of the seed file, so tests never write the real fixtures."""
    shutil.copy(admin_lists.SEED_DIR / SEED_FILE, tmp_path / SEED_FILE)
    app.dependency_overrides[get_seed_dir] = lambda: tmp_path
    try:
        yield tmp_path
    finally:
        app.dependency_overrides.pop(get_seed_dir, None)


def _seed_rows(seed_dir: Path) -> list[dict]:
    return json.loads((seed_dir / SEED_FILE).read_text(encoding="utf-8"))


def _skill_id(db_session: Session, name: str) -> UUID:
    return db_session.scalars(select(BaseSkill).where(BaseSkill.name == name)).one().id


def _free_text_ranks(client: TestClient, db_session: Session, skill: str, text: str, ranks: int = 1) -> str:
    character_id = _character(client, db_session, "Kämpfer")
    level = db_session.scalars(select(CharacterLevel).where(CharacterLevel.character_id == UUID(character_id))).first()
    db_session.add(
        CharacterSkillRank(level_id=level.id, skill_id=_skill_id(db_session, skill), custom_specialization=text, ranks=ranks)
    )
    db_session.flush()
    return character_id


def _skill_value(client: TestClient, character_id: str, label: str) -> str:
    sheet = client.get(f"/api/characters/{character_id}").json()
    return next(s["value"] for s in sheet["skills"] if s["label"] == label)


def test_registry_lists_specializations_with_their_skills(client: TestClient, seed_dir: Path) -> None:
    assert {"key": "skill_specializations", "label": "Fertigkeits-Spezialisierungen"} in client.get(
        "/api/admin/lists"
    ).json()
    body = client.get(LIST).json()
    assert {p["name"] for p in body["parents"]} >= {"Handwerk", "Beruf", "Auftreten"}
    assert "Klettern" not in {p["name"] for p in body["parents"]}
    assert "Seemann" in {e["name"] for e in body["entries"]}
    assert client.get("/api/admin/lists/nope").status_code == 404


def test_add_entry_writes_db_and_seed_file(client: TestClient, db_session: Session, seed_dir: Path) -> None:
    handwerk = str(_skill_id(db_session, "Handwerk"))
    response = client.post(f"{LIST}/entries", json={"parent_id": handwerk, "name": "  Bögen "})
    assert response.status_code == 201, response.text
    entry = response.json()
    assert entry["name"] == "Bögen"

    assert entry in client.get(LIST).json()["entries"]
    assert {"id": entry["id"], "skill_id": handwerk, "name": "Bögen"} in _seed_rows(seed_dir)
    assert "Bögen" in (seed_dir / SEED_FILE).read_text(encoding="utf-8")  # raw umlaut, like the other seeds
    # The creation/level-up wizards' picker sees it right away.
    assert any(s["id"] == entry["id"] for s in client.get("/api/skills/specializations").json())

    # Same name (any case) twice is a conflict; a skill without specializations is rejected.
    assert client.post(f"{LIST}/entries", json={"parent_id": handwerk, "name": "bögen"}).status_code == 409
    klettern = str(_skill_id(db_session, "Klettern"))
    assert client.post(f"{LIST}/entries", json={"parent_id": klettern, "name": "Fels"}).status_code == 400
    assert client.post(f"{LIST}/entries", json={"parent_id": handwerk, "name": "  "}).status_code == 400


def test_rename_keeps_the_id_and_updates_the_seed_row(client: TestClient, db_session: Session, seed_dir: Path) -> None:
    handwerk = str(_skill_id(db_session, "Handwerk"))
    entry = client.post(f"{LIST}/entries", json={"parent_id": handwerk, "name": "Schmid"}).json()

    renamed = client.patch(f"{LIST}/entries/{entry['id']}", json={"name": "Waffenschmied"})
    assert renamed.status_code == 200, renamed.text
    assert renamed.json() == {**entry, "name": "Waffenschmied"}
    assert [r["name"] for r in _seed_rows(seed_dir) if r["id"] == entry["id"]] == ["Waffenschmied"]

    # Re-adding the old name doesn't collide with the renamed row's uuid5.
    again = client.post(f"{LIST}/entries", json={"parent_id": handwerk, "name": "Schmid"})
    assert again.status_code == 201 and again.json()["id"] != entry["id"]

    assert client.patch(f"{LIST}/entries/{entry['id']}", json={"name": "Schmied"}).status_code == 409


def test_promote_free_text_to_new_entry(client: TestClient, db_session: Session, seed_dir: Path) -> None:
    character_id = _free_text_ranks(client, db_session, "Beruf", "Fallensteller", ranks=1)
    before = _skill_value(client, character_id, "Beruf (Fallensteller)")

    free_text = client.get(f"{LIST}/free-text").json()
    item = next(f for f in free_text if f["text"] == "Fallensteller")
    assert item["parentName"] == "Beruf" and item["rowCount"] == 1 and len(item["characters"]) == 1

    response = client.post(f"{LIST}/free-text/promote", json={"parent_id": item["parentId"], "text": "Fallensteller"})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["created"] and result["rewritten"] == 1 and result["merged"] == 0
    assert result["entry"]["name"] == "Fallensteller"
    assert any(r["id"] == result["entry"]["id"] for r in _seed_rows(seed_dir))

    rank = db_session.scalars(
        select(CharacterSkillRank).where(CharacterSkillRank.specialization_id == UUID(result["entry"]["id"]))
    ).one()
    assert rank.custom_specialization is None
    assert "Fallensteller" not in {f["text"] for f in client.get(f"{LIST}/free-text").json()}
    assert _skill_value(client, character_id, "Beruf (Fallensteller)") == before


def test_promote_onto_existing_entry_merges_same_level_ranks(
    client: TestClient, db_session: Session, seed_dir: Path
) -> None:
    character_id = _free_text_ranks(client, db_session, "Handwerk", "Schmid", ranks=1)
    level = db_session.scalars(select(CharacterLevel).where(CharacterLevel.character_id == UUID(character_id))).first()
    handwerk = _skill_id(db_session, "Handwerk")
    schmied = next(e for e in client.get(LIST).json()["entries"] if e["name"] == "Schmied")
    db_session.add(
        CharacterSkillRank(level_id=level.id, skill_id=handwerk, specialization_id=UUID(schmied["id"]), ranks=1)
    )
    db_session.flush()
    seed_before = _seed_rows(seed_dir)

    response = client.post(
        f"{LIST}/free-text/promote",
        json={"parent_id": str(handwerk), "text": "Schmid", "target_id": schmied["id"]},
    )
    assert response.status_code == 200, response.text
    assert response.json()["created"] is False and response.json()["merged"] == 1
    assert _seed_rows(seed_dir) == seed_before  # mapping onto an existing entry adds nothing

    rows = db_session.scalars(
        select(CharacterSkillRank).where(CharacterSkillRank.level_id == level.id, CharacterSkillRank.skill_id == handwerk)
    ).all()
    assert [(r.specialization_id, r.custom_specialization, r.ranks) for r in rows] == [(UUID(schmied["id"]), None, 2)]


def test_promote_unknown_text_is_404(client: TestClient, db_session: Session, seed_dir: Path) -> None:
    handwerk = str(_skill_id(db_session, "Handwerk"))
    assert client.post(f"{LIST}/free-text/promote", json={"parent_id": handwerk, "text": "Gibtsnicht"}).status_code == 404
