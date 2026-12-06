"""Admin item catalog (`/admin`, "Gegenstände"): create and edit `BaseItem`
rows from the UI, same write-back rule as the choice lists in
`admin_lists.py` — every write goes to the database **and**
`fixtures/seed/base_items.json`, so an admin edit lands in git, in the test
database and survives a re-seed.

`ITEM_FIELDS` is the single description of what is editable: type, allowed
values and which categories a field belongs to. The admin page renders its
form from it, so a new column is one entry here, not a frontend change. The
category list only decides what the form shows; the backend accepts every
field on every row, because a few imported rows carry fields outside their
"own" category (e.g. a weight on a tool) and an edit must not drop them.

No delete: catalog rows are referenced by `character_gear` and by
`HANDLERS` keyed on their id; renaming covers typos. Ids of new items are
`uuid5(ITEM_NAMESPACE, name)` (counter suffix on a clash), the same
deterministic style as the other admin-created ids.
"""

import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .admin_lists import ChoiceListError, read_seed_file, write_seed_file
from .models import BaseItem
from .rules.equipment_slots import SLOT_DEFINITIONS, SLOT_TO_ITEM_SLOT

SEED_FILE = "base_items.json"
ITEM_NAMESPACE = uuid.UUID("c41f6e2a-8d3b-4a57-9e10-2b7c5d9f3a68")

CATEGORIES: list[tuple[str, str]] = [
    ("weapon", "Waffe"),
    ("armor", "Rüstung"),
    ("shield", "Schild"),
    ("wondrous", "Wundersamer Gegenstand"),
    ("ring", "Ring"),
    ("wand", "Zauberstab"),
    ("tool", "Werkzeug"),
    ("gear", "Ausrüstung"),
    ("consumable", "Verbrauchsgut"),
]

_SLOT_LABELS = {slot["key"]: slot["label"] for slot in SLOT_DEFINITIONS}
_ITEM_SLOTS = [
    (value, "Ring" if value == "ring" else _SLOT_LABELS[value])
    for value in dict.fromkeys(SLOT_TO_ITEM_SLOT.values())
]

WEAPONS = ("weapon",)
ARMOR = ("armor",)
ARMOR_SHIELD = ("armor", "shield")
MAGIC = ("wondrous", "ring", "wand")


@dataclass(frozen=True)
class ItemField:
    key: str
    label: str
    # "text" (one line), "longtext", "int", "float", "bool", "choice"
    type: str
    # Categories the form shows this field for; None = every category.
    categories: tuple[str, ...] | None = None
    options: tuple[tuple[str, str], ...] = ()
    hint: str | None = None


ITEM_FIELDS: list[ItemField] = [
    ItemField("price", "Preis (GM)", "float"),
    ItemField("weight_lb", "Gewicht", "text", hint='z. B. "4 Pfd."'),
    ItemField(
        "masterwork_price_delta",
        "Meisterarbeit-Aufpreis (GM)",
        "float",
        ("weapon", "armor", "shield", "tool"),
        hint="leer = keine Meisterarbeit möglich",
    ),
    # weapon
    ItemField(
        "weapon_type",
        "Waffenart",
        "choice",
        WEAPONS,
        (("simple", "Einfach"), ("martial", "Kriegswaffe"), ("exotic", "Exotisch"), ("firearm", "Feuerwaffe")),
    ),
    ItemField("hands", "Hände", "choice", WEAPONS, (("one", "Einhändig"), ("two", "Zweihändig"))),
    ItemField("is_light", "Waffenfinesse möglich", "bool", WEAPONS, hint="leichte Waffe oder benannte Ausnahme"),
    ItemField("damage_small", "Schaden (K)", "text", WEAPONS, hint='z. B. "1W6"'),
    ItemField("damage_medium", "Schaden (M)", "text", WEAPONS, hint='z. B. "1W8"'),
    ItemField("critical", "Kritisch", "text", WEAPONS, hint='z. B. "19-20/×2"'),
    ItemField("weapon_range", "Grundreichweite", "text", WEAPONS, hint='z. B. "6 m", leer = Nahkampf'),
    ItemField("damage_type", "Schadensart", "text", WEAPONS, hint='"H", "S", "W" oder z. B. "H oder S"'),
    ItemField("special", "Besonderes", "text", WEAPONS),
    # armor / shield
    ItemField("ac_bonus", "RK-Bonus", "int", ARMOR_SHIELD),
    ItemField("max_dex_bonus", "Max. GE-Bonus", "int", ARMOR, hint="leer = unbegrenzt"),
    ItemField("armor_check_penalty", "Rüstungsmalus", "int", ARMOR_SHIELD, hint="0 oder negativ"),
    ItemField(
        "armor_weight_class",
        "Rüstungsklasse",
        "choice",
        ARMOR,
        (("light", "Leicht"), ("medium", "Mittel"), ("heavy", "Schwer")),
    ),
    # wondrous / ring / wand
    ItemField("slot", "Ausrüstungsplatz", "choice", MAGIC, tuple(_ITEM_SLOTS)),
    ItemField(
        "activation",
        "Aktivierung",
        "choice",
        MAGIC,
        (("permanent", "Dauerhaft"), ("activatable", "Aktivierbar")),
    ),
    ItemField("uses_per_day", "Anwendungen pro Tag", "int", MAGIC),
    ItemField("max_charges", "Max. Ladungen", "int", MAGIC),
    ItemField(
        "granted_ability",
        "Attributsbonus auf",
        "choice",
        MAGIC,
        (
            ("strength", "Stärke"),
            ("dexterity", "Geschicklichkeit"),
            ("constitution", "Konstitution"),
            ("intelligence", "Intelligenz"),
            ("wisdom", "Weisheit"),
            ("charisma", "Charisma"),
        ),
    ),
    ItemField("ability_bonus", "Attributsbonus", "int", MAGIC, hint="Verbesserungsbonus, z. B. 2"),
    ItemField("restores_spell_grade", "Perle der Macht: Zaubergrad", "int", MAGIC),
    ItemField("description", "Beschreibung", "longtext"),
]
_FIELDS_BY_KEY = {field.key: field for field in ITEM_FIELDS}
# Seed/DB column order for a new row's JSON: id, name, category, then ITEM_FIELDS.
_COLUMN_ORDER = ["name", "category", *_FIELDS_BY_KEY]


def describe_fields() -> dict:
    return {
        "categories": [{"value": value, "label": label} for value, label in CATEGORIES],
        "fields": [
            {
                "key": field.key,
                "label": field.label,
                "type": field.type,
                "categories": list(field.categories) if field.categories is not None else None,
                "options": [{"value": value, "label": label} for value, label in field.options],
                "hint": field.hint,
            }
            for field in ITEM_FIELDS
        ],
    }


def item_dict(item: BaseItem) -> dict:
    return {"id": str(item.id), **{key: getattr(item, key) for key in _COLUMN_ORDER}}


def list_items(db: Session) -> list[dict]:
    items = db.scalars(select(BaseItem).order_by(BaseItem.category, BaseItem.name)).all()
    return [item_dict(item) for item in items]


# --- validation --------------------------------------------------------------


def _clean_text(value, label: str, *, blank_ok: bool = True) -> str | None:
    if value is None:
        cleaned = ""
    elif not isinstance(value, str):
        raise ChoiceListError(f"{label}: Text erwartet")
    else:
        cleaned = value.strip()
    if not cleaned:
        if not blank_ok:
            raise ChoiceListError(f"{label} darf nicht leer sein")
        return None
    return cleaned


def _clean_field(field: ItemField, value):
    """Normalises one submitted value; blank/None means "not set" (null)."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if field.type in ("text", "longtext"):
        cleaned = _clean_text(value, field.label)
        # One-line fields collapse inner whitespace like the choice-list names.
        return " ".join(cleaned.split()) if field.type == "text" and cleaned else cleaned
    if field.type == "int":
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise ChoiceListError(f"{field.label}: ganze Zahl erwartet")
        try:
            number = float(value)
        except ValueError as error:
            raise ChoiceListError(f"{field.label}: ganze Zahl erwartet") from error
        if not number.is_integer():
            raise ChoiceListError(f"{field.label}: ganze Zahl erwartet")
        return int(number)
    if field.type == "float":
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise ChoiceListError(f"{field.label}: Zahl erwartet")
        try:
            number = float(str(value).replace(",", "."))
        except ValueError as error:
            raise ChoiceListError(f"{field.label}: Zahl erwartet") from error
        if number < 0:
            raise ChoiceListError(f"{field.label} darf nicht negativ sein")
        return number
    if field.type == "bool":
        if not isinstance(value, bool):
            raise ChoiceListError(f"{field.label}: ja/nein erwartet")
        return value
    if field.type == "choice":
        if value not in {option for option, _ in field.options}:
            raise ChoiceListError(f"{field.label}: unbekannter Wert {value!r}")
        return value
    raise AssertionError(f"unhandled field type {field.type}")


def _clean_changes(changes: dict) -> dict:
    cleaned: dict = {}
    for key, value in changes.items():
        if key == "name":
            cleaned["name"] = " ".join(_clean_text(value, "Name", blank_ok=False).split())
        elif key == "category":
            if value not in {category for category, _ in CATEGORIES}:
                raise ChoiceListError(f"Kategorie: unbekannter Wert {value!r}")
            cleaned["category"] = value
        elif key in _FIELDS_BY_KEY:
            cleaned[key] = _clean_field(_FIELDS_BY_KEY[key], value)
        else:
            raise ChoiceListError(f"unbekanntes Feld {key!r}")
    if "price" in cleaned and cleaned["price"] is None:
        raise ChoiceListError("Preis darf nicht leer sein (0 für kostenlos)")
    return cleaned


def _check_name_free(db: Session, name: str, own_id: uuid.UUID | None) -> None:
    clash = db.scalars(select(BaseItem).where(func.lower(BaseItem.name) == name.casefold())).first()
    if clash is not None and clash.id != own_id:
        raise ChoiceListError(f"„{name}“ gibt es schon", status=409)


def _new_id(db: Session, name: str) -> uuid.UUID:
    candidate = uuid.uuid5(ITEM_NAMESPACE, name)
    counter = 2
    while db.get(BaseItem, candidate) is not None:
        candidate = uuid.uuid5(ITEM_NAMESPACE, f"{name}|{counter}")
        counter += 1
    return candidate


# --- writes ------------------------------------------------------------------


def _write_back(seed_dir: Path, item: BaseItem, changed_keys: list[str]) -> None:
    """Upserts the item's row in the seed file. An existing row keeps its key
    order and only the changed keys move; a key cleared to null stays as an
    explicit null when the row had it (so a re-seed clears the DB value too)
    and stays absent otherwise — the seed rows only list the keys they set."""
    rows = read_seed_file(seed_dir, SEED_FILE)
    row = next((r for r in rows if r["id"] == str(item.id)), None)
    if row is None:
        row = {"id": str(item.id)}
        rows.append(row)
        changed_keys = _COLUMN_ORDER
    for key in changed_keys:
        value = getattr(item, key)
        if value is not None or key in row:
            row[key] = value
    write_seed_file(seed_dir, SEED_FILE, rows)


def create_item(db: Session, seed_dir: Path, data: dict) -> dict:
    cleaned = _clean_changes(data)
    for required in ("name", "category", "price"):
        if required not in cleaned:
            raise ChoiceListError(f"{required} fehlt")
    _check_name_free(db, cleaned["name"], None)
    item = BaseItem(id=_new_id(db, cleaned["name"]), **cleaned)
    db.add(item)
    db.flush()
    _write_back(seed_dir, item, list(cleaned))
    db.commit()
    return item_dict(item)


def update_item(db: Session, seed_dir: Path, item_id: uuid.UUID, changes: dict) -> dict:
    item = db.get(BaseItem, item_id)
    if item is None:
        raise ChoiceListError(f"Gegenstand {item_id} nicht gefunden", status=404)
    cleaned = _clean_changes(changes)
    if "name" in cleaned and cleaned["name"].casefold() != item.name.casefold():
        _check_name_free(db, cleaned["name"], item.id)
    changed = [key for key, value in cleaned.items() if getattr(item, key) != value]
    for key in changed:
        setattr(item, key, cleaned[key])
    db.flush()
    if changed:
        _write_back(seed_dir, item, changed)
    db.commit()
    return item_dict(item)
