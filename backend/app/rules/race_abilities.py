"""Handler registry for racial ability effects (see CLAUDE.md: composition —
what a race grants — stays data; computing what an ability actually does
stays code). Feeds `rules/handlers.py`'s unified `HANDLERS`, the one registry
every consumer (ability-score composition here, land speed in
`rules/speed.py`) looks up by ability UUID — see that module for why.

First family migrated (2026-08-10) to the uniform `CharacterContext` handler
signature (`rules/context.py`, `roadmap.md`'s "Uniform CharacterContext
handler signature") — every call site now passes a `CharacterContext`, even
though `_attribute_bonus` itself ignores it (a race's ability-score bonus is
never conditional on anything about the character). `rules/speed.py`'s and
`rules/effects.py`'s `HANDLERS`/`EFFECT_HANDLERS` haven't moved to this
signature yet (`todos.md`'s "Handler-Migration zu CharacterContext" tracks
the rest).

The ids below are literal, hand-frozen UUIDs — the *only* link between this
module and the matching rows in
`backend/app/fixtures/seed/base_race_abilities.json`. They are never derived
(no hashing, no lookup by name/description text): a row's id in the JSON
either equals one of these constants (and gets a handler here) or it
doesn't (and it's either registered by a sibling module — senses in
`senses.py`, speeds in `speed.py` — or a flavor-only ability with no
mechanical effect modeled yet). If you change an id here, update the JSON row to match,
and vice versa — nothing enforces the link automatically.

Ability-score bonuses are the main case; they're the same rulebook ability
across races (e.g. "+2 auf einen Attributswert" is one concept shared by
Human/Half-Elf/Half-Orc), so each occurring (attribute, value) combination
gets exactly one id/handler, reused by every race that grants it. Flat racial
skill bonuses (Halb-Ork's Einschüchternd — 2026-08-16) follow the same
"trivial one-liner" shape, just targeting `ModifierTarget.SKILL` instead of
`SCORE` — still small enough to live alongside the ability-score handlers
rather than needing their own file.

`ABILITY_ANY_PLUS2` ("Anpassungsfähig") is the one ability whose handler
returns `attribute=None` — the player picks at character creation. That
choice is modeled the same way as any other racial alternate-trait swap, not
as a special-cased scalar: each flex-granting race has 6 `is_alternate=True`
`RaceAbilityGrant` rows (one per `ABILITY_*_PLUS2`, reusing the same shared
catalog rows fixed-bonus races like Elf/Zwerg already use for their own
bonuses) plus matching `RaceAbilityReplacement` rows scoping each as
replacing `ABILITY_ANY_PLUS2` for that race. `ABILITY_ST_PLUS2` exists only
for this purpose today — no race grants a fixed +2 STÄ, so this is the sole
consumer of that catalog row. `routers/races.py`'s `resolve_flex_ability_id`
does the lookup; the character's actual pick is persisted as a
`CharacterRacialChoice` row, not a raw attribute-code column — the same
table optional alternate-trait picks use (see `routers/races.py`'s
`resolve_alt_trait`).
"""

import functools
from collections.abc import Callable
from uuid import UUID

from .context import CharacterContext
from .feats import INBEGRIFF_DES_KATZENVOLKES, SCHARFE_KRALLEN_MANIFESTATION
from .modifiers import Modifier, ModifierTarget, NaturalAttack
from .skill_ids import AKROBATIK_SKILL_ID, KLETTERN_SKILL_ID

# attribute=None means the player picks which attribute at character
# creation (e.g. Human's "Anpassungsfähig") — see module docstring above for
# how that choice is modeled/persisted.
ABILITY_GE_PLUS2 = UUID("8e4cf2e6-4510-4aa9-b2bb-9be8b47b0332")
ABILITY_IN_PLUS2 = UUID("dc5ec0fe-68ce-47e0-9d61-4a86f8f2e651")
ABILITY_IN_MINUS2 = UUID("900f8f27-d0d8-43ec-a8a8-8e2473e8b2c8")
ABILITY_KO_MINUS2 = UUID("f98fed0e-f32b-46c7-8575-34875bbab69a")
ABILITY_KO_PLUS2 = UUID("9a2bf962-3eee-41d6-acef-972fc4b65ec0")
ABILITY_WE_PLUS2 = UUID("f4278c92-0328-476d-818a-ae0ce9e0aaef")
ABILITY_WE_MINUS2 = UUID("71cd3345-96eb-4b2d-9d43-365a4d25af77")
ABILITY_CH_MINUS2 = UUID("15891f93-77b5-4ee2-85c2-3486fc7365e5")
ABILITY_CH_PLUS2 = UUID("1dfff0e2-95a6-4635-a76e-639a2dab82af")
ABILITY_ST_MINUS2 = UUID("8ccc99e8-00c5-4245-8fb0-73d7fcd5bbdb")
ABILITY_ST_PLUS2 = UUID("04d2de62-ece9-4345-be84-cf8bf00d94dd")
ABILITY_ST_PLUS4 = UUID("c73e6c2e-6d66-459e-8789-bd5510d2a155")
ABILITY_GE_PLUS4 = UUID("7d1f0c52-3b6a-4e0e-9a55-6f0b1c9e2a01")
ABILITY_ANY_PLUS2 = UUID("2756eef0-10f0-42d4-a6d4-10f0b44ec4be")

EINSCHUECHTERND = UUID("342e6626-6d77-47d5-a129-3a3ccc017088")
# `BaseSkill.id` for Einschüchtern (`base_skills.json`) — the one skill
# Einschüchternd's Volksbonus targets.
_EINSCHUECHTERN_SKILL_ID = "3c60b6e1-8c58-4ed0-9c3a-5e003b9da1cf"

# Halb-Ork alternate racial traits (`race_ability_grants.json`,
# `is_alternate=True`): "Bestiensinne" (replaces Orkische Wildheit, +2 on
# Wahrnehmung) and "Geübter Kletterer" (replaces Einschüchternd, +1 on
# Akrobatik and Klettern). Both say just "einen Bonus", so untyped.
HALBORK_BESTIENSINNE = UUID("9d4cb38d-bec5-4053-9c31-04bd68b527b8")
HALBORK_GEUEBTER_KLETTERER = UUID("30336a27-22b7-484f-8112-0d16658d638b")

GESCHAERFTE_SINNE = UUID("ed23acb8-348e-49b3-86f8-c7aaf7cdfdc1")
# `BaseSkill.id` for Wahrnehmung (`base_skills.json`) — the one skill
# Geschärfte Sinne's Volksbonus targets.
_WAHRNEHMUNG_SKILL_ID = "3d5d4e5f-c749-4346-a53b-2006bca05abb"

# Katzenvolk's "Natürlicher Jäger" (three skills at once, unlike
# Einschüchterend/Geschärfte Sinne above) and its "Kluge Katze" alternate
# trait (`race_ability_grants.json`, `is_alternate=True`; replaces
# Natürlicher Jäger per `race_ability_replacements.json`) — both flat,
# unconditional Volksboni, just spread across more than one skill, hence
# `_multi_skill_bonus` below instead of reusing `_skill_bonus`.
KATZENVOLK_NATUERLICHER_JAEGER = UUID("a6954dfd-1225-4d14-90e7-f8a1593151d8")
_HEIMLICHKEIT_SKILL_ID = "432bdbaa-0286-4203-a117-1dbc4d68056b"
_UEBERLEBENSKUNST_SKILL_ID = "1b9fe08d-09e0-46c8-8772-dd573cab6fff"

KATZENVOLK_KLUGE_KATZE = UUID("a1753e50-0f8b-4cc5-8a24-9652662bf2b8")
_BLUFFEN_SKILL_ID = "144fa65e-50ce-4eb7-b861-177692a86858"
_DIPLOMATIE_SKILL_ID = "b72e7417-7ae3-4ce1-8d8c-5c5a378c602c"
_MOTIV_ERKENNEN_SKILL_ID = "9a4debc2-0c8f-4461-9a37-bd667d8535ee"

# Aasimar's "Bewandert" (`import_aasimar.py`) and the flat skill-bonus
# clause of three of its alternate racial traits. Sprachenmeister/
# Himmelsgeboren/Unsterblicher Lebensfunke each say "einen Bonus von +2"
# (untyped, unlike Bewandert's Volksbonus). Sprachenmeister's second clause
# (two languages per Sprachenkunde rank) is a slot in `rules/languages.py`;
# the other two bundle clauses with no lever to hook into yet (+1 caster
# level for Gutes/Licht spells, +2 saves vs death effects and a once-a-day
# spell-like ability) — only the skill bonus is modeled, same partial
# approach as Lichtbringer below.
AASIMAR_BEWANDERT = UUID("c6ba1c4e-2587-48dc-9de8-7a8aa235cf44")
AASIMAR_SPRACHENMEISTER = UUID("67a751f6-2b89-4852-9d91-f369fe991749")
AASIMAR_HIMMELSGEBOREN = UUID("6580a1af-8d2f-40fb-8628-ceb9882aac6f")
AASIMAR_UNSTERBLICHER_LEBENSFUNKE = UUID("07425573-7c5c-4f65-881b-8fbd0a5381d3")
_SPRACHENKUNDE_SKILL_ID = "042a33bd-ac38-403f-b8aa-d4cfeb4db3c3"
_WISSEN_DIE_EBENEN_SKILL_ID = "80b9c08a-4cef-40d1-b446-caefccbff302"
_WISSEN_GESCHICHTE_SKILL_ID = "3870a249-e599-45b6-b19c-bfe38dc3d84f"

# Gnom (`import_gnom.py`): the skill bonuses of three alternate traits that
# don't depend on a player's pick. Forscher's second skill ("eine
# Wissensfertigkeit ihrer Wahl") needs a stored sub-pick and stays text, as
# do Eifrig and Akademiker entirely. Sprachbegabt's extra languages are a
# slot in `rules/languages.py`.
GNOM_FORSCHER = UUID("4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b08")
GNOM_MEISTERBASTLER = UUID("4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b0d")
GNOM_SPRACHBEGABT = UUID("4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b10")
_MECHANISMUS_AUSSCHALTEN_SKILL_ID = "6d850adc-a635-418f-8d72-e7dcbb878225"
_WISSEN_BAUKUNST_SKILL_ID = "cf1d814d-0811-4a88-b5d2-bca393c2fb74"
# +1 level for the fire bloodline's powers — read by `rules/classes/
# hexenmeister.py` through `CharacterContext.race_ability_ids`.
GNOM_PYROMANE = UUID("4d9e7a10-3c5b-4b8e-9f21-6a7c0e5d1b0f")

# Goblin (Monsterhandbuch, "Goblins als Charaktere").
GOBLIN_HEIMLICH_UND_BERITTEN = UUID("7d1f0c52-3b6a-4e0e-9a55-6f0b1c9e2a02")
GOBLINOID = UUID("7d1f0c52-3b6a-4e0e-9a55-6f0b1c9e2a03")
_REITEN_SKILL_ID = "ea28d7f8-2b92-42aa-93c9-89dd78987f09"

# Katzenvolk's "Katzenkrallen" alternate racial trait (`race_ability_grants.json`,
# `is_alternate=True`; replaces "Natürlicher Jäger" per
# `race_ability_replacements.json`) — two primary claw attacks, same shape
# as Halb-Ork's Reißzähne above, just two natural weapons instead of one
# (reusing the `NaturalAttack` count field the way
# `rules/classes/barbarian.py`'s Bestientotem, Schwächeres claws already
# do).
KATZENVOLK_KATZENKRALLEN = UUID("c2afeb4c-352e-44c9-b129-c9d41e3fda99")

# Halb-Ork's "Reißzähne" alternate racial trait (`race_ability_grants.json`,
# `is_alternate=True`; replaces "Orkische Wildheit" per
# `race_ability_replacements.json`) — a primary natural bite attack, 1W4
# piercing. Not in `HANDLERS` below: it produces a `NaturalAttack`, not a
# `Modifier`, so it lives in this module's own `NATURAL_ATTACK_HANDLERS`
# instead (merged into `rules/handlers.py`'s registry of the same name,
# same "each family owns its own slice" pattern `HANDLERS` already uses).
REISSZAEHNE_ABILITY_ID = UUID("91b06165-05ad-47b7-9732-18bdf36e1536")

# Elf's "Elfische Waffenvertrautheit" — proficiency with six specific
# weapons regardless of category (composition here is a fixed rulebook
# list, not a per-character choice, unlike Kensai's own free weapon pick,
# `rules/classes/kampfmagus.py`'s `KENSAI_WEAPON_CHOICE_ABILITY_ID`). Not in
# `HANDLERS` below: it produces exact `BaseItem` ids, not a `Modifier`, so it
# lives in this module's own `WEAPON_PROFICIENCY_HANDLERS` instead (merged
# into `rules/handlers.py`'s registry of the same name, same "each family
# owns its own slice" pattern `HANDLERS` already uses). `sheet.py`'s
# `build_character_sheet` folds the resolved ids into `chosen_weapon_ids`
# alongside a Kensai's own weapon choice, since both answer the same "is
# this exact weapon id one I'm proficient with" question `_build_weapon_attacks`
# checks (`rules/proficiency.py`'s module docstring).
#
# Doesn't model the accompanying "and treats any weapon with the word
# 'elven' in its name as a martial weapon" clause — no class in this
# codebase's data grants blanket martial proficiency without also granting
# this ability, so no character today could actually benefit from that
# reclassification (the one "elven"-named item in the catalog, Elf.
# Krummschwert, is seeded `exotic` and stays that way until that gap
# matters).
ELFISCHE_WAFFENVERTRAUTHEIT_ABILITY_ID = UUID("664e83f2-f9b0-415c-b9af-f5cdea9ee2ca")
ELFISCHE_WAFFENVERTRAUTHEIT_WEAPON_IDS = frozenset(
    UUID(item_id)
    for item_id in (
        "daf1f306-9507-4114-92f5-ce38704120e2",  # Langbogen
        "fbd233ff-bc1a-520f-8ce7-0b07b0c31b88",  # Kompositbogen, lang
        "834292ec-52a3-4b4d-b315-ed8158c85ea5",  # Kurzbogen
        "9eb7a321-3eda-5dd9-ab0d-f658f4044592",  # Kompositbogen, kurz
        "afbdea17-7394-47cb-adfb-e205a410b4ec",  # Langschwert
        "39672b63-1356-4b0b-964c-73f14290ced4",  # Rapier
    )
)


def _attribute_bonus(context: CharacterContext, *, attribute: str | None, value: int) -> list[Modifier]:
    # Unconditional (a race's ability-score bonus never depends on anything
    # about the character it's granted to), so `context` goes unused here —
    # the parameter exists only to keep this handler's signature uniform
    # with every other `HANDLERS`/`EFFECT_HANDLERS` entry (`rules/context.py`,
    # `roadmap.md`'s "Uniform CharacterContext handler signature").
    del context
    return [
        Modifier(source="race ability", type="racial", value=value, target=ModifierTarget.SCORE, target_id=attribute)
    ]


def _skill_bonus(
    context: CharacterContext, *, source: str, skill_id: str, value: int, bonus_type: str = "racial"
) -> list[Modifier]:
    # Unconditional, same reasoning as `_attribute_bonus` above — a race's
    # flat skill Volksbonus never depends on anything about the character.
    # Unlike `_attribute_bonus`'s generic "race ability" (ability-score
    # `Modifier`s never reach a player-facing breakdown, that's out of scope
    # for now), `source` is the ability's own name here: `sheet.py`'s skill
    # breakdown (`_build_skills`) surfaces `Modifier.source` directly to the
    # player, so it must identify *which* ability granted the bonus, not
    # just "a race ability". `bonus_type` is "untyped" for a trait whose
    # text says just "einen Bonus" rather than "einen Volksbonus".
    del context
    return [
        Modifier(source=source, type=bonus_type, value=value, target=ModifierTarget.SKILL, target_id=skill_id)
    ]


def _multi_skill_bonus(
    context: CharacterContext, *, source: str, skill_ids: tuple[str, ...], value: int, bonus_type: str = "racial"
) -> list[Modifier]:
    # Unconditional, same reasoning as `_skill_bonus` above — just spread
    # across more than one skill (Katzenvolk's Natürlicher Jäger/Kluge
    # Katze) instead of exactly one.
    del context
    return [
        Modifier(source=source, type=bonus_type, value=value, target=ModifierTarget.SKILL, target_id=skill_id)
        for skill_id in skill_ids
    ]


def _reisszaehne(context: CharacterContext) -> NaturalAttack:
    # Unconditional, same reasoning as `_attribute_bonus` above — a racial
    # trait's natural attack (unlike Bestientotem's rage-power claws,
    # `rules/classes/barbarian.py`) is always present once granted, not
    # gated on any active effect.
    del context
    return NaturalAttack(name="Biss", count=1, damage_dice="1W4", damage_type="S")


def _katzenkrallen(context: CharacterContext) -> NaturalAttack:
    # This handler only ever runs once `KATZENVOLK_KATZENKRALLEN` is already
    # in the character's granted race-ability ids (`sheet.py`'s
    # `_build_natural_attacks` dispatch loop), so the trait is always
    # present by the time we get here — the only open question is whether
    # "Inbegriff des Katzenvolkes"'s "Scharfe Krallen" manifestation
    # (`rules/feats.py`) upgrades this trait's claw damage from 1W4 to 1W6
    # (GRW: "Solltest du über [Katzenkrallen] ... verfügen, steigt dein
    # Klauenschaden auf 1W6"). The feat's other branch — granting
    # Katzenkrallen from scratch to a character who doesn't have it — needs
    # no handling here: that's just this same trait's normal grant path,
    # already covered by this function once granted.
    upgraded = context.feat_manifestation_choices.get(INBEGRIFF_DES_KATZENVOLKES) == SCHARFE_KRALLEN_MANIFESTATION
    return NaturalAttack(name="Klauen", count=2, damage_dice="1W6" if upgraded else "1W4", damage_type="H")


# Select by UUID, then call the looked-up function (with the caller's
# `CharacterContext`) to get its Modifier list — no separate schema column,
# no text parsing. `target_id=None` (flex, see module docstring) is the
# "player picks" marker every caller below checks for; a race never grants
# more than one ability-score `Modifier` per handler call, but the list
# shape matches every other entry in the unified `HANDLERS` registry
# (`rules/handlers.py`).
HANDLERS: dict[UUID, Callable[[CharacterContext], list[Modifier]]] = {
    ABILITY_GE_PLUS2: functools.partial(_attribute_bonus, attribute="GE", value=2),
    ABILITY_IN_PLUS2: functools.partial(_attribute_bonus, attribute="IN", value=2),
    ABILITY_IN_MINUS2: functools.partial(_attribute_bonus, attribute="IN", value=-2),
    ABILITY_KO_MINUS2: functools.partial(_attribute_bonus, attribute="KO", value=-2),
    ABILITY_KO_PLUS2: functools.partial(_attribute_bonus, attribute="KO", value=2),
    ABILITY_WE_PLUS2: functools.partial(_attribute_bonus, attribute="WE", value=2),
    ABILITY_WE_MINUS2: functools.partial(_attribute_bonus, attribute="WE", value=-2),
    ABILITY_CH_MINUS2: functools.partial(_attribute_bonus, attribute="CH", value=-2),
    ABILITY_CH_PLUS2: functools.partial(_attribute_bonus, attribute="CH", value=2),
    ABILITY_ST_MINUS2: functools.partial(_attribute_bonus, attribute="ST", value=-2),
    ABILITY_ST_PLUS2: functools.partial(_attribute_bonus, attribute="ST", value=2),
    ABILITY_ST_PLUS4: functools.partial(_attribute_bonus, attribute="ST", value=4),
    ABILITY_GE_PLUS4: functools.partial(_attribute_bonus, attribute="GE", value=4),
    ABILITY_ANY_PLUS2: functools.partial(_attribute_bonus, attribute=None, value=2),
    EINSCHUECHTERND: functools.partial(
        _skill_bonus, source="Einschüchternd", skill_id=_EINSCHUECHTERN_SKILL_ID, value=2
    ),
    GESCHAERFTE_SINNE: functools.partial(
        _skill_bonus, source="Geschärfte Sinne", skill_id=_WAHRNEHMUNG_SKILL_ID, value=2
    ),
    HALBORK_BESTIENSINNE: functools.partial(
        _skill_bonus, source="Bestiensinne", skill_id=_WAHRNEHMUNG_SKILL_ID, value=2, bonus_type="untyped"
    ),
    HALBORK_GEUEBTER_KLETTERER: functools.partial(
        _multi_skill_bonus,
        source="Geübter Kletterer",
        skill_ids=(str(AKROBATIK_SKILL_ID), str(KLETTERN_SKILL_ID)),
        value=1,
        bonus_type="untyped",
    ),
    KATZENVOLK_NATUERLICHER_JAEGER: functools.partial(
        _multi_skill_bonus,
        source="Natürlicher Jäger",
        skill_ids=(_HEIMLICHKEIT_SKILL_ID, _UEBERLEBENSKUNST_SKILL_ID, _WAHRNEHMUNG_SKILL_ID),
        value=2,
    ),
    GOBLIN_HEIMLICH_UND_BERITTEN: functools.partial(
        _multi_skill_bonus,
        source="Volksmodifikatoren (Goblins)",
        skill_ids=(_HEIMLICHKEIT_SKILL_ID, _REITEN_SKILL_ID),
        value=4,
    ),
    KATZENVOLK_KLUGE_KATZE: functools.partial(
        _multi_skill_bonus,
        source="Kluge Katze",
        skill_ids=(_BLUFFEN_SKILL_ID, _DIPLOMATIE_SKILL_ID, _MOTIV_ERKENNEN_SKILL_ID),
        value=2,
    ),
    AASIMAR_BEWANDERT: functools.partial(
        _multi_skill_bonus,
        source="Bewandert",
        skill_ids=(_DIPLOMATIE_SKILL_ID, _WAHRNEHMUNG_SKILL_ID),
        value=2,
    ),
    AASIMAR_SPRACHENMEISTER: functools.partial(
        _multi_skill_bonus,
        source="Sprachenmeister",
        skill_ids=(_MOTIV_ERKENNEN_SKILL_ID, _SPRACHENKUNDE_SKILL_ID),
        value=2,
        bonus_type="untyped",
    ),
    AASIMAR_HIMMELSGEBOREN: functools.partial(
        _skill_bonus, source="Himmelsgeboren", skill_id=_WISSEN_DIE_EBENEN_SKILL_ID, value=2, bonus_type="untyped"
    ),
    AASIMAR_UNSTERBLICHER_LEBENSFUNKE: functools.partial(
        _skill_bonus,
        source="Unsterblicher Lebensfunke",
        skill_id=_WISSEN_GESCHICHTE_SKILL_ID,
        value=2,
        bonus_type="untyped",
    ),
    GNOM_FORSCHER: functools.partial(
        _skill_bonus, source="Forscher", skill_id=str(KLETTERN_SKILL_ID), value=2
    ),
    GNOM_MEISTERBASTLER: functools.partial(
        _multi_skill_bonus,
        source="Meisterbastler",
        skill_ids=(_MECHANISMUS_AUSSCHALTEN_SKILL_ID, _WISSEN_BAUKUNST_SKILL_ID),
        value=1,
        bonus_type="untyped",
    ),
    GNOM_SPRACHBEGABT: functools.partial(
        _multi_skill_bonus,
        source="Sprachbegabt",
        skill_ids=(_BLUFFEN_SKILL_ID, _DIPLOMATIE_SKILL_ID),
        value=1,
        bonus_type="untyped",
    ),
}

# Race abilities computed by another module (`rules/handlers.py`'s
# `APPLIED_OUTSIDE_HANDLERS_IDS`).
APPLIED_OUTSIDE_HANDLERS_IDS: frozenset[UUID] = frozenset({GNOM_PYROMANE})

# This module's own slice of `rules/handlers.py`'s merged
# `NATURAL_ATTACK_HANDLERS` — race-granted natural weapon attacks only (see
# `REISSZAEHNE_ABILITY_ID`/`KATZENVOLK_KATZENKRALLEN` above).
NATURAL_ATTACK_HANDLERS: dict[UUID, Callable[[CharacterContext], NaturalAttack | None]] = {
    REISSZAEHNE_ABILITY_ID: _reisszaehne,
    KATZENVOLK_KATZENKRALLEN: _katzenkrallen,
}

# This module's own slice of `rules/handlers.py`'s merged
# `WEAPON_PROFICIENCY_HANDLERS` — race-granted named-weapon proficiency only
# (see `ELFISCHE_WAFFENVERTRAUTHEIT_ABILITY_ID` above). Unconditional, so
# unlike `HANDLERS`/`NATURAL_ATTACK_HANDLERS` this maps straight to the
# resolved id set rather than to a callable — nothing here ever varies by
# `CharacterContext`.
WEAPON_PROFICIENCY_HANDLERS: dict[UUID, frozenset[UUID]] = {
    ELFISCHE_WAFFENVERTRAUTHEIT_ABILITY_ID: ELFISCHE_WAFFENVERTRAUTHEIT_WEAPON_IDS,
}

# Elf's "Lichtbringer" alternate racial trait (`race_ability_grants.json`,
# `is_alternate=True`; replaces "Elfische Immunität" and "Elfenmagie" per
# `race_ability_replacements.json`) has three clauses; only the at-will
# spell-like ability (cast *Licht*, gated on INT >= 10) is modeled here. The
# other two — immunity to light-based blindness/dazzle, and +1 effective
# caster level for the character's own light spells — have no lever to hook
# into yet (no immunity concept, no caster-level tracking anywhere in
# `rules/`) and are intentionally left unimplemented rather than faked; see
# `todos.md`.
LICHTBRINGER_ABILITY_ID = UUID("f0478b8b-6217-4bbf-8076-0fdbe60e5125")
# `BaseSpell.id` for "Licht" (`base_spells.json`) — the one spell
# Lichtbringer's at-will clause grants.
_LICHT_SPELL_ID = UUID("b124c2ff-3f0d-5827-bb17-56cc93241362")


def _lichtbringer_spell_like_ability(context: CharacterContext) -> frozenset[UUID]:
    return frozenset({_LICHT_SPELL_ID}) if context.ability_scores.get("IN", 0) >= 10 else frozenset()


# Aasimar's "Heiligenschein" alternate racial trait (replaces Dunkelsicht) —
# at-will *Licht*, unconditional unlike Lichtbringer's INT gate. Its
# circumstance bonus against evil creatures/blindness has no stated value on
# the PRD page and isn't modeled. Aasimar's once-a-day spell-like abilities
# (Tageslicht, Charakterstark, Unsterblicher Lebensfunke) are deliberately
# not registered here: this registry is at-will only, with no daily cap
# (`sheet.py`'s `_build_activatable_spells`).
AASIMAR_HEILIGENSCHEIN = UUID("b95e1855-157d-489f-aa72-7abd7e190eba")


def _heiligenschein_spell_like_ability(context: CharacterContext) -> frozenset[UUID]:
    del context
    return frozenset({_LICHT_SPELL_ID})


# This module's own slice of `rules/handlers.py`'s merged
# `SPELL_LIKE_ABILITY_HANDLERS` — race-granted spell-like abilities. Returns
# an empty set when the granting condition (here, an ability-score threshold)
# isn't currently met, same "id present but not currently active" shape
# `NATURAL_ATTACK_HANDLERS`'s Bestientotem-while-not-raging case already
# uses.
SPELL_LIKE_ABILITY_HANDLERS: dict[UUID, Callable[[CharacterContext], frozenset[UUID]]] = {
    LICHTBRINGER_ABILITY_ID: _lichtbringer_spell_like_ability,
    AASIMAR_HEILIGENSCHEIN: _heiligenschein_spell_like_ability,
}

# This module's own slice of `rules/handlers.py`'s merged
# `PARTIAL_EFFECT_NOTES` — race abilities whose handler above computes only
# some of their clauses. The note names what the player still has to apply
# at the table; the sheet shows it as a "Teilweise" badge instead of no
# badge at all (`has_mechanical_effect` alone can't tell "fully computed"
# from "one clause of three computed").
PARTIAL_EFFECT_NOTES: dict[UUID, str] = {
    LICHTBRINGER_ABILITY_ID: "Immunität gegen lichtbasierte Blindheit/Blendung und +1 Zauberstufe für eigene "
    "Lichtzauber werden nicht berechnet.",
    AASIMAR_HIMMELSGEBOREN: "ZS +1 für Zauber der Kategorien Gutes oder Licht wird nicht berechnet.",
    AASIMAR_UNSTERBLICHER_LEBENSFUNKE: "+2 auf Rettungswürfe gegen Todeseffekte und Schwächere Resistenz gegen "
    "Alterung (1/Tag) werden nicht berechnet.",
    AASIMAR_HEILIGENSCHEIN: "Situationsbonus auf Einschüchtern gegen böse Kreaturen und auf Rettungswürfe gegen "
    "Blindheit/Blendung wird nicht berechnet.",
    GNOM_FORSCHER: "+2 auf eine Wissensfertigkeit eigener Wahl wird nicht berechnet.",
    GNOM_MEISTERBASTLER: "Umgang mit selbst hergestellten Waffen wird nicht berechnet.",
    GNOM_PYROMANE: "Berechnet wird nur die Elementare Blutlinie des Feuers; ZS +1 für Feuerzauber, Flammenmysterium "
    "und Bomben sowie die zauberähnlichen Fähigkeiten (1/Tag) werden nicht berechnet.",
}

# This module's own slice of `rules/handlers.py`'s merged
# `CLASS_SKILL_GRANTS`: "Goblinoide behandeln Heimlichkeit als
# Klassenfertigkeit."
CLASS_SKILL_GRANTS: dict[UUID, frozenset[UUID]] = {
    GOBLINOID: frozenset({UUID(_HEIMLICHKEIT_SKILL_ID)}),
}
