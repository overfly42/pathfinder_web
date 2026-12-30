from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    BaseClass,
    BaseClassAbility,
    BaseClassAbilityGrant,
    BaseCondition,
    BaseItem,
    BaseSpell,
    Character,
    CharacterEffect,
    CharacterSpell,
)
from app.rules.effects import (
    DEFENSIV_KAEMPFEN_CONDITION_ID,
    IM_HALTEGRIFF_CONDITION_ID,
    RINGEND_CONDITION_ID,
    VOLLE_VERTEIDIGUNG_CONDITION_ID,
)
from app.rules.feats import KRANICHSTIL
from app.seed.class_option_seed import seed_class_options
from app.seed.class_seed import seed_classes
from app.seed.condition_seed import seed_conditions
from app.seed.feat_seed import seed_feats
from app.seed.spell_seed import seed_spells

from test_characters import (
    DEFAULT_ABILITY_SCORES,
    _character_payload,
    _create_user,
    _elf_race_id,
    _feat_id,
    _feat_selection,
    _item_id,
    _spells_by_class,
)
from test_items import _create_character


def _make_condition(db_session: Session, name: str = "Gift: Riesenspinnengift", type_: str = "condition") -> str:
    condition = BaseCondition(
        name=name, description="1W2 STÄ-Schaden, Häufigkeit 1/Runde für 4 Runden.", type=type_
    )
    db_session.add(condition)
    db_session.commit()
    return str(condition.id)


def _persistent_spell_id(client: TestClient, db_session: Session) -> str:
    _, spells_by_name = _spells_by_class(client, db_session, "Magier")
    spell_id = next(iter(spells_by_name.values()))
    spell = db_session.get(BaseSpell, spell_id)
    spell.is_persistent_effect = True
    db_session.commit()
    return spell_id


def _persistent_class_ability_id(character_id: str, db_session: Session) -> str:
    ability = db_session.scalars(select(BaseClassAbility)).first()
    ability.is_persistent_effect = True
    db_session.commit()
    return str(ability.id)


def test_activate_condition_effect_creates_row(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    condition_id = _make_condition(db_session)

    response = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "condition", "source_id": condition_id, "level": 3, "duration_remaining": 10},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["source_type"] == "condition"
    assert body["level"] == 3
    assert body["duration_remaining"] == 10


def test_activate_unknown_condition_is_rejected(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    response = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "condition", "source_id": "00000000-0000-0000-0000-000000000000"},
    )
    assert response.status_code == 422


def test_activate_non_persistent_spell_is_rejected(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    _, spells_by_name = _spells_by_class(client, db_session, "Magier")
    spell_id = next(iter(spells_by_name.values()))

    response = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "spell", "source_id": spell_id},
    )
    assert response.status_code == 422


def test_activate_persistent_spell_is_accepted(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    spell_id = _persistent_spell_id(client, db_session)

    response = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "spell", "source_id": spell_id, "level": 5, "duration_remaining": 5},
    )
    assert response.status_code == 201


def test_activate_persistent_class_ability_is_accepted(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    ability_id = _persistent_class_ability_id(character_id, db_session)

    response = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "class_ability", "source_id": ability_id},
    )
    assert response.status_code == 201


def test_same_effect_can_be_active_twice_from_independent_instances(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    condition_id = _make_condition(db_session)

    first = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "condition", "source_id": condition_id, "duration_remaining": 3},
    )
    second = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "condition", "source_id": condition_id, "duration_remaining": 8},
    )
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] != second.json()["id"]

    rows = db_session.scalars(select(CharacterEffect)).all()
    assert len(rows) == 2


def test_remove_effect_deletes_it(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    condition_id = _make_condition(db_session)
    effect_id = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "condition", "source_id": condition_id, "duration_remaining": 3},
    ).json()["id"]

    response = client.delete(f"/api/characters/{character_id}/effects/{effect_id}")
    assert response.status_code == 204
    assert db_session.get(CharacterEffect, effect_id) is None


def test_advance_time_round_decrements_duration_and_expires_at_zero(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    condition_id = _make_condition(db_session, "Verängstigt")
    effect_id = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "condition", "source_id": condition_id, "duration_remaining": 2},
    ).json()["id"]

    response = client.post(f"/api/characters/{character_id}/advance-time", json={"unit": "round"})
    assert response.status_code == 200
    remaining = response.json()
    assert len(remaining) == 1
    assert remaining[0]["id"] == effect_id
    assert remaining[0]["duration_remaining"] == 1

    response = client.post(f"/api/characters/{character_id}/advance-time", json={"unit": "round"})
    assert response.json() == []
    assert db_session.get(CharacterEffect, effect_id) is None


def test_advance_time_day_clears_plain_effect_but_not_frequency_tracked_one(
    client: TestClient, db_session: Session
) -> None:
    character_id = _create_character(client, db_session)
    buff_id = _make_condition(db_session, "Gesegnet")
    poison_id = _make_condition(db_session, "Gift", type_="poison")

    buff_effect_id = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "condition", "source_id": buff_id, "duration_remaining": 50},
    ).json()["id"]
    poison_effect_id = client.post(
        f"/api/characters/{character_id}/effects",
        json={
            "source_type": "condition",
            "source_id": poison_id,
            "incubation_remaining": 10,
            "frequency_rounds": 1,
            "successes_required": 2,
        },
    ).json()["id"]

    response = client.post(f"/api/characters/{character_id}/advance-time", json={"unit": "day"})
    assert response.status_code == 200
    remaining_ids = {row["id"] for row in response.json()}
    assert remaining_ids == {poison_effect_id}
    assert db_session.get(CharacterEffect, buff_effect_id) is None
    assert db_session.get(CharacterEffect, poison_effect_id) is not None


def test_save_result_success_increments_and_cures_at_threshold(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    poison_id = _make_condition(db_session, "Gift", type_="poison")
    effect_id = client.post(
        f"/api/characters/{character_id}/effects",
        json={
            "source_type": "condition",
            "source_id": poison_id,
            "level": 4,
            "frequency_rounds": 1,
            "successes_required": 2,
        },
    ).json()["id"]

    first = client.post(f"/api/characters/{character_id}/effects/{effect_id}/save-result", json={"success": True})
    assert first.status_code == 200
    body = first.json()
    assert body["successes_current"] == 1
    assert db_session.get(CharacterEffect, effect_id) is not None

    second = client.post(f"/api/characters/{character_id}/effects/{effect_id}/save-result", json={"success": True})
    assert second.status_code == 200
    assert db_session.get(CharacterEffect, effect_id) is None


def test_save_result_failure_resets_successes_without_changing_level(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    poison_id = _make_condition(db_session, "Gift", type_="poison")
    effect_id = client.post(
        f"/api/characters/{character_id}/effects",
        json={
            "source_type": "condition",
            "source_id": poison_id,
            "level": 4,
            "frequency_rounds": 1,
            "successes_required": 2,
        },
    ).json()["id"]
    client.post(f"/api/characters/{character_id}/effects/{effect_id}/save-result", json={"success": True})

    response = client.post(f"/api/characters/{character_id}/effects/{effect_id}/save-result", json={"success": False})
    assert response.status_code == 200
    body = response.json()
    assert body["successes_current"] == 0
    assert body["level"] == 4


def test_save_result_rejected_for_effect_without_frequency(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    condition_id = _make_condition(db_session, "Gesegnet")
    effect_id = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "condition", "source_id": condition_id, "duration_remaining": 5},
    ).json()["id"]

    response = client.post(f"/api/characters/{character_id}/effects/{effect_id}/save-result", json={"success": True})
    assert response.status_code == 422


def test_sheet_lists_active_effects_and_activatable_sources(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    condition_id = _make_condition(db_session, "Verängstigt")
    client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "condition", "source_id": condition_id, "level": 2, "duration_remaining": 4},
    )

    # A known/prepared spell is deliberately *not* part of "activatable"
    # sources (2026-09-05, `_build_activatable_spells`'s own docstring) even
    # once flagged is_persistent_effect - it's cast (and its effect created)
    # via `POST .../spells/{id}/cast` instead, not this list. Inserted
    # directly (like a level-up spell pick) rather than via the creation
    # wizard's budget validation, which isn't what this test is about.
    character = db_session.get(Character, UUID(character_id))
    level = character.levels[0]
    _, spells_by_name = _spells_by_class(client, db_session, "Magier")
    spell_id = next(iter(spells_by_name.values()))
    spell = db_session.get(BaseSpell, spell_id)
    spell.is_persistent_effect = True
    db_session.add(CharacterSpell(level_id=level.id, base_class_id=level.base_class_id, spell_id=UUID(spell_id)))
    db_session.commit()

    grant = db_session.scalar(
        select(BaseClassAbilityGrant).where(
            BaseClassAbilityGrant.base_class_id == level.base_class_id,
            BaseClassAbilityGrant.level <= 1,
            # Unconditionally granted only — a choice-gated grant (e.g. a
            # favored-class-bonus option the character never actually picked,
            # `option_choice_id` not null) isn't really on this character, so
            # mutating it wouldn't show up as activatable later in this test.
            BaseClassAbilityGrant.option_choice_id.is_(None),
        )
    )
    ability = db_session.get(BaseClassAbility, grant.ability_id)
    ability.is_persistent_effect = True
    ability.activation_scope = "self"
    db_session.commit()

    sheet = client.get(f"/api/characters/{character_id}").json()

    assert len(sheet["activeEffects"]) == 1
    active = sheet["activeEffects"][0]
    assert active["sourceType"] == "condition"
    assert active["conditionType"] == "condition"
    assert active["name"] == "Verängstigt"
    assert active["level"] == 2
    assert active["durationRemaining"] == 4
    assert active["successesCurrent"] == 0

    assert not any(s["key"] == spell_id for s in sheet["activatableSpells"])
    assert any(a["key"] == str(ability.id) for a in sheet["activatableClassAbilities"])


def test_lichtbringer_grants_licht_as_at_will_spell_like_ability(client: TestClient, db_session: Session) -> None:
    """Elf's "Lichtbringer" alternate racial trait (`rules/race_abilities.py`'s
    `SPELL_LIKE_ABILITY_HANDLERS`) grants *Licht* as an at-will spell-like
    ability once INT >= 10 — Elf's own standard +2 INT plus
    `DEFAULT_ABILITY_SCORES`' base IN 10 already clears that threshold with
    no override needed. Unlike a known spell, it needs no
    `CharacterSpell`/preparation row to show up as activatable, and
    activating it isn't gated by any daily limit (see
    `_build_activatable_spells`'s docstring)."""
    user_id = _create_user(client)
    race_id = _elf_race_id(client, db_session)
    payload = _character_payload(user_id, race_id, db_session, alt_traits=["Lichtbringer"])
    seed_spells(db_session)  # base_class_spells FKs into base_classes, seeded above by _character_payload
    response = client.post("/api/characters", json=payload)
    assert response.status_code == 201
    character_id = response.json()["id"]

    sheet = client.get(f"/api/characters/{character_id}").json()
    licht = next((s for s in sheet["activatableSpells"] if s["name"] == "Licht"), None)
    assert licht is not None

    activate = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "spell", "source_id": licht["key"], "duration_remaining": 100},
    )
    assert activate.status_code == 201


def test_lichtbringer_licht_withheld_below_int_10(client: TestClient, db_session: Session) -> None:
    """Same trait, but with INT lowered enough that even Elf's own +2 racial
    bonus doesn't clear Lichtbringer's threshold (base IN 7 + 2 = 9)."""
    user_id = _create_user(client)
    race_id = _elf_race_id(client, db_session)
    payload = _character_payload(
        user_id,
        race_id,
        db_session,
        alt_traits=["Lichtbringer"],
        ability_scores={**DEFAULT_ABILITY_SCORES, "IN": 7},
    )
    seed_spells(db_session)  # base_class_spells FKs into base_classes, seeded above by _character_payload
    response = client.post("/api/characters", json=payload)
    assert response.status_code == 201
    character_id = response.json()["id"]

    sheet = client.get(f"/api/characters/{character_id}").json()
    assert not any(s["name"] == "Licht" for s in sheet["activatableSpells"])


def test_sheet_lists_actions_from_activatable_sources(client: TestClient, db_session: Session) -> None:
    """Aktionen panel (roadmap slice 6, thin cut) — `sheet.py`'s `_build_actions`
    reuses the same "activatable" data already computed for the Effects
    panel (persistent-effect class abilities granted, activatable gear)
    rather than a new data source. No action-cost field exists anywhere in
    the schema, so every entry's `tag` stays `None` (`Berührung des
    Schicksals` and its worked-example siblings above are exactly this
    shape: real duration, no real action-cost data). Known/prepared spells
    are deliberately absent (2026-09-27) — they already have their own
    proper, slot-consuming, correctly-caster-leveled activation path
    (`POST .../spells/{id}/cast`), see `_build_actions`'s own docstring."""
    character_id = _create_character(client, db_session)
    character = db_session.get(Character, UUID(character_id))
    level = character.levels[0]

    grant = db_session.scalar(
        select(BaseClassAbilityGrant).where(
            BaseClassAbilityGrant.base_class_id == level.base_class_id,
            BaseClassAbilityGrant.level <= 1,
            # Unconditionally granted only — a choice-gated grant (e.g. a
            # favored-class-bonus option the character never actually picked,
            # `option_choice_id` not null) isn't really on this character, so
            # mutating it wouldn't show up as activatable later in this test.
            BaseClassAbilityGrant.option_choice_id.is_(None),
        )
    )
    ability = db_session.get(BaseClassAbility, grant.ability_id)
    ability.is_persistent_effect = True
    ability.activation_scope = "self"
    db_session.commit()

    ring_id = _item_id(client, db_session, "Chamäleonring")
    item = db_session.get(BaseItem, ring_id)
    item.activation = "activatable"
    item.uses_per_day = 2
    db_session.commit()
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": ring_id, "quantity": 1})

    toggle_ring_id = _item_id(client, db_session, "Energieschildring")
    toggle_item = db_session.get(BaseItem, toggle_ring_id)
    toggle_item.activation = "activatable"
    db_session.commit()
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": toggle_ring_id, "quantity": 1})

    dolch_id = _item_id(client, db_session, "Dolch")
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": dolch_id, "quantity": 1})

    sheet = client.get(f"/api/characters/{character_id}").json()
    actions_by_id = {a["id"]: a for a in sheet["actions"]}

    ability_action = actions_by_id[f"ability-{ability.id}"]
    assert ability_action["tag"] is None
    assert ability_action["sourceType"] == "class_ability"
    assert ability_action["sourceId"] == str(ability.id)

    gear_action = actions_by_id[f"gear-{ring_id}"]
    assert gear_action["tag"] is None
    assert "2/2 Anwendungen heute übrig" in gear_action["description"]
    assert gear_action["sourceType"] == "gear"
    assert gear_action["sourceId"] == ring_id
    assert gear_action["gearActionKind"] == "use"

    toggle_action = actions_by_id[f"gear-{toggle_ring_id}"]
    assert toggle_action["gearActionKind"] == "toggle"

    assert f"gear-{dolch_id}" not in actions_by_id


def test_sheet_class_ability_activation_scope_filtering(client: TestClient, db_session: Session) -> None:
    """`activation_scope` (roadmap slice 5, Barbar/Barde classification pass)
    splits persistent-effect class abilities into the character's own
    activation list (`self`/`both`, gated by ownership) and a catalog-wide
    list anyone can pick from (`external`/`both`, e.g. a Barde's Lied des
    Erfolgs on an ally who never learned Bardenauftritt)."""
    character_id = _create_character(client, db_session)
    character = db_session.get(Character, UUID(character_id))
    level = character.levels[0]

    grant = db_session.scalar(
        select(BaseClassAbilityGrant).where(
            BaseClassAbilityGrant.base_class_id == level.base_class_id,
            BaseClassAbilityGrant.level <= 1,
            # Unconditionally granted only — a choice-gated grant (e.g. a
            # favored-class-bonus option the character never actually picked,
            # `option_choice_id` not null) isn't really on this character, so
            # mutating it wouldn't show up as activatable later in this test.
            BaseClassAbilityGrant.option_choice_id.is_(None),
        )
    )
    granted_self_only = db_session.get(BaseClassAbility, grant.ability_id)
    granted_self_only.is_persistent_effect = True
    granted_self_only.activation_scope = "self"

    external_only = BaseClassAbility(
        name="Lied des Erfolgs (Test)", description="Kann nicht auf sich selbst gewirkt werden.",
        is_persistent_effect=True, activation_scope="external",
    )
    db_session.add(external_only)
    db_session.commit()

    sheet = client.get(f"/api/characters/{character_id}").json()

    # Granted + self-scoped: shows up in the character's own list, not the external one.
    assert any(a["key"] == str(granted_self_only.id) for a in sheet["activatableClassAbilities"])
    assert not any(a["key"] == str(granted_self_only.id) for a in sheet["externalClassAbilities"])

    # External-scoped, never granted to this character: only in the external list.
    assert not any(a["key"] == str(external_only.id) for a in sheet["activatableClassAbilities"])


KAMPFRAUSCH_ENTFESSELTER_BARBAR_ID = "ad985f6f-3b03-5861-bccf-a016ebaba4ec"
ERSCHOPFT_CONDITION_ID = "cb149263-435d-52f1-93c5-72fb0a01ff85"


def test_entfesselter_barbar_kampfrausch_applies_ac_will_attack_damage_and_temp_hp(
    client: TestClient, db_session: Session
) -> None:
    """First `EFFECT_HANDLERS` content (roadmap.md, `rules/effects.py`) —
    activating it should move the sheet's `armorClass`/Will save/attack-
    damage readout/temp HP, not just create a countdown row (see
    `test_activate_persistent_class_ability_is_accepted` for the pre-handler
    behavior this builds on). Entfesselter Barbar's Kampfrausch (this id) is
    real seeded content (`base_class_abilities.json`), already
    `is_persistent_effect`/`activation_scope="self"` — no need to insert a
    stand-in row.

    Test character (`_create_character`) is a level-1 Waldläufer/Elf, not
    actually an Entfesselter Barbar — `activate_effect` doesn't check
    legality (roadmap slice 6), so the ability still activates and computes
    normally; only the rounds/day pool (0 Entfesselter-Barbar levels) is
    covered separately below."""
    character_id = _create_character(client, db_session)
    langschwert_id = _item_id(client, db_session, "Langschwert")  # one-handed, 1W8 H, melee
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": langschwert_id, "quantity": 1})
    client.put(f"/api/characters/{character_id}/slots/hauptwaffe", json={"item_id": langschwert_id})

    baseline = client.get(f"/api/characters/{character_id}").json()
    baseline_ac = baseline["armorClass"]
    baseline_will = int(next(s["value"] for s in baseline["saves"] if s["key"] == "will"))
    baseline_cmb = int(next(c["value"] for c in baseline["combat"] if c["key"] == "cmb"))
    assert baseline["hp"]["temporary"] == 0

    response = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "class_ability", "source_id": KAMPFRAUSCH_ENTFESSELTER_BARBAR_ID},
    )
    assert response.status_code == 201

    raging = client.get(f"/api/characters/{character_id}").json()
    assert raging["armorClass"] == baseline_ac - 2
    assert int(next(s["value"] for s in raging["saves"] if s["key"] == "will")) == baseline_will + 2
    assert int(next(c["value"] for c in raging["combat"] if c["key"] == "cmb")) == baseline_cmb + 2
    weapon = next(w for w in raging["weaponAttacks"] if w["key"] == "hauptwaffe")
    assert weapon["attackBonus"] == "+3"  # bab 1 + str_mod 0 + Kampfrausch +2
    assert weapon["damage"] == "1W8+2 H"  # base die + Kampfrausch +2 damage
    # 2 temporary HP per Hit Die; this character is level 1.
    assert raging["hp"]["temporary"] == 2


def _fmt(mod: int) -> str:
    return ("+" if mod >= 0 else "") + str(mod)


def test_defensiv_kaempfen_applies_ac_dodge_and_attack_penalty(client: TestClient, db_session: Session) -> None:
    """`rules/effects.py`'s `_defensiv_kaempfen` — "Defensiv kämpfen" (GRW
    Kampfkapitel) isn't a RAW "Zustand", but is modeled as a `BaseCondition`
    row purely to reuse this same activate/advance-time machinery instead of
    a bespoke mechanism (2026-09-23 conversation, same reasoning
    `_erschoepft`/Kampfrausch above already established for reusing
    `CharacterEffect`)."""
    seed_conditions(db_session)
    character_id = _create_character(client, db_session)
    langschwert_id = _item_id(client, db_session, "Langschwert")
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": langschwert_id, "quantity": 1})
    client.put(f"/api/characters/{character_id}/slots/hauptwaffe", json={"item_id": langschwert_id})

    baseline = client.get(f"/api/characters/{character_id}").json()
    baseline_ac = baseline["armorClass"]
    baseline_attack = int(next(w for w in baseline["weaponAttacks"] if w["key"] == "hauptwaffe")["attackBonus"])

    response = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "condition", "source_id": str(DEFENSIV_KAEMPFEN_CONDITION_ID)},
    )
    assert response.status_code == 201

    fighting_defensively = client.get(f"/api/characters/{character_id}").json()
    assert fighting_defensively["armorClass"] == baseline_ac + 2
    weapon = next(w for w in fighting_defensively["weaponAttacks"] if w["key"] == "hauptwaffe")
    assert weapon["attackBonus"] == _fmt(baseline_attack - 4)


def test_volle_verteidigung_applies_ac_dodge_only(client: TestClient, db_session: Session) -> None:
    """`rules/effects.py`'s `_volle_verteidigung` — no `ATTACK` modifier,
    unlike Defensiv kämpfen: Total Defense spends the whole standard action
    on defense, no attack to penalize."""
    seed_conditions(db_session)
    character_id = _create_character(client, db_session)
    baseline_ac = client.get(f"/api/characters/{character_id}").json()["armorClass"]

    response = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "condition", "source_id": str(VOLLE_VERTEIDIGUNG_CONDITION_ID)},
    )
    assert response.status_code == 201

    sheet = client.get(f"/api/characters/{character_id}").json()
    assert sheet["armorClass"] == baseline_ac + 4


def _activate_condition(client: TestClient, character_id: str, condition_id: UUID) -> dict:
    response = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "condition", "source_id": str(condition_id)},
    )
    assert response.status_code == 201
    return client.get(f"/api/characters/{character_id}").json()


def _combat_value(sheet: dict, key: str) -> int:
    return int(next(c["value"] for c in sheet["combat"] if c["key"] == key))


def _score(sheet: dict, key: str) -> int:
    return next(a["score"] for a in sheet["abilities"] if a["key"] == key)


def test_ringend_applies_dex_attack_and_cmb_penalties_once(client: TestClient, db_session: Session) -> None:
    character_id = _create_character(client, db_session)
    seed_conditions(db_session)
    langschwert_id = _item_id(client, db_session, "Langschwert")
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": langschwert_id, "quantity": 1})
    client.put(f"/api/characters/{character_id}/slots/hauptwaffe", json={"item_id": langschwert_id})
    before = client.get(f"/api/characters/{character_id}").json()

    sheet = _activate_condition(client, character_id, RINGEND_CONDITION_ID)
    assert _score(sheet, "GE") == _score(before, "GE") - 4
    assert _combat_value(sheet, "cmb") == _combat_value(before, "cmb") - 2
    assert _combat_value(sheet, "cmd") == _combat_value(before, "cmd") - 2  # GE modifier
    assert int(sheet["initiative"]) == int(before["initiative"]) - 2
    attacks = {w["key"]: int(w["attackBonus"]) for w in before["weaponAttacks"]}
    assert "hauptwaffe" in attacks
    after = {w["key"]: int(w["attackBonus"]) for w in sheet["weaponAttacks"]}
    assert after["hauptwaffe"] == attacks["hauptwaffe"] - 2

    # Grappled twice is still just grappled.
    again = _activate_condition(client, character_id, RINGEND_CONDITION_ID)
    assert _score(again, "GE") == _score(sheet, "GE")
    assert _combat_value(again, "cmb") == _combat_value(sheet, "cmb")


def test_im_haltegriff_is_flat_footed_with_ac_penalty_and_replaces_ringend(
    client: TestClient, db_session: Session
) -> None:
    character_id = _create_character(client, db_session)
    seed_conditions(db_session)
    before = client.get(f"/api/characters/{character_id}").json()
    # Dodge bonus that must not count while pinned.
    _activate_condition(client, character_id, VOLLE_VERTEIDIGUNG_CONDITION_ID)
    _activate_condition(client, character_id, RINGEND_CONDITION_ID)

    sheet = _activate_condition(client, character_id, IM_HALTEGRIFF_CONDITION_ID)
    dex_mod = int(next(a["mod"] for a in before["abilities"] if a["key"] == "GE"))
    assert sheet["armorClassFlatFooted"] == before["armorClassFlatFooted"] - 4
    assert sheet["armorClass"] == before["armorClassFlatFooted"] - 4 + min(dex_mod, 0)
    assert sum(e["value"] for e in sheet["armorClassBreakdown"]) == sheet["armorClass"]
    # Not cumulative: Ringend's own penalties are gone.
    assert _score(sheet, "GE") == _score(before, "GE")
    assert _combat_value(sheet, "cmb") == _combat_value(before, "cmb")


def test_kranichstil_reduces_defensiv_kaempfen_penalty_and_adds_dodge_bonus(
    client: TestClient, db_session: Session
) -> None:
    """`rules/feats.py`'s `_kranichstil` — modeled as passive (like
    Ausweichen), reacting to whichever of `DEFENSIV_KAEMPFEN_CONDITION_ID`/
    `VOLLE_VERTEIDIGUNG_CONDITION_ID` is currently active rather than its own
    activatable toggle (2026-09-23 conversation). `activate_effect` doesn't
    check feat prerequisites (roadmap slice 6, same gap
    `test_entfesselter_barbar_kampfrausch_applies_ac_will_attack_damage_and_temp_hp`
    already relies on), so the test character doesn't need Kranichstil's own
    prerequisites (Ausweichen, Verbesserter waffenloser Schlag, GAB +2)."""
    seed_conditions(db_session)
    kranichstil_id = _feat_id(client, db_session, "Kranichstil")
    user_id = _create_user(client)
    race_id = _elf_race_id(client, db_session)
    character_id = client.post(
        "/api/characters",
        json=_character_payload(user_id, race_id, db_session, feats=[_feat_selection(kranichstil_id)]),
    ).json()["id"]
    langschwert_id = _item_id(client, db_session, "Langschwert")
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": langschwert_id, "quantity": 1})
    client.put(f"/api/characters/{character_id}/slots/hauptwaffe", json={"item_id": langschwert_id})

    baseline = client.get(f"/api/characters/{character_id}").json()
    baseline_ac = baseline["armorClass"]
    baseline_attack = int(next(w for w in baseline["weaponAttacks"] if w["key"] == "hauptwaffe")["attackBonus"])

    client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "condition", "source_id": str(DEFENSIV_KAEMPFEN_CONDITION_ID)},
    )

    sheet = client.get(f"/api/characters/{character_id}").json()
    assert sheet["armorClass"] == baseline_ac + 3  # +2 Defensiv kämpfen, +1 Kranichstil
    weapon = next(w for w in sheet["weaponAttacks"] if w["key"] == "hauptwaffe")
    assert weapon["attackBonus"] == _fmt(baseline_attack - 2)  # -4 Malus, +2 Kranichstil-Ausgleich


def test_bestientotem_natural_armor_bonus_scales_with_barbarian_level(
    client: TestClient, db_session: Session
) -> None:
    """`_bestientotem` (`rules/classes/barbarian.py`) — PRD text ("Im
    Kampfrausch erhält der Barbar einen Bonus von +1 auf seine natürliche
    Rüstung. Dieser Bonus steigt um weitere +1 für jeweils vier Stufen des
    Barbaren.") scales off the barbarian's *total* level with no "beyond
    6th" offset the real-book English version has — `min_level: 6` only
    gates selecting the power. Regression test for a bug where the handler
    used `1 + max(0, level - 6) // 4` (would give +0 at 6th level) instead
    of the correct flat `level // 4` (+1 at 6th, matching the PRD's stated
    starting bonus)."""
    race_id = _elf_race_id(client, db_session)
    response = client.post(
        "/api/characters",
        json=_character_payload(
            _create_user(client),
            race_id,
            db_session,
            classes=[
                {
                    "class_name": "Entfesselter Barbar",
                    "level": 6,
                    "options": {"kampfrauschkraft": ["Bestientotem, Schwächeres", "Bestientotem"]},
                }
            ],
        ),
    )
    assert response.status_code == 201
    character_id = response.json()["id"]

    baseline_ac = client.get(f"/api/characters/{character_id}").json()["armorClass"]

    activation = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "class_ability", "source_id": KAMPFRAUSCH_ENTFESSELTER_BARBAR_ID},
    )
    assert activation.status_code == 201

    raging_ac = client.get(f"/api/characters/{character_id}").json()["armorClass"]
    # Kampfrausch's own -2 AC penalty plus Bestientotem's +1 natural armor
    # (6th-level barbarian: 6 // 4 = 1) nets to -1.
    assert raging_ac == baseline_ac - 1


MAGIERRUESTUNG_SPELL_ID = "b987fa2d-d38f-5913-8073-93a4f671a92e"
SCHILD_DES_GLAUBENS_SPELL_ID = "ced7dda5-77df-53f3-8028-bde2dc433fd2"


def test_sheet_exposes_duration_rounds_per_level_for_scaling_duration_spells(
    client: TestClient, db_session: Session
) -> None:
    """`BaseSpell.duration_rounds_per_level` (`_build_external_spells`,
    `sheet.py`) — lets the activation popup recompute a "X/Stufe" spell's
    duration live from whatever caster level the player enters, since a flat
    `defaultDurationRounds` can't represent a duration that depends on a
    value entered in the same form. `externalSpells` (not
    `activatableSpells`, which no longer lists known/prepared spells at all
    — see that function's own docstring) is where this is actually visible
    today: someone else's caster targeting this character with either spell
    still needs the same live pre-fill."""
    character_id = _create_character(client, db_session)
    seed_classes(db_session)
    seed_class_options(db_session)
    seed_spells(db_session)

    sheet = client.get(f"/api/characters/{character_id}").json()
    schild = next(s for s in sheet["externalSpells"] if s["key"] == SCHILD_DES_GLAUBENS_SPELL_ID)
    assert schild["durationRoundsPerLevel"] == 10
    magierruestung = next(s for s in sheet["externalSpells"] if s["key"] == MAGIERRUESTUNG_SPELL_ID)
    assert magierruestung["durationRoundsPerLevel"] == 600


def test_schild_des_glaubens_deflection_bonus_scales_with_level_and_caps_at_5(
    client: TestClient, db_session: Session
) -> None:
    """`_schild_des_glaubens` (`rules/effects.py`) — PRD text: "+2 [...]
    +1 pro sechs Zauberstufen (maximaler Ablenkungsbonus von +5 auf der
    18. Stufe)". Unlike Magierrüstung's flat bonus, this one reads the
    caster level entered at activation (`CharacterEffect.level`)."""
    character_id = _create_character(client, db_session)
    seed_classes(db_session)
    seed_class_options(db_session)
    seed_spells(db_session)
    baseline_ac = client.get(f"/api/characters/{character_id}").json()["armorClass"]

    level1 = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "spell", "source_id": SCHILD_DES_GLAUBENS_SPELL_ID, "level": 1, "duration_remaining": 10},
    )
    assert level1.status_code == 201
    assert client.get(f"/api/characters/{character_id}").json()["armorClass"] == baseline_ac + 2
    client.delete(f"/api/characters/{character_id}/effects/{level1.json()['id']}")

    # 24th level (above the "18th level" cap) still only ever gives +5, not +6.
    high_level = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "spell", "source_id": SCHILD_DES_GLAUBENS_SPELL_ID, "level": 24, "duration_remaining": 240},
    )
    assert high_level.status_code == 201
    assert client.get(f"/api/characters/{character_id}").json()["armorClass"] == baseline_ac + 5


def test_schild_des_glaubens_two_instances_do_not_stack(client: TestClient, db_session: Session) -> None:
    """A "deflection"-type bonus (`modifiers.py`'s own docstring calls this
    out as a capped type) — two independent castings at different levels
    must cap at the higher value, not add together."""
    character_id = _create_character(client, db_session)
    seed_classes(db_session)
    seed_class_options(db_session)
    seed_spells(db_session)
    baseline_ac = client.get(f"/api/characters/{character_id}").json()["armorClass"]

    client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "spell", "source_id": SCHILD_DES_GLAUBENS_SPELL_ID, "level": 1, "duration_remaining": 10},
    )
    client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "spell", "source_id": SCHILD_DES_GLAUBENS_SPELL_ID, "level": 12, "duration_remaining": 120},
    )
    # +2 (level 1) and +4 (level 12) present at once -> capped at +4, not +6.
    assert client.get(f"/api/characters/{character_id}").json()["armorClass"] == baseline_ac + 4


def test_casting_known_persistent_effect_spell_spends_a_slot_and_applies_its_effect(
    client: TestClient, db_session: Session
) -> None:
    """Regression for a real bug a player hit: activating Schild des
    Glaubens from "Verfügbare Optionen" (`POST .../effects`) never spent a
    daily spell slot, and casting it from the spell list (`POST
    .../spells/{id}/cast`) never applied its AC bonus -- two entirely
    disconnected actions. `cast_spell` (`routers/characters.py`, 2026-09-05)
    now creates the `CharacterEffect` itself on a successful cast, using
    this casting's own already-resolved `class_level` (not asked of the
    player) rather than requiring a separate `POST .../effects` call.

    Mystiker (spontaneous caster) exercises the shared-pool branch of
    `cast_spell`; the grade-1 pool here is 7 (Stufe 1, INT-mod-driven bonus
    spells irrelevant to CHA-cast Mystiker -- same fixture math as
    `test_luftbarriere_bills_one_whole_hour_per_activation...`'s sibling
    tests use for this same character)."""
    user_id = _create_user(client)
    race_id = _elf_race_id(client, db_session)
    seed_classes(db_session)
    seed_class_options(db_session)  # base_class_spell_grants.option_choice_id FKs here
    seed_spells(db_session)
    mystiker_id = db_session.query(BaseClass).filter_by(name="Mystiker").one().id
    response = client.post(
        "/api/characters",
        json=_character_payload(
            user_id,
            race_id,
            db_session,
            classes=[{"class_name": "Mystiker", "level": 1}],
            spell_ids={str(mystiker_id): [SCHILD_DES_GLAUBENS_SPELL_ID]},
        ),
    )
    assert response.status_code == 201
    character_id = response.json()["id"]

    baseline = client.get(f"/api/characters/{character_id}").json()
    baseline_ac = baseline["armorClass"]
    grade1 = next(g for g in baseline["spellsKnown"] if g["grade"] == 1)
    slots_before = grade1["slotsAvailable"]

    cast = client.post(
        f"/api/characters/{character_id}/spells/{SCHILD_DES_GLAUBENS_SPELL_ID}/cast",
        json={"base_class_id": str(mystiker_id)},
    )
    assert cast.status_code == 200

    sheet = client.get(f"/api/characters/{character_id}").json()
    # The daily slot was spent...
    grade1 = next(g for g in sheet["spellsKnown"] if g["grade"] == 1)
    assert grade1["slotsAvailable"] == slots_before - 1
    # ...and the effect was actually applied (+2 deflection at 1st level).
    assert sheet["armorClass"] == baseline_ac + 2
    active = next(e for e in sheet["activeEffects"] if e["sourceId"] == SCHILD_DES_GLAUBENS_SPELL_ID)
    assert active["level"] == 1


def test_sheet_lists_touch_range_spell_as_external_even_when_unknown(
    client: TestClient, db_session: Session
) -> None:
    """`_build_external_spells` (`sheet.py`) — Magierrüstung's `range` is
    "Berührung" (touch), not "Persönlich", so another character's caster can
    cast it on this one regardless of whether *this* character knows the
    spell at all (e.g. a non-caster fighter buffed by the party's wizard).
    It must therefore show up in `externalSpells` even for a character with
    no known spells, and must NOT show up in `activatableSpells` (that list
    stays gated to spells this character actually knows, see
    `test_sheet_lists_active_effects_and_activatable_sources`)."""
    character_id = _create_character(client, db_session)
    seed_classes(db_session)
    seed_class_options(db_session)
    seed_spells(db_session)

    sheet = client.get(f"/api/characters/{character_id}").json()
    assert sheet["activatableSpells"] == []
    assert any(s["key"] == MAGIERRUESTUNG_SPELL_ID for s in sheet["externalSpells"])

    # Still activatable despite not being "known" — the endpoint never
    # gated on ownership (roadmap slice 6's legality checks, not yet built).
    activation = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "spell", "source_id": MAGIERRUESTUNG_SPELL_ID, "duration_remaining": 30},
    )
    assert activation.status_code == 201


def test_magierruestung_applies_armor_bonus_and_does_not_stack_with_worn_armor(
    client: TestClient, db_session: Session
) -> None:
    """`_magierruestung` (`rules/effects.py`) — real seeded content
    (`base_spells.json`), already `is_persistent_effect`, no stand-in row
    needed. Unarmored, activating it should raise `armorClass` by exactly
    +4; worn armor's own "armor"-type bonus must cap it instead of stacking
    (RAW: Magierrüstung does nothing on top of real armor) — same
    same-type-cap rule `stack()` already applies everywhere else."""
    character_id = _create_character(client, db_session)
    seed_classes(db_session)  # base_class_spells FKs into base_classes
    seed_class_options(db_session)  # base_class_spell_grants.option_choice_id FKs here
    seed_spells(db_session)

    unarmored_ac = client.get(f"/api/characters/{character_id}").json()["armorClass"]

    activation = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "spell", "source_id": MAGIERRUESTUNG_SPELL_ID, "level": 3, "duration_remaining": 30},
    )
    assert activation.status_code == 201
    assert client.get(f"/api/characters/{character_id}").json()["armorClass"] == unarmored_ac + 4

    lederruestung_id = _item_id(client, db_session, "Lederrüstung")  # +2 AC
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": lederruestung_id, "quantity": 1})
    client.put(f"/api/characters/{character_id}/slots/ruestung", json={"item_id": lederruestung_id})

    armored_and_spelled_ac = client.get(f"/api/characters/{character_id}").json()["armorClass"]
    # Lederrüstung's own +2 armor bonus is lower than Magierrüstung's +4, so
    # only the +4 counts — not both, and not a switch back to +2.
    assert armored_and_spelled_ac == unarmored_ac + 4


SCHILD_SPELL_ID = "47eb5796-5854-5b81-81a0-5484783b1e8a"


def test_schild_applies_shield_bonus_stacks_with_magierruestung_but_not_with_carried_shield(
    client: TestClient, db_session: Session
) -> None:
    """`_schild` (`rules/effects.py`) — +4 shield bonus to AC. A "shield"
    type, so it adds on top of Magierrüstung's "armor" bonus, but a carried
    shield's own (lower) shield bonus is capped by it rather than added."""
    character_id = _create_character(client, db_session)
    seed_classes(db_session)
    seed_class_options(db_session)
    seed_spells(db_session)

    base_ac = client.get(f"/api/characters/{character_id}").json()["armorClass"]

    activation = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "spell", "source_id": SCHILD_SPELL_ID, "level": 1, "duration_remaining": 10},
    )
    assert activation.status_code == 201
    assert client.get(f"/api/characters/{character_id}").json()["armorClass"] == base_ac + 4

    client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "spell", "source_id": MAGIERRUESTUNG_SPELL_ID, "level": 1, "duration_remaining": 600},
    )
    assert client.get(f"/api/characters/{character_id}").json()["armorClass"] == base_ac + 8

    schild_item_id = _item_id(client, db_session, "Schwerer Stahlschild")  # +2 shield bonus
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": schild_item_id, "quantity": 1})
    client.put(f"/api/characters/{character_id}/slots/schild", json={"item_id": schild_item_id})
    assert client.get(f"/api/characters/{character_id}").json()["armorClass"] == base_ac + 8


def test_erneuerte_lebenskraft_action_hidden_until_raging(client: TestClient, db_session: Session) -> None:
    """`BaseClassAbility.requires_active_ability_id` gate (`sheet.py`'s
    `_build_actions`) — Erneuerte Lebenskraft is RAW only usable while
    raging, so it must be absent from "Aktuelle Optionen" until Kampfrausch
    is actually active, and disappear again once the rage effect ends."""
    user_id = _create_user(client)
    race_id = _elf_race_id(client, db_session)
    response = client.post(
        "/api/characters",
        json=_character_payload(
            user_id,
            race_id,
            db_session,
            classes=[
                {
                    "class_name": "Entfesselter Barbar",
                    "level": 4,
                    "options": {"kampfrauschkraft": ["Erneuerte Lebenskraft"]},
                }
            ],
        ),
    )
    assert response.status_code == 201
    character_id = response.json()["id"]

    def _erneuerte_lebenskraft_action() -> dict | None:
        sheet = client.get(f"/api/characters/{character_id}").json()
        return next((a for a in sheet["actions"] if a["name"] == "Erneuerte Lebenskraft"), None)

    assert _erneuerte_lebenskraft_action() is None

    activation = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "class_ability", "source_id": KAMPFRAUSCH_ENTFESSELTER_BARBAR_ID},
    )
    assert activation.status_code == 201

    action = _erneuerte_lebenskraft_action()
    assert action is not None
    assert action["sourceType"] == "class_ability"
    assert action["usesRemainingToday"] == 1

    client.delete(f"/api/characters/{character_id}/effects/{activation.json()['id']}")
    assert _erneuerte_lebenskraft_action() is None


def _create_entfesselter_barbar(client: TestClient, db_session: Session) -> str:
    """A real Entfesselter Barbar (unlike `test_items.py`'s generic
    `_create_character`, a level-1 Waldläufer) — Kampfrausch must actually be
    *granted* (`base_class_ability_grants.json`, level 1) to show up in
    `activatableClassAbilities` (gated by `granted_ability_ids`, unlike
    `activate_effect` itself which skips legality checks, see
    `test_entfesselter_barbar_kampfrausch_applies_ac_will_attack_damage_and_temp_hp`),
    needed to read the daily-pool description off the sheet below."""
    user_id = _create_user(client)
    race_id = _elf_race_id(client, db_session)
    payload = _character_payload(user_id, race_id, db_session, classes=[{"class_name": "Entfesselter Barbar", "level": 1}])
    response = client.post("/api/characters", json=payload)
    assert response.status_code == 201
    return response.json()["id"]


def test_kampfrausch_daily_pool_shared_across_activations_and_auto_ends(
    client: TestClient, db_session: Session
) -> None:
    """Rounds/day (`rules/daily_limits.py`) is a real shared pool, not a
    per-activation duration: KO mod 0 (Elf -2 KON on base 13) + 1
    Entfesselter-Barbar level -> `0 + 2 + 2*1 = 4` rounds/day. Advancing past
    that auto-ends the rage, grants Erschöpft (`ON_END`), and drops the temp
    HP (`TEMP_HP_GRANTS`) — `_expire_effect`'s shared cleanup, exercised
    here via the round-tick path rather than manual removal (see the next
    test for that path)."""
    character_id = _create_entfesselter_barbar(client, db_session)
    baseline = client.get(f"/api/characters/{character_id}").json()
    baseline_ac = baseline["armorClass"]

    client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "class_ability", "source_id": KAMPFRAUSCH_ENTFESSELTER_BARBAR_ID},
    )

    def kampfrausch_entry(sheet: dict) -> dict:
        return next(a for a in sheet["activatableClassAbilities"] if a["key"] == KAMPFRAUSCH_ENTFESSELTER_BARBAR_ID)

    sheet = client.get(f"/api/characters/{character_id}").json()
    assert kampfrausch_entry(sheet)["description"] == "4 von 4 Runden heute übrig"

    result = client.post(f"/api/characters/{character_id}/advance-time", json={"unit": "round"}).json()
    assert len(result) == 1 and result[0]["source_id"] == KAMPFRAUSCH_ENTFESSELTER_BARBAR_ID

    sheet = client.get(f"/api/characters/{character_id}").json()
    assert kampfrausch_entry(sheet)["description"] == "3 von 4 Runden heute übrig"
    assert sheet["hp"]["temporary"] == 2
    # Same number, but on the *active* effect's own seal (`dailyLimitRemaining`/`Total`) — this is
    # what the frontend shows instead of a bare "bis Entfernen" while a DAILY_LIMITS ability with no
    # fixed `durationRemaining` of its own (like Kampfrausch) is active.
    active_kampfrausch = next(e for e in sheet["activeEffects"] if e["sourceId"] == KAMPFRAUSCH_ENTFESSELTER_BARBAR_ID)
    assert active_kampfrausch["dailyLimitRemaining"] == 3
    assert active_kampfrausch["dailyLimitTotal"] == 4
    assert active_kampfrausch["durationRemaining"] is None

    # Spend the remaining 3 rounds one at a time; only the last tick should end it.
    for expected_remaining in (2, 1, 0):
        result = client.post(f"/api/characters/{character_id}/advance-time", json={"unit": "round"}).json()
        if expected_remaining > 0:
            assert len(result) == 1 and result[0]["source_id"] == KAMPFRAUSCH_ENTFESSELTER_BARBAR_ID
        else:
            assert len(result) == 1
            assert result[0]["source_type"] == "condition"
            assert result[0]["source_id"] == ERSCHOPFT_CONDITION_ID
            assert result[0]["duration_remaining"] == 10
        sheet = client.get(f"/api/characters/{character_id}").json()
        assert kampfrausch_entry(sheet)["description"] == f"{expected_remaining} von 4 Runden heute übrig"

    # Erschöpft's own -2 GE (`rules/effects.py`) drops the Dex mod by 1, so AC
    # settles one point *below* the pre-rage baseline, not back at it —
    # Kampfrausch's -2 AC penalty is gone, but its automatic Erschöpft
    # follow-up now has a real numeric effect of its own.
    assert sheet["armorClass"] == baseline_ac - 1
    assert sheet["hp"]["temporary"] == 0

    # Pool exhausted: reactivating the same day is rejected.
    response = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "class_ability", "source_id": KAMPFRAUSCH_ENTFESSELTER_BARBAR_ID},
    )
    assert response.status_code == 422

    # A full rest restores it.
    client.post(f"/api/characters/{character_id}/rest")
    sheet = client.get(f"/api/characters/{character_id}").json()
    assert kampfrausch_entry(sheet)["description"] == "4 von 4 Runden heute übrig"


def test_kampfrausch_manual_end_preserves_pool_and_grants_erschoepft(
    client: TestClient, db_session: Session
) -> None:
    """Ending rage early (DELETE, not exhausting the pool) still runs
    `_expire_effect`'s cleanup, and — unlike the old behavior — must *not*
    reset the daily pool back to fresh: `record_usage` already persisted
    what was actually spent via `advance_time`, independent of the
    `CharacterEffect` row's own lifecycle, so reactivating later the same
    day resumes from the correct remainder rather than a fresh one."""
    seed_conditions(db_session)  # Erschöpft must resolve against the catalog for `activeEffects`
    character_id = _create_entfesselter_barbar(client, db_session)
    baseline = client.get(f"/api/characters/{character_id}").json()

    effect_id = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "class_ability", "source_id": KAMPFRAUSCH_ENTFESSELTER_BARBAR_ID},
    ).json()["id"]
    client.post(f"/api/characters/{character_id}/advance-time", json={"unit": "round"})  # spends 1 of 4

    response = client.delete(f"/api/characters/{character_id}/effects/{effect_id}")
    assert response.status_code == 204

    sheet = client.get(f"/api/characters/{character_id}").json()
    # Same -1 as the auto-end test above: Erschöpft's -2 GE (`rules/effects.py`)
    # drops Dex mod by 1, so AC lands one point below the pre-rage baseline.
    assert sheet["armorClass"] == baseline["armorClass"] - 1
    assert sheet["hp"]["temporary"] == 0
    erschoepft = next(e for e in sheet["activeEffects"] if e["sourceId"] == ERSCHOPFT_CONDITION_ID)
    assert erschoepft["durationRemaining"] == 10
    kampfrausch = next(a for a in sheet["activatableClassAbilities"] if a["key"] == KAMPFRAUSCH_ENTFESSELTER_BARBAR_ID)
    assert kampfrausch["description"] == "3 von 4 Runden heute übrig"

    # Reactivating resumes from the preserved 3 rounds, not a fresh 4.
    reactivate = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "class_ability", "source_id": KAMPFRAUSCH_ENTFESSELTER_BARBAR_ID},
    )
    assert reactivate.status_code == 201
    sheet = client.get(f"/api/characters/{character_id}").json()
    kampfrausch = next(a for a in sheet["activatableClassAbilities"] if a["key"] == KAMPFRAUSCH_ENTFESSELTER_BARBAR_ID)
    assert kampfrausch["description"] == "3 von 4 Runden heute übrig"


LUFTBARRIERE_ABILITY_ID = "71b3df2b-2528-5c08-b734-ceec9643538b"


def _create_mystiker_with_luftbarriere(client: TestClient, db_session: Session, level: int = 1) -> str:
    user_id = _create_user(client)
    race_id = _elf_race_id(client, db_session)
    response = client.post(
        "/api/characters",
        json=_character_payload(
            user_id,
            race_id,
            db_session,
            classes=[
                {
                    "class_name": "Mystiker",
                    "level": level,
                    "options": {"mystery": ["Wind"], "revelation": ["Luftbarriere"]},
                }
            ],
        ),
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_luftbarriere_bills_one_whole_hour_per_activation_regardless_of_actual_duration(
    client: TestClient, db_session: Session
) -> None:
    """`_luftbarriere`/`_luftbarriere_hours_per_day` (`rules/classes/mystiker.py`)
    — PRD text: "täglich für 1 Stunde für je eine deiner Stufen als Mystiker
    [...] muss nicht aufeinander folgen, wird aber in Einheiten von jeweils
    1 Stunde abgerechnet." Modeled like Kampfmagus's Arkaner Vorrat
    (`POOL_COST_AT_ACTIVATION`): the daily hour pool is charged once, in
    full, at activation — not accrued via `advance_time`'s generic per-round
    debit the way Kampfrausch's rounds/day pool is — so ending the effect
    early (or a single round ticking by while it's active) never charges a
    second, partial hour."""
    character_id = _create_mystiker_with_luftbarriere(client, db_session, level=1)
    baseline_ac = client.get(f"/api/characters/{character_id}").json()["armorClass"]

    def luftbarriere_entry(sheet: dict) -> dict:
        return next(a for a in sheet["activatableClassAbilities"] if a["key"] == LUFTBARRIERE_ABILITY_ID)

    sheet = client.get(f"/api/characters/{character_id}").json()
    entry = luftbarriere_entry(sheet)
    assert entry["description"] == "1 von 1 Stunden heute übrig"
    # `default_duration_rounds: 600` (base_class_abilities.json) pre-fills the
    # activation popup's duration field to exactly one hour.
    assert entry["defaultDurationRounds"] == 600

    activation = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "class_ability", "source_id": LUFTBARRIERE_ABILITY_ID, "duration_remaining": 600},
    )
    assert activation.status_code == 201

    sheet = client.get(f"/api/characters/{character_id}").json()
    assert sheet["armorClass"] == baseline_ac + 4
    assert luftbarriere_entry(sheet)["description"] == "0 von 1 Stunden heute übrig"
    active = next(e for e in sheet["activeEffects"] if e["sourceId"] == LUFTBARRIERE_ABILITY_ID)
    assert active["dailyLimitRemaining"] == 0
    assert active["dailyLimitTotal"] == 1
    assert active["durationRemaining"] == 600

    # A round ticking by must not charge a second hour on top of the flat
    # activation cost — only `durationRemaining` moves.
    client.post(f"/api/characters/{character_id}/advance-time", json={"unit": "round"})
    sheet = client.get(f"/api/characters/{character_id}").json()
    assert luftbarriere_entry(sheet)["description"] == "0 von 1 Stunden heute übrig"
    active = next(e for e in sheet["activeEffects"] if e["sourceId"] == LUFTBARRIERE_ABILITY_ID)
    assert active["durationRemaining"] == 599

    # Pool exhausted: a second, independent activation the same day is rejected.
    second = client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "class_ability", "source_id": LUFTBARRIERE_ABILITY_ID, "duration_remaining": 600},
    )
    assert second.status_code == 422

    # Running out the remaining 599 rounds ends the effect on its own
    # (duration, not the already-spent pool) and the armor bonus disappears.
    client.post(f"/api/characters/{character_id}/advance-time", json={"unit": "hour"})
    sheet = client.get(f"/api/characters/{character_id}").json()
    assert sheet["armorClass"] == baseline_ac
    assert sheet["activeEffects"] == []
    assert luftbarriere_entry(sheet)["description"] == "0 von 1 Stunden heute übrig"

    # A full rest restores the daily pool.
    client.post(f"/api/characters/{character_id}/rest")
    sheet = client.get(f"/api/characters/{character_id}").json()
    assert luftbarriere_entry(sheet)["description"] == "1 von 1 Stunden heute übrig"


def test_luftbarriere_armor_bonus_scales_at_level_7_and_beyond(client: TestClient, db_session: Session) -> None:
    """"Der Rüstungsbonus steigt auf der 7. Stufe und danach alle vier
    weiteren Stufen als Mystiker um +2" — regression for the level-scaling
    formula (`4 + 2 * max(0, (level - 3) // 4)`): flat +4 through 6th,
    +6 from 7th, +8 from 11th."""
    character_id = _create_mystiker_with_luftbarriere(client, db_session, level=11)
    baseline_ac = client.get(f"/api/characters/{character_id}").json()["armorClass"]

    client.post(
        f"/api/characters/{character_id}/effects",
        json={"source_type": "class_ability", "source_id": LUFTBARRIERE_ABILITY_ID, "duration_remaining": 600},
    )
    sheet = client.get(f"/api/characters/{character_id}").json()
    assert sheet["armorClass"] == baseline_ac + 8
    luftbarriere_bonus = next(b for b in sheet["armorClassBreakdown"] if b["label"] == "Luftbarriere")
    assert luftbarriere_bonus["value"] == 8


FESTE_HOFFNUNG_SPELL_ID = "03c4b42b-ce5d-5b42-a18f-84e2a9ad3637"


@pytest.mark.parametrize(("weapon", "damage_with_bonus"), [("Langschwert", "1W8+2 H"), ("Langbogen", "1W8+2 S")])
def test_feste_hoffnung_morale_bonus_and_cap_with_kampfrausch(
    client: TestClient, db_session: Session, weapon: str, damage_with_bonus: str
) -> None:
    """`_feste_hoffnung` (`rules/effects.py`): +2 morale on saves, weapon
    attacks/damage (melee and ranged), CMB, initiative and every skill — and
    no double-counting with Kampfrausch's own +2 morale on melee."""
    character_id = _create_character(client, db_session)
    seed_classes(db_session)
    seed_class_options(db_session)
    seed_spells(db_session)
    item_id = _item_id(client, db_session, weapon)
    client.post(f"/api/characters/{character_id}/gear", json={"item_id": item_id, "quantity": 1})
    assert client.put(f"/api/characters/{character_id}/slots/hauptwaffe", json={"item_id": item_id}).status_code == 200

    def values() -> dict[str, dict[str, int]]:
        sheet = client.get(f"/api/characters/{character_id}").json()
        return {
            "saves": {s["key"]: int(s["value"]) for s in sheet["saves"]},
            "skills": {s["key"]: int(s["value"]) for s in sheet["skills"]},
            "attacks": {w["key"]: int(w["attackBonus"]) for w in sheet["weaponAttacks"]},
            "other": {
                "initiative": int(sheet["initiative"]),
                "cmb": int(next(c["value"] for c in sheet["combat"] if c["key"] == "cmb")),
            },
        }

    def damage() -> str:
        sheet = client.get(f"/api/characters/{character_id}").json()
        return next(w["damage"] for w in sheet["weaponAttacks"] if w["key"] == "hauptwaffe")

    before = values()
    assert "hauptwaffe" in before["attacks"]
    sheet = client.get(f"/api/characters/{character_id}").json()
    offered = next(s for s in sheet["externalSpells"] if s["key"] == FESTE_HOFFNUNG_SPELL_ID)
    assert offered["durationRoundsPerLevel"] == 10

    effect = {"source_type": "spell", "source_id": FESTE_HOFFNUNG_SPELL_ID, "level": 7, "duration_remaining": 70}
    assert client.post(f"/api/characters/{character_id}/effects", json=effect).status_code == 201
    plus_two = {group: {key: value + 2 for key, value in rows.items()} for group, rows in before.items()}
    assert values() == plus_two
    assert damage() == damage_with_bonus

    # A second casting is the same morale bonus, and so is Kampfrausch's.
    client.post(f"/api/characters/{character_id}/effects", json=effect)
    rage = {"source_type": "class_ability", "source_id": KAMPFRAUSCH_ENTFESSELTER_BARBAR_ID}
    assert client.post(f"/api/characters/{character_id}/effects", json=rage).status_code == 201
    assert values() == plus_two
    assert damage() == damage_with_bonus
