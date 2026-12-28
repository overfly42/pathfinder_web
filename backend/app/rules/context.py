"""`CharacterContext` — the single raw-data object every `HANDLERS`/
`EFFECT_HANDLERS` entry gets called with, across every rule-element family
(race abilities, class abilities, effects, weapon abilities with real
computed state). Decided 2026-08-10, refined 2026-08-10 (`roadmap.md`'s
"Uniform CharacterContext handler signature"; full rationale in
`readme.md`'s "Request pipeline" section). Holds only a character's own raw
state — ability scores, composition ids, active-effect rows — never a
computed/stacked value, so no handler can ever depend on another handler's
*output*, only on raw data every handler sees the same way.

Every field defaults to empty so a `CharacterContext` can be built even
where no persisted `Character` exists yet (e.g. `routers/races.py`'s
ability-score checks during character creation) — a handler that never
reads a given field is unaffected by that field being empty. Fields get
populated as the call sites that can actually supply them are migrated
(`roadmap.md`/`todos.md` track this per handler family); an empty field
today is an honest "not wired yet", the same convention `EFFECT_HANDLERS`
itself started with."""

from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING
from uuid import UUID

if TYPE_CHECKING:
    from ..models.effect import CharacterEffect


@dataclass
class CharacterContext:
    ability_scores: dict[str, int] = field(default_factory=dict)
    skill_ranks: dict[UUID, int] = field(default_factory=dict)
    feat_ids: frozenset[UUID] = frozenset()
    trait_ids: frozenset[UUID] = frozenset()
    # trait id -> chosen skill id, for traits whose `BaseTrait.skill_choice_abilities`
    # is set (2026-08-21, "Gewitztes Wortspiel") — a handler keyed by one of
    # those trait ids reads its own pick from here, same "raw composition
    # input, not a computed value" reasoning as every other field on this
    # dataclass. Empty for a character with no such trait.
    trait_skill_choices: dict[UUID, UUID] = field(default_factory=dict)
    # feat id -> both chosen skill ids, for feats whose `BaseFeat.
    # sub_choice_type == "skill_pair"` (2026-09-08, "Kosmopolit") — same
    # "raw composition input" reasoning as `trait_skill_choices` above, just
    # a pair instead of one value since this shape grants two skills at
    # once. Empty for a character with no such feat.
    feat_skill_pair_choices: dict[UUID, frozenset[UUID]] = field(default_factory=dict)
    # feat id -> every `chosen_skill_id` picked for it, for feats whose
    # `BaseFeat.sub_choice_type == "skill"` (2026-10-21, "Fertigkeitsfokus")
    # — a set, not one value, since such a feat can be taken once per
    # skill. Includes a familiar species' own feat picks. Empty for a
    # character with no such feat.
    feat_skill_choices: dict[UUID, frozenset[UUID]] = field(default_factory=dict)
    # feat id -> chosen manifestation string, for feats whose `BaseFeat.
    # sub_choice_type == "manifestation"` (2026-09-23, "Inbegriff des
    # Katzenvolkes") — same "raw composition input, not a computed value"
    # reasoning as `feat_skill_pair_choices` above, just a free-text pick
    # from `BaseFeat.manifestation_options` instead of a catalog id. Empty
    # for a character with no such feat.
    feat_manifestation_choices: dict[UUID, str] = field(default_factory=dict)
    # How many times each feat was picked (`Character.feat_ids` keeps
    # duplicates) — for a `BaseFeat.is_repeatable` feat whose every pick adds
    # up (Verbesserte Natürliche Rüstung). `feat_ids` above stays the plain
    # membership set.
    feat_pick_counts: Counter[UUID] = field(default_factory=Counter)
    # feat id -> every `chosen_manifestation` string picked for it, for a
    # feat taken more than once with a different named pick each time
    # (Verbesserter Natürlicher Angriff: one natural attack per pick, roadmap
    # slice 10 step 3). `feat_manifestation_choices` keeps one per feat.
    feat_manifestation_picks: dict[UUID, tuple[str, ...]] = field(default_factory=dict)
    # A `Counter`, not a `frozenset`: some class abilities are granted more
    # than once at different levels and each repetition has independent
    # mechanical weight (`sheet.py`'s `granted_class_ability_ids` docstring
    # — e.g. Seeräuber's Wilder Seemann, `rules/classes/barbarian.py`), so a
    # handler reading its own id's count off this field (same pattern
    # `rules/speed.py`'s `class_speed_bonus` already used before this field
    # existed) sees how many of its own grants are currently met, not just
    # whether it has any. A plain membership/iteration check (`x in
    # context.granted_ability_ids`) still works unchanged — `Counter` is a
    # `dict` subclass.
    granted_ability_ids: Counter[UUID] = field(default_factory=Counter)
    # The race abilities the character actually has (alternate traits
    # swapped in) — for a class power a racial trait changes (the Gnom's
    # Pyromane raising the fire bloodline). Only set for the sheet's context.
    race_ability_ids: frozenset[UUID] = frozenset()
    # Which root class(es) granted each of `granted_ability_ids` (a real
    # class level, or the Sekundärklasse track's own class) — raw
    # composition, for the rare handler whose result depends on *who*
    # granted an ability (`rules/companions.py`: the Kleriker's Tier-Domäne
    # "Tiergefährte" counts Druide level −3 when a Druide took it via "Bund
    # mit der Natur"). Empty where `sheet.py` doesn't build the context.
    granting_root_ids_by_ability: dict[UUID, frozenset[UUID]] = field(default_factory=dict)
    # Total character level (`Character.level`, sum of class levels across
    # every root class) — the one raw input a handler scaling off overall
    # character level rather than one class's own levels needs (e.g.
    # Betäubender Schlag's "SG 10 + ½ Erfahrungsstufe", `rules/feats.py`)
    # that `level_counts_by_root_id` below doesn't directly carry (that one's
    # per-root-class, this is their sum).
    character_level: int = 0
    # Full rows, not just ids: unlike the other composition fields above, a
    # handler resolving an active effect needs to decide *how multiple
    # independent instances of its own id combine* (ability damage from two
    # sources sums; the same fear condition from two sources doesn't double
    # up) — see `rules/effects.py`'s docstring, which this field replaces
    # the reasoning of.
    active_effects: list["CharacterEffect"] = field(default_factory=list)
    gear_item_ids: frozenset[UUID] = frozenset()
    # How many `CharacterLevel` rows this character has per root class taken
    # (`Character._class_level_counts()`, keyed by id instead of by
    # `BaseClass` row) — the one raw input a level-scaling class-ability
    # handler needs (e.g. Kampfrausch's rounds/day, `rules/classes/
    # barbarian.py`) that nothing else on this dataclass already carries.
    level_counts_by_root_id: dict[UUID, int] = field(default_factory=dict)
    # How many times this character has picked each race-scoped
    # favored-class-bonus `BaseClassOptionChoice` id over their whole career
    # (`CharacterClassOption` rows with `group_key == "favored_class_bonus"`,
    # same "count, not membership" shape `granted_ability_ids` uses since a
    # pick can recur every favored level) — the one raw input a handler whose
    # daily allowance an ARG racial favored-class bonus augments needs (e.g.
    # Entfesselter Barbar's Kampfrausch rounds/day, `rules/classes/
    # barbarian.py`) that nothing else here carries. `rules/
    # favored_class_bonuses.py`'s own `HANDLERS` still owns *converting* a
    # pick count into a bonus value; this field only supplies the raw count.
    favored_class_bonus_pick_counts: Counter[UUID] = field(default_factory=Counter)
    # `BaseClassAbility.requires_active_ability_id` for every one of this
    # character's granted abilities that has it set (`sheet.py`'s
    # `build_character_sheet`, one query alongside the one that already
    # resolves `granted_ability_ids`) — lets `requirement_met` below answer
    # "is ability X's prerequisite currently satisfied" generically, so
    # `rules/handlers.py`'s granted-ability dispatch loops (`granted_ability_modifiers`,
    # `situational_skill_notes`, `sheet.py`'s `NATURAL_ATTACK_HANDLERS`/
    # `WEAPON_BONUS_DAMAGE_HANDLERS` loops) can skip calling a gated ability's
    # handler at all, instead of every such handler re-checking `has_active`
    # on its own hardcoded "what gates me" id.
    requires_active_ability_id: dict[UUID, UUID] = field(default_factory=dict)
    # Every weapon-category proficiency feat granted automatically by a
    # class ability (`rules/proficiency.py`'s `class_granted_proficiency_feat_ids`)
    # — always blanket-category, never a single weapon (an automatic grant
    # never carries a chosen weapon). Combined with `feat_ids` above by
    # `rules/proficiency.py`'s `known_weapon_types` to resolve the
    # `BaseItem.weapon_type` categories a character is blanket-proficient
    # with. Kept as its own field rather than folded into `feat_ids`:
    # `feat_ids` means "feats this character actually picked" everywhere
    # else on this dataclass (e.g. Waffenfinesse's own check in `sheet.py`),
    # and conflating the two would silently change that meaning for every
    # existing reader.
    class_granted_proficiency_feat_ids: frozenset[UUID] = frozenset()
    # Exact `BaseItem` ids a character is proficient with via a *picked*
    # single-weapon-choice feat ("Umgang mit Kriegswaffen"/"Umgang mit
    # exotischen Waffen" with `chosen_weapon_id` set — see
    # `rules/proficiency.py`'s module docstring on why these two feats are
    # dual-natured), a Kensai's own free weapon choice, or a race ability's
    # fixed named-weapon list (`rules/handlers.py`'s `WEAPON_PROFICIENCY_HANDLERS`,
    # e.g. Elf's "Elfische Waffenvertrautheit") — the other half of the same
    # weapon-proficiency check, for a weapon that's proficient by name rather
    # than by category.
    chosen_weapon_ids: frozenset[UUID] = frozenset()
    # Exact `BaseItem` ids that get Weapon Focus's +1 attack bonus — a
    # player's own picked "Waffenfokus" (`CharacterFeat.chosen_weapon_id`)
    # folded together with a Kensai's free grant of the same effect for
    # their kensai weapon (`rules/classes/kampfmagus.py`'s
    # `KENSAI_WEAPON_FOCUS_ABILITY_ID`) — one set regardless of source, same
    # reasoning as `chosen_weapon_ids` above.
    weapon_focus_weapon_ids: frozenset[UUID] = frozenset()
    # The armor currently equipped in the "ruestung" slot's weight class
    # (`BaseItem.armor_weight_class`, "light"/"medium"/"heavy") — `None` if
    # no armor is equipped at all. The one raw input a handler gating on
    # "no/light armor" needs (e.g. Kensai's/Duellant's Gewitzte Verteidigung)
    # that nothing else on this dataclass carries.
    equipped_armor_weight_class: str | None = None
    # Whether a shield is currently equipped in the "schild" slot — the
    # other half of the same gate.
    has_shield_equipped: bool = False
    # `BaseItem` ids currently equipped in the "hauptwaffe"/"nebenwaffe"
    # slots — the raw input a handler gating on "while wielding weapon X"
    # needs (e.g. Kensai's Gewitzte Verteidigung, which only applies while
    # wielding the kensai's own chosen weapon, `kensai_chosen_weapon_id`
    # below) that nothing else on this dataclass carries. Both slots, not
    # just the main hand: PF1e doesn't care which hand a one-handed
    # requirement is satisfied from.
    equipped_weapon_ids: frozenset[UUID] = frozenset()
    # The weapon a Kensai chose under their own free weapon-choice ability
    # (`CharacterClassAbilityWeaponChoice`, keyed by
    # `rules/classes/kampfmagus.py`'s `KENSAI_WEAPON_CHOICE_ABILITY_ID`) —
    # `None` before that choice is made. Kept separate from the broader
    # `chosen_weapon_ids` above (which also folds in unrelated chosen-weapon
    # sources like a picked Exotic Weapon Proficiency) since Gewitzte
    # Verteidigung's own "wenn er seine ausgewählte Waffe führt" clause
    # means specifically *this* weapon, not any chosen-weapon relationship.
    kensai_chosen_weapon_id: UUID | None = None
    # How many natural attacks the companion species' current statblock
    # lists (`app/companions.py`, alternatives not counted) — raw species
    # data, read by the companion's "Mehrfachangriff" (three or more: the
    # feat as a bonus feat, fewer: one extra attack at −5). 0 for a PC.
    natural_attack_count: int = 0
    # The companion species' own movement modes ("swim"/"fly"/... -> meters)
    # and fly maneuverability from its starting statblock (`app/companions.py`)
    # — read by the Elementargefährte's manifestations, which improve an
    # existing mode instead of granting a new one. Empty for a PC.
    companion_species_speeds: dict[str, float] = field(default_factory=dict)
    companion_fly_maneuverability: str | None = None
    # The master's raw composition, set only on a companion's context
    # (roadmap slice 10 step 3, the master → companion channel): which of
    # the master's granted abilities, favored-class-bonus picks, class
    # option picks (group key -> choice names, e.g. the Waldläufer's
    # "enemy"/"terrain") and class levels change the companion.
    # `rules/companions.py`'s `COMPANION_MODIFIER_HANDLERS`/
    # `COMPANION_NOTE_HANDLERS` are keyed by the master's ids.
    master_granted_ability_ids: Counter[UUID] = field(default_factory=Counter)
    master_favored_class_bonus_pick_counts: Counter[UUID] = field(default_factory=Counter)
    master_class_options: dict[str, tuple[str, ...]] = field(default_factory=dict)
    master_level_counts_by_root_id: dict[UUID, int] = field(default_factory=dict)
    # The master's alignment code ("NG", ...) — which template the
    # Göttlicher Jäger's Außerweltlicher Gefährte gets.
    master_alignment: str | None = None
    # The master's active effects, for the ones the master holds for the
    # companion (`rules/handlers.py`'s `COMPANION_EFFECT_IDS`, the Jäger's
    # "Tieraspekt (Tiergefährte)").
    master_active_effects: list["CharacterEffect"] = field(default_factory=list)
    # A companion's/familiar's own effective level ("effektive Druiden-/
    # Magierstufe", `app/companions.py`'s `companion_effective_level`) —
    # `None` for a PC or an orphaned companion. Read by familiar abilities
    # scaling with it (Zauberresistenz = level + 5).
    companion_effective_level: int | None = None
    # The species (`BaseRace` ids) of this character's familiars — the
    # companion → master channel (step 4, `rules/companions.py`'s
    # `FAMILIAR_MASTER_HANDLERS`: Katze +3 Heimlichkeit, ...).
    familiar_species_ids: frozenset[UUID] = frozenset()

    def has_active(self, ability_id: UUID) -> bool:
        """Whether `active_effects` contains at least one instance sourced
        from `ability_id`."""
        return any(e.source_id == ability_id for e in self.active_effects)

    def active_option_ids(self, ability_id: UUID) -> list[UUID]:
        """The options picked on `ability_id`'s active effect(s)
        (`CharacterEffect.options`, e.g. Tieraspekt's aspects)."""
        return [
            option_id for effect in self.active_effects if effect.source_id == ability_id for option_id in effect.option_ids
        ]

    def requirement_met(self, ability_id: UUID) -> bool:
        """Whether `ability_id`'s own `requires_active_ability_id` (if any)
        is currently satisfied — `True` when it has no requirement at all.
        Doesn't apply to an ability gating *itself* (e.g. Kampfrausch's own
        handler only runs while its own effect is active in the first
        place, see `rules/handlers.py`'s `granted_ability_modifiers`
        docstring) — only to one ability requiring some *other* ability's
        effect."""
        required_id = self.requires_active_ability_id.get(ability_id)
        return required_id is None or self.has_active(required_id)
