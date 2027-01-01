"""Language catalog (roadmap slice 12, first step): the seeded PRD data and
the language list on the admin page (a flat choice list without parents)."""

import json
import shutil
import uuid
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import admin_lists
from app.main import app
from app.models import (
    BaseClassAbilityLanguage,
    BaseLanguage,
    BaseRace,
    BaseRaceAbility,
    BaseRaceAbilityLanguage,
    BaseRaceLanguage,
)
from app.models.language import LANGUAGE_KINDS
from app.routers.admin import get_seed_dir

LIST = "/api/admin/lists/languages"
SEED_FILE = "base_languages.json"


def _race_languages(db_session: Session, race_name: str) -> dict[str, set[str]]:
    rows = db_session.execute(
        select(BaseRaceLanguage.kind, BaseLanguage.name)
        .join(BaseLanguage, BaseLanguage.id == BaseRaceLanguage.language_id)
        .join(BaseRace, BaseRace.id == BaseRaceLanguage.race_id)
        .where(BaseRace.name == race_name, BaseRace.companion_kind.is_(None))
    ).all()
    result: dict[str, set[str]] = {"standard": set(), "bonus_option": set()}
    for kind, name in rows:
        result[kind].add(name)
    return result


def test_catalog_holds_prd_languages(db_session: Session) -> None:
    languages = {row.name: row for row in db_session.scalars(select(BaseLanguage))}
    assert {"Gemeinsprache", "Elfisch", "Gnoll", "Felin", "Druidisch"} <= set(languages)
    assert languages["Druidisch"].is_secret
    assert not languages["Gemeinsprache"].is_secret


def test_race_languages_follow_the_prd(db_session: Session) -> None:
    elf = _race_languages(db_session, "Elf")
    assert elf["standard"] == {"Gemeinsprache", "Elfisch"}
    assert elf["bonus_option"] == {"Celestisch", "Drakonisch", "Gnoll", "Gnomisch", "Goblinisch", "Orkisch", "Sylvanisch"}
    assert _race_languages(db_session, "Katzenvolk")["standard"] == {"Felin", "Gemeinsprache"}

    mensch = db_session.scalars(select(BaseRace).where(BaseRace.name == "Mensch")).one()
    assert mensch.any_bonus_language
    assert _race_languages(db_session, "Mensch") == {"standard": {"Gemeinsprache"}, "bonus_option": set()}
    elf_race = db_session.scalars(select(BaseRace).where(BaseRace.name == "Elf")).one()
    assert not elf_race.any_bonus_language


def test_every_player_race_but_goblin_speaks_gemeinsprache(db_session: Session) -> None:
    goblin = _race_languages(db_session, "Goblin")
    assert goblin["standard"] == {"Goblinisch"}
    assert "Gemeinsprache" in goblin["bonus_option"]
    for race in db_session.scalars(
        select(BaseRace).where(BaseRace.companion_kind.is_(None), BaseRace.name != "Goblin")
    ):
        assert "Gemeinsprache" in _race_languages(db_session, race.name)["standard"], race.name


def test_traits_and_class_abilities_carry_language_rows(db_session: Session) -> None:
    spross = db_session.execute(
        select(BaseRaceAbilityLanguage.kind, BaseLanguage.name)
        .join(BaseLanguage, BaseLanguage.id == BaseRaceAbilityLanguage.language_id)
        .join(BaseRaceAbility, BaseRaceAbility.id == BaseRaceAbilityLanguage.ability_id)
        .where(BaseRaceAbility.name == "Spross der Menschheit")
    ).all()
    assert spross == [("removes", "Celestisch")]

    druidisch = db_session.scalars(select(BaseLanguage).where(BaseLanguage.name == "Druidisch")).one()
    standard_grants = db_session.scalars(
        select(BaseClassAbilityLanguage).where(
            BaseClassAbilityLanguage.language_id == druidisch.id, BaseClassAbilityLanguage.kind == "standard"
        )
    ).all()
    assert len(standard_grants) == 2  # Druide and Sekundärklasse Druide

    kinds = {
        row.kind
        for model in (BaseRaceLanguage, BaseRaceAbilityLanguage, BaseClassAbilityLanguage)
        for row in db_session.scalars(select(model))
    }
    assert kinds <= set(LANGUAGE_KINDS)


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


def test_admin_lists_languages_as_flat_list(client: TestClient, seed_dir: Path) -> None:
    assert {"key": "languages", "label": "Sprachen"} in client.get("/api/admin/lists").json()
    body = client.get(LIST).json()
    assert body["parents"] == []
    assert body["hasFreeText"] is False
    assert {"Gemeinsprache", "Felin"} <= {entry["name"] for entry in body["entries"]}
    assert all(entry["parentId"] is None for entry in body["entries"])


def test_admin_adds_and_renames_language(client: TestClient, db_session: Session, seed_dir: Path) -> None:
    response = client.post(f"{LIST}/entries", json={"name": " Tien "})
    assert response.status_code == 201, response.text
    entry = response.json()
    assert entry == {"id": entry["id"], "parentId": None, "name": "Tien"}

    row = db_session.get(BaseLanguage, uuid.UUID(entry["id"]))
    assert row is not None and not row.is_secret and row.source == "Verwaltung"
    assert {"id": entry["id"], "name": "Tien", "is_secret": False, "source": "Verwaltung"} in _seed_rows(seed_dir)

    assert client.post(f"{LIST}/entries", json={"name": "gemeinsprache"}).status_code == 409
    gemeinsprache = next(e for e in client.get(LIST).json()["entries"] if e["name"] == "Gemeinsprache")
    assert client.post(f"{LIST}/entries", json={"parent_id": gemeinsprache["id"], "name": "X"}).status_code == 400

    renamed = client.patch(f"{LIST}/entries/{entry['id']}", json={"name": "Tien (Hochsprache)"})
    assert renamed.status_code == 200, renamed.text
    names = {row["name"] for row in _seed_rows(seed_dir)}
    assert "Tien (Hochsprache)" in names and "Tien" not in names
