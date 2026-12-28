"""Gnom (`scripts/import_gnom.py`) and the Elementare Blutlinie with its
element pick (`scripts/import_hexenmeister_element.py`,
`rules/classes/hexenmeister.py`)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from test_characters import (
    DEFAULT_ABILITY_SCORES,
    _character_payload,
    _create_user,
    _elf_race_id,
    _race_id,
    _skill_id,
)


def _create(client: TestClient, db_session: Session, race_id: str, **overrides) -> dict:
    response = client.post("/api/characters", json=_character_payload(_create_user(client), race_id, db_session, **overrides))
    assert response.status_code == 201, response.text
    return client.get(f"/api/characters/{response.json()['id']}").json()


def _sorcerer(client: TestClient, db_session: Session, level: int, element: str | None, **overrides) -> dict:
    options = {"bloodline": ["Elementare Blutlinie"]}
    if element is not None:
        options["bloodline_element"] = [element]
    return _create(
        client,
        db_session,
        overrides.pop("race_id", None) or _race_id(client, db_session, "Gnom"),
        classes=[{"class_name": "Hexenmeister", "level": level, "options": options}],
        **overrides,
    )


def _features(sheet: dict) -> dict[str, dict]:
    return {f["name"]: f for f in sheet["classFeatures"]}


def _action(sheet: dict, name: str) -> dict:
    return next(a for a in sheet["actions"] if a.get("name") == name)


def test_gnom_standard_traits_and_alternates(client: TestClient, db_session: Session) -> None:
    _race_id(client, db_session, "Gnom")
    gnom = {r["name"]: r for r in client.get("/api/races").json()}["Gnom"]
    assert gnom["mods"] == {"KO": 2, "CH": 2, "ST": -2}
    assert {t["name"] for t in gnom["traits"]} == {
        "Klein", "Verminderte Bewegungsrate", "Dämmersicht", "Eifrig", "Geschärfte Sinne", "Gnomenmagie",
        "Hass (Gnome)", "Illusionsresistenz", "Verteidigungsschulung", "Waffenvertrautheit (Gnome)",
    }
    replaces = {a["name"]: set(a["replaces"]) for a in gnom["alt"]}
    assert len(replaces) == 12
    assert replaces["Dunkelsicht"] == {"Dämmersicht", "Geschärfte Sinne"}
    assert replaces["Pyromane"] == {"Gnomenmagie", "Illusionsresistenz"}

    sheet = _create(client, db_session, gnom["id"])
    assert sheet["speed"] == "6 m"


def test_gnom_alternate_skill_bonuses(client: TestClient, db_session: Session) -> None:
    race_id = _race_id(client, db_session, "Gnom")
    bluffen, klettern = (_skill_id(client, db_session, name) for name in ("Bluffen", "Klettern"))

    def skills(*alt_traits: str) -> dict[str, int]:
        sheet = _create(client, db_session, race_id, alt_traits=list(alt_traits))
        return {s["key"]: int(s["value"]) for s in sheet["skills"]}

    default = skills()
    assert skills("Sprachbegabt")[bluffen] - default[bluffen] == 1
    assert skills("Forscher")[klettern] - default[klettern] == 2


def test_element_needs_the_elemental_bloodline(client: TestClient, db_session: Session) -> None:
    payload = _character_payload(
        _create_user(client),
        _elf_race_id(client, db_session),
        db_session,
        classes=[
            {
                "class_name": "Hexenmeister",
                "level": 1,
                "options": {"bloodline": ["Arkane Blutlinie"], "bloodline_element": ["Feuer"]},
            }
        ],
    )
    assert client.post("/api/characters", json=payload).status_code == 422

    sorcerer = next(c for c in client.get("/api/classes").json() if c["name"] == "Hexenmeister")
    group = next(g for g in sorcerer["optionGroups"] if g["key"] == "bloodline_element")
    assert {c["name"] for c in group["choices"]} == {"Luft", "Erde", "Feuer", "Wasser"}
    assert all(c["requiresChoice"]["name"] == "Elementare Blutlinie" for c in group["choices"])


@pytest.mark.parametrize(
    ("element", "energy", "speed_key", "speed"),
    [
        ("Luft", "Elektrizität", "flySpeed", "18 m"),
        ("Erde", "Säure", "burrowSpeed", "9 m"),
        ("Wasser", "Kälte", "swimSpeed", "18 m"),
        ("Feuer", "Feuer", "speed", "15 m"),  # Gnom 6 m + 9 m
    ],
)
def test_powers_follow_the_element(
    client: TestClient, db_session: Session, element: str, energy: str, speed_key: str, speed: str
) -> None:
    sheet = _sorcerer(client, db_session, 15, element)
    assert sheet[speed_key].startswith(speed)
    assert f"Resistenz {energy} 20" in {d["text"] for d in sheet["defenses"]}
    features = _features(sheet)
    assert features["Elementarstrahl"]["summary"].startswith(f"1W6+7 {energy}")
    assert features["Elementare Verwüstung"]["summary"].startswith(f"15W6 {energy}")
    assert features[f"Element: {element}"]["hasHandler"] is True


def test_uses_dc_and_favored_class_bonus(client: TestClient, db_session: Session) -> None:
    scores = {**DEFAULT_ABILITY_SCORES, "CH": 14}
    sheet = _sorcerer(client, db_session, 9, "Feuer", ability_scores=scores)
    ray, blast = _action(sheet, "Elementarstrahl"), _action(sheet, "Elementare Verwüstung")
    assert ray["usesPerDay"] == 3 + 3  # CH 14 + 2 (Gnom)
    assert (blast["usesPerDay"], blast["dc"]) == (1, 10 + 4 + 3)

    bonus = {str(level): "Gnom (Hexenmeister)" for level in range(1, 6)} | {str(level): "hp" for level in range(6, 10)}
    boosted = _sorcerer(client, db_session, 9, "Feuer", ability_scores=scores, favored_class_bonus=bonus)
    assert _action(boosted, "Elementarstrahl")["usesPerDay"] == ray["usesPerDay"] + 2  # 5 picks // 2


def test_pyromane_raises_only_the_fire_bloodline(client: TestClient, db_session: Session) -> None:
    fire = _features(_sorcerer(client, db_session, 9, "Feuer", alt_traits=["Pyromane"]))
    water = _features(_sorcerer(client, db_session, 9, "Wasser", alt_traits=["Pyromane"]))
    assert fire["Elementare Verwüstung"]["summary"].startswith("10W6 Feuer")
    assert fire["Elementarstrahl"]["summary"].startswith("1W6+5 Feuer")
    assert water["Elementare Verwüstung"]["summary"].startswith("9W6 Kälte")


def test_without_an_element_nothing_is_guessed(client: TestClient, db_session: Session) -> None:
    sheet = _sorcerer(client, db_session, 3, None)
    assert _features(sheet)["Elementarstrahl"]["summary"] == "Noch kein Element gewählt"
    assert not any("Resistenz" in d["text"] for d in sheet["defenses"])


def test_variant_bloodline_and_secondary_class_get_the_element(client: TestClient, db_session: Session) -> None:
    elf = _elf_race_id(client, db_session)
    primal = _create(
        client,
        db_session,
        elf,
        classes=[
            {
                "class_name": "Hexenmeister",
                "level": 3,
                "options": {"bloodline": ["Urzeitliche Blutlinie"], "bloodline_element_primal": ["Erde"]},
            }
        ],
    )
    assert "Resistenz Säure 10" in {d["text"] for d in primal["defenses"]}

    secondary = _create(
        client,
        db_session,
        elf,
        classes=[{"class_name": "Kämpfer", "level": 7}],
        secondary_class_name="Hexenmeister",
        secondary_class_options={"bloodline": ["Elementare Blutlinie"], "bloodline_element": ["Luft"]},
    )
    assert "Resistenz Elektrizität 10" in {d["text"] for d in secondary["defenses"]}
    assert _features(secondary)["Elementarstrahl"]["summary"].startswith("1W6+3 Elektrizität")


def test_using_the_ray_spends_a_daily_use(client: TestClient, db_session: Session) -> None:
    sheet = _sorcerer(client, db_session, 1, "Feuer")
    ray = _action(sheet, "Elementarstrahl")
    response = client.patch(f"/api/characters/{sheet['id']}/class-abilities/{ray['sourceId']}/use")
    assert response.status_code == 200, response.text
    after = client.get(f"/api/characters/{sheet['id']}").json()
    assert _action(after, "Elementarstrahl")["usesRemainingToday"] == ray["usesRemainingToday"] - 1
