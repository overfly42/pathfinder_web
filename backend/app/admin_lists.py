"""Registry and operations behind the admin "Auswahllisten" page (roadmap
slice 11): catalogs whose entries players pick by name, extendable from the
UI so every pick gets a stable UUID a later handler can key off.

A further list is one `ChoiceList` entry in `CHOICE_LISTS`, not a new page or
endpoint. Every write goes to the database **and** the list's seed JSON
(`fixtures/seed/...`), so admin additions end up in git, in the test database
and survive a re-seed instead of drifting from the fixtures. That write-back
is only acceptable because the app runs locally and its owner is the
developer (see roadmap slice 11).

Ids of new entries are `uuid5(list namespace, "<parent id>|<name>")` — the
same deterministic style as the importer-built seeds. A rename keeps the id,
so a later entry that happens to reuse an old name gets a counter suffix in
its uuid5 input instead of colliding.
"""

import json
import os
import tempfile
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import BaseSkill, BaseSkillSpecialization, Character, CharacterLevel, CharacterSkillRank

SEED_DIR = Path(__file__).resolve().parent / "fixtures" / "seed"


class ChoiceListError(ValueError):
    """A request the list can't accept; `status` is the HTTP status the router answers with."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class FreeTextSource:
    """Where players typed a value instead of picking a catalog entry: rows of
    `model` carry the text in `text_column`, the parent in `parent_column` and
    the catalog id in `id_column` (exactly one of text/id is set)."""

    model: type
    parent_column: str
    text_column: str
    id_column: str


@dataclass(frozen=True)
class ChoiceList:
    key: str
    label: str
    parent_label: str
    model: type
    seed_file: str
    parent_column: str
    id_namespace: uuid.UUID
    # The parents an entry may hang under, as (id, name), in display order.
    parents: Callable[[Session], list[tuple[uuid.UUID, str]]]
    free_text: FreeTextSource | None = None


def _specialization_skills(db: Session) -> list[tuple[uuid.UUID, str]]:
    skills = db.scalars(select(BaseSkill).where(BaseSkill.has_specialization).order_by(BaseSkill.name))
    return [(skill.id, skill.name) for skill in skills]


CHOICE_LISTS: dict[str, ChoiceList] = {
    entry.key: entry
    for entry in [
        ChoiceList(
            key="skill_specializations",
            label="Fertigkeits-Spezialisierungen",
            parent_label="Fertigkeit",
            model=BaseSkillSpecialization,
            seed_file="base_skill_specializations.json",
            parent_column="skill_id",
            id_namespace=uuid.UUID("5b1e0c7a-3f2d-4c8e-9a6b-7d4f2e1c0b9a"),
            parents=_specialization_skills,
            free_text=FreeTextSource(
                model=CharacterSkillRank,
                parent_column="skill_id",
                text_column="custom_specialization",
                id_column="specialization_id",
            ),
        ),
    ]
}


def get_choice_list(key: str) -> ChoiceList:
    choice_list = CHOICE_LISTS.get(key)
    if choice_list is None:
        raise ChoiceListError(f"unknown choice list {key!r}", status=404)
    return choice_list


# --- seed file -------------------------------------------------------------


def _read_seed(seed_dir: Path, choice_list: ChoiceList) -> list[dict]:
    return json.loads((seed_dir / choice_list.seed_file).read_text(encoding="utf-8"))


def _write_seed(seed_dir: Path, choice_list: ChoiceList, rows: list[dict]) -> None:
    """Atomic replace, same formatting the seed files already use (2-space
    indent, raw umlauts, trailing newline) so a git diff shows only the row."""
    path = seed_dir / choice_list.seed_file
    content = json.dumps(rows, indent=2, ensure_ascii=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as tmp:
            tmp.write(content)
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


# --- reads -----------------------------------------------------------------


def list_entries(db: Session, choice_list: ChoiceList) -> dict:
    parents = choice_list.parents(db)
    rows = db.scalars(select(choice_list.model).order_by(choice_list.model.name)).all()
    return {
        "key": choice_list.key,
        "label": choice_list.label,
        "parentLabel": choice_list.parent_label,
        "parents": [{"id": str(parent_id), "name": name} for parent_id, name in parents],
        "entries": [
            {"id": str(row.id), "parentId": str(getattr(row, choice_list.parent_column)), "name": row.name}
            for row in rows
        ],
        "hasFreeText": choice_list.free_text is not None,
    }


def list_free_text(db: Session, choice_list: ChoiceList) -> list[dict]:
    """Every distinct typed value, with how many rows and which characters use it."""
    source = choice_list.free_text
    if source is None:
        return []
    parent_col = getattr(source.model, source.parent_column)
    text_col = getattr(source.model, source.text_column)
    parent_names = dict(choice_list.parents(db))
    rows = db.execute(
        select(parent_col, text_col, Character.name, func.count())
        .join(CharacterLevel, CharacterLevel.id == source.model.level_id)
        .join(Character, Character.id == CharacterLevel.character_id)
        .where(text_col.is_not(None))
        .group_by(parent_col, text_col, Character.name)
    ).all()
    grouped: dict[tuple[uuid.UUID, str], dict] = {}
    for parent_id, text, character_name, count in rows:
        item = grouped.setdefault(
            (parent_id, text),
            {
                "parentId": str(parent_id),
                "parentName": parent_names.get(parent_id, "?"),
                "text": text,
                "rowCount": 0,
                "characters": [],
            },
        )
        item["rowCount"] += count
        item["characters"].append(character_name)
    for item in grouped.values():
        item["characters"].sort()
    return sorted(grouped.values(), key=lambda item: (item["parentName"], item["text"].casefold()))


# --- writes ----------------------------------------------------------------


def _clean_name(name: str) -> str:
    cleaned = " ".join(name.split())
    if not cleaned:
        raise ChoiceListError("name must not be blank")
    return cleaned


def _check_parent(db: Session, choice_list: ChoiceList, parent_id: uuid.UUID) -> None:
    if parent_id not in dict(choice_list.parents(db)):
        raise ChoiceListError(f"{choice_list.parent_label} {parent_id} cannot hold entries of this list")


def _find_by_name(db: Session, choice_list: ChoiceList, parent_id: uuid.UUID, name: str):
    model = choice_list.model
    return db.scalars(
        select(model).where(
            getattr(model, choice_list.parent_column) == parent_id,
            func.lower(model.name) == name.casefold(),
        )
    ).first()


def _new_id(db: Session, choice_list: ChoiceList, parent_id: uuid.UUID, name: str) -> uuid.UUID:
    base = f"{parent_id}|{name}"
    candidate = uuid.uuid5(choice_list.id_namespace, base)
    counter = 2
    while db.get(choice_list.model, candidate) is not None:
        candidate = uuid.uuid5(choice_list.id_namespace, f"{base}|{counter}")
        counter += 1
    return candidate


def _entry_dict(choice_list: ChoiceList, row) -> dict:
    return {"id": str(row.id), "parentId": str(getattr(row, choice_list.parent_column)), "name": row.name}


def _add(db: Session, seed_dir: Path, choice_list: ChoiceList, parent_id: uuid.UUID, name: str):
    """Insert into the session and the seed file; the caller commits."""
    row_id = _new_id(db, choice_list, parent_id, name)
    row = choice_list.model(id=row_id, name=name, **{choice_list.parent_column: parent_id})
    db.add(row)
    db.flush()
    seed_rows = _read_seed(seed_dir, choice_list)
    seed_rows.append({"id": str(row_id), choice_list.parent_column: str(parent_id), "name": name})
    _write_seed(seed_dir, choice_list, seed_rows)
    return row


def add_entry(db: Session, seed_dir: Path, choice_list: ChoiceList, parent_id: uuid.UUID, name: str) -> dict:
    name = _clean_name(name)
    _check_parent(db, choice_list, parent_id)
    if _find_by_name(db, choice_list, parent_id, name) is not None:
        raise ChoiceListError(f"{name!r} already exists", status=409)
    row = _add(db, seed_dir, choice_list, parent_id, name)
    db.commit()
    return _entry_dict(choice_list, row)


def rename_entry(db: Session, seed_dir: Path, choice_list: ChoiceList, entry_id: uuid.UUID, name: str) -> dict:
    name = _clean_name(name)
    row = db.get(choice_list.model, entry_id)
    if row is None:
        raise ChoiceListError(f"entry {entry_id} not found", status=404)
    parent_id = getattr(row, choice_list.parent_column)
    clash = _find_by_name(db, choice_list, parent_id, name)
    if clash is not None and clash.id != row.id:
        raise ChoiceListError(f"{name!r} already exists", status=409)
    row.name = name
    db.flush()
    seed_rows = _read_seed(seed_dir, choice_list)
    for seed_row in seed_rows:
        if seed_row["id"] == str(entry_id):
            seed_row["name"] = name
            break
    else:
        seed_rows.append({"id": str(entry_id), choice_list.parent_column: str(parent_id), "name": name})
    _write_seed(seed_dir, choice_list, seed_rows)
    db.commit()
    return _entry_dict(choice_list, row)


def promote_free_text(
    db: Session,
    seed_dir: Path,
    choice_list: ChoiceList,
    parent_id: uuid.UUID,
    text: str,
    *,
    target_id: uuid.UUID | None = None,
    name: str | None = None,
) -> dict:
    """Turn a typed value into a catalog entry and rewrite every row using it,
    in one transaction. Either onto an existing entry (`target_id`, e.g. the
    typo "Schmid" onto "Schmied") or onto a new one named `name` (default: the
    text itself; reused if an entry of that name already exists).

    A level that already holds a row for the target entry gets the free-text
    row's ranks added to it instead (the unique constraint allows only one
    row per level and specialization); totals on the sheet don't change."""
    source = choice_list.free_text
    if source is None:
        raise ChoiceListError(f"{choice_list.key} has no free-text values to promote")
    _check_parent(db, choice_list, parent_id)

    model = source.model
    parent_col = getattr(model, source.parent_column)
    text_col = getattr(model, source.text_column)
    id_col = getattr(model, source.id_column)
    affected = db.scalars(select(model).where(parent_col == parent_id, text_col == text)).all()
    if not affected:
        raise ChoiceListError(f"no free-text value {text!r} found", status=404)

    if target_id is not None:
        target = db.get(choice_list.model, target_id)
        if target is None or getattr(target, choice_list.parent_column) != parent_id:
            raise ChoiceListError(f"entry {target_id} not found for this {choice_list.parent_label}", status=404)
        created = False
    else:
        entry_name = _clean_name(name if name is not None else text)
        target = _find_by_name(db, choice_list, parent_id, entry_name)
        created = target is None
        if created:
            target = _add(db, seed_dir, choice_list, parent_id, entry_name)

    merged = 0
    for row in affected:
        existing = db.scalars(
            select(model).where(model.level_id == row.level_id, parent_col == parent_id, id_col == target.id)
        ).first()
        if existing is not None:
            existing.ranks += row.ranks
            db.delete(row)
            merged += 1
        else:
            setattr(row, source.id_column, target.id)
            setattr(row, source.text_column, None)
    db.commit()
    return {"entry": _entry_dict(choice_list, target), "created": created, "rewritten": len(affected), "merged": merged}
