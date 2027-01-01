import type { Alignment } from '../lib/alignment';
import type { AbilityKey } from './abilities';

export type SpellType = 'none' | 'divine-prepared' | 'arcane-prepared' | 'spontaneous';

export interface RaceTrait {
  name: string;
  desc: string;
  /** Whether the backend's `HANDLERS` registry actually computes this trait's
   *  effect (a SKILL/SPEED modifier), vs. it only ever being flavor/name+desc
   *  text with no mechanical effect applied anywhere. */
  hasHandler: boolean;
  /** Set when `hasHandler` is true but only some of the effect is computed — what the
   *  player still applies by hand (`rules/handlers.py`'s `partial_effect_note`). */
  partialNote: string | null;
}

export interface RaceAltTrait {
  name: string;
  desc: string;
  replaces: string[];
  hasHandler: boolean;
  /** Set when `hasHandler` is true but only some of the effect is computed — what the
   *  player still applies by hand (`rules/handlers.py`'s `partial_effect_note`). */
  partialNote: string | null;
}

export interface RaceOption {
  id: string;
  name: string;
  short: string;
  flex: boolean;
  mods: Partial<Record<AbilityKey, number>>;
  traits: RaceTrait[];
  alt: RaceAltTrait[];
}

export interface ClassOptionChoice {
  name: string;
  /** Minimum level in this root class required to pick this specific named
   *  choice — e.g. a Hexe's Major/Grand Hexes need class level 10/18 (`null`
   *  for a choice with no threshold beyond the group's own occurrence gate).
   *  Backend-enforced (`_validate_options`'s own `min_level` check); the
   *  frontend uses it purely to avoid listing a choice the current row level
   *  can't legally take yet — see `ClassStep.tsx`'s `availableOptionGroups`. */
  minLevel: number | null;
  /** Another choice of the same class (by its group key + name) that must be
   *  picked before this one is legal (`BaseClassOptionChoice.requires_choice_id`),
   *  e.g. the Druide's Naturdomäne choices need the "Domäne (Natur)" bond.
   *  `null` for a choice with no prerequisite. Backend-enforced
   *  (`_validate_options`); the frontend hides the choice until it's met — see
   *  `lib/classOptions.ts`. */
  requiresChoice: { groupKey: string; name: string } | null;
  /** Archetype scoping by archetype name (`BaseClassOptionChoice.only_for_archetype_ids`/
   *  `excluded_for_archetype_ids`): only offered with one of `onlyForArchetypes`, never with
   *  one of `excludedForArchetypes` — e.g. a Bärenschamane's Naturdomäne choices. `null` = no
   *  restriction. Backend-enforced (`_validate_options`). */
  onlyForArchetypes?: string[] | null;
  excludedForArchetypes?: string[] | null;
  /** `BaseClassOptionChoice.exclusion_keys`: two picks of the same group sharing a key
   *  can't be combined — e.g. a Kleriker's Unterdomäne der Asche excludes the Domäne des
   *  Feuers. `null` = no restriction. Backend-enforced (`_validate_options`). */
  exclusionKeys?: string[] | null;
}

export interface ClassOptionGroup {
  key: string;
  label: string;
  max: number;
  choices: ClassOptionChoice[];
  /** Levels (in this root class) at which one more occurrence of this group
   *  opens up, e.g. Kampfrauschkraft's `[2, 4, 6, ..., 20]` — empty for a
   *  one-time creation-time pick (domain/bloodline/school), which is always
   *  available. Backend-computed (`rules/class_options.py`'s
   *  `group_occurrence_levels`) and backend-enforced (`_validate_options`);
   *  the frontend only uses it to decide what to render — see `ClassStep.tsx`. */
  occurrenceLevels: number[];
  /** Whether this group is due immediately at 1st level when this class is
   *  picked as someone's Sekundärklasse (alternate-rule) choice, e.g.
   *  Hexenmeister's `bloodline` — independent of `occurrenceLevels` above,
   *  which is about this class's own real per-level progression.
   *  `ClassStep.tsx`'s Sekundärklasse picker only ever renders groups with
   *  this set; `create_character` enforces the same set server-side
   *  (`BaseClassOptionGroup.is_secondary_class_initial_pick`). */
  isSecondaryInitialPick: boolean;
}

export interface ClassDef {
  /** Root `BaseClass` id — `null` if this class name has no matching DB row
   *  (shouldn't happen for any class.json entry, but the backend allows it). */
  id: string | null;
  name: string;
  archetypes: string[];
  skillPointsBase: number;
  spellType: SpellType;
  /** An NPC class (Krieger), offered only when creating or leveling an NPC or monster. */
  npcClass?: boolean;
  /** Alignment codes this class requires (`BaseClass.allowed_alignments` — Paladin ["LG"],
   *  Druide any neutral component); `null` = any. Enforced server-side on creation. */
  allowedAlignments: Alignment[] | null;
  /** archetype name -> the alignments it allows instead of `allowedAlignments`, sparse
   *  (the Göttlicher Jäger isn't bound to the Jäger's "jede Neutrale"). */
  archetypeAllowedAlignments?: Record<string, Alignment[]>;
  classSkills: string[];
  optionGroups: ClassOptionGroup[];
  /** archetype name -> option group key -> occurrence levels that
   *  archetype's own class-feature replacements remove from that group
   *  (e.g. Ork's Narbiger Hexendoktor archetype removes Hexe's level-1
   *  `hexerei` occurrence, since its own Narbenschild ability replaces that
   *  grant) — sparse, only present where an archetype actually changes
   *  something. `ClassStep.tsx`'s `availableOptionGroups` applies this once
   *  an archetype is selected for a class row; `_validate_options` on the
   *  backend enforces the same thing server-side. */
  archetypeOptionOverrides: Record<string, Record<string, number[]>>;
  /** Which levels of this class grant a bonus feat slot (e.g. Kämpfer's 1st
   *  and every even level) — real data from `base_class_ability_grants`, not
   *  a hardcoded class name; see `featMax` in `creationCalculations.ts`. */
  bonusFeatLevels: number[];
  /** What's eligible for that bonus feat slot at each of `bonusFeatLevels`'
   *  occurrence levels — resolved server-side from
   *  `base_class_ability_feat_options`, not a hardcoded "any combat feat"
   *  assumption (only true for Kämpfer; Mönch's Bonustalent is a closed,
   *  level-gated list). `types` (broad category, e.g. "combat") is still
   *  subject to the character's normal prerequisite check — intersect with
   *  the already prereq-filtered feat list. `feats` (an explicit closed
   *  list, full `FeatDef` objects since a listed feat may be entirely
   *  absent from that prereq-filtered list) is offered as-is: every class
   *  seeded with one so far waives normal prerequisites for its own named
   *  list in its own source text. */
  bonusFeatOptionsByLevel: Record<number, { types: string[]; feats: FeatDef[] }>;
  /** archetype name -> its own `bonusFeatOptionsByLevel`, sparse (only
   *  present where an archetype's own class ability replaces the base
   *  class's bonus-feat grants, e.g. Meister aller Kampfstile swapping
   *  Mönch's closed Bonustalent list for an open pick from any
   *  `kampfkunst`-type feat — see `rules/feat_slots.py` on the backend).
   *  Look this up first (via `receivingArchetypeNames`) for the receiving
   *  class row's selected archetype, falling back to `bonusFeatOptionsByLevel`
   *  otherwise — same "delta the frontend applies once selected" shape as
   *  `archetypeCastingAbility`. The replaced grant *levels* are unchanged
   *  (still `bonusFeatLevels`); only the options at those levels differ. */
  archetypeBonusFeatOptionsByLevel: Record<string, Record<number, { types: string[]; feats: FeatDef[] }>>;
  /** archetype name -> its full bonus-feat-slot level list, sparse (only
   *  where it differs from `bonusFeatLevels`: an archetype adding slots, like
   *  a Tierschamane's Bonustalent, or replacing some, like the Wilder Jäger's
   *  Rudel herbeizaubern) — applied by `bonusFeatLevelsFor`. */
  archetypeBonusFeatLevels: Record<string, number[]>;
  /** 2-letter ability code the class casts with (e.g. IN for Wizard), or
   *  `null` for non-casters. */
  castingAbility: AbilityKey | null;
  spellTradition: 'arcane' | 'divine' | null;
  /** archetype name -> casting ability, sparse (only present where an
   *  archetype actually overrides its parent's, e.g. Hexe's Narbiger
   *  Hexendoktor casts on KO instead of IN — see `BaseClass.
   *  effective_casting_ability` on the backend). Look this up first when a
   *  class row has that archetype selected, falling back to `castingAbility`
   *  otherwise — same "delta the frontend applies once selected" shape as
   *  `archetypeOptionOverrides`. */
  archetypeCastingAbility: Record<string, AbilityKey>;
  /** archetype name -> id of the class ability whose weapon choice is
   *  mandatory (e.g. Kensai's free martial/exotic weapon, granted for free
   *  alongside proficiency and Weapon Focus on the backend) — sparse, same
   *  "delta once that archetype is selected" shape as `archetypeCastingAbility`.
   *  `ClassStep.tsx` renders a weapon picker when a row's selected
   *  archetype has an entry here, and submits the pick under this exact
   *  ability id in `class_weapon_choices`. */
  archetypeWeaponChoiceAbilityId: Record<string, string>;
  /** archetype name -> combined description text of its own class features
   *  (e.g. Kräuterhexe's "only nature-aligned Schutzherren, Kessel mandatory
   *  at 2nd level" text) — sparse, same shape as `archetypeCastingAbility`.
   *  `ClassStep.tsx` shows this once an archetype is selected for a class
   *  row, since the option-group chip picker itself only ever shows names. */
  archetypeDescriptions: Record<string, string>;
  /** level (stringified) -> grade (stringified) -> known-spell cap, or
   *  `null` for arcane-prepared classes (grade-*presence*, not count, is the
   *  gate there — see `rules/spells.py` on the backend). Mirrors
   *  `BaseClassSpellsKnown`; keep the frontend budget math in
   *  `creationCalculations.ts` in sync with the backend's `rules/spells.py`. */
  spellsKnownByLevel: Record<string, Record<string, number | null>>;
  /** The class's hit die size (e.g. 10 for a d10) — used by the level-up
   *  wizard's HP-roll step to bound the input; creation never needed this
   *  since it only ever creates level-1 characters (always auto-maxed). */
  hitDice: number | null;
}

export interface SkillDef {
  id: string;
  name: string;
  ability: AbilityKey;
  /** Part of the "Hintergrundfertigkeiten" alternate rule's fixed list
   *  (http://prd.5footstep.de/Alternativregeln/Fertigkeiten/Hintergrundfertigkeiten)
   *  — only relevant when `useBackgroundSkills` is on. */
  isBackground: boolean;
  /** True only for Handwerk/Beruf/Auftreten — PF1e RAW requires picking a
   *  concrete specialization ("Beruf (Seemann)") before ranks mean anything,
   *  and a character can hold the same skill multiple times, once per
   *  specialization. See `SkillSpecializationDef` and `SkillsStep.tsx`. */
  hasSpecialization: boolean;
}

/** A suggested specialization for a `hasSpecialization` skill — a catalog
 *  entry, not exhaustive: a player can also type a specialization not in
 *  this list (see `SkillSpecializationEntry.customSpecialization`). */
export interface SkillSpecializationDef {
  id: string;
  skillId: string;
  name: string;
  /** No handler family exists for specializations yet — always `false` today
   *  (see `BaseSkillSpecialization`'s docstring on the backend for the
   *  anticipated future case). */
  hasHandler: boolean;
}

export type FeatSubChoiceType =
  | 'weapon'
  | 'skill'
  | 'skill_pair'
  | 'spell_school'
  | 'manifestation'
  | 'natural_attack'
  | null;

/** Feats whose sub-choice is a named pick from `FeatDef.manifestationOptions` — a feat's own
 *  list ("manifestation") or the character's natural attacks ("natural_attack", Verbesserter
 *  Natürlicher Angriff; the backend fills `manifestationOptions` with them when the feat list
 *  is fetched for a character). Both submit it as `chosen_manifestation`. */
export function isNamedPickSubChoice(type: FeatSubChoiceType): boolean {
  return type === 'manifestation' || type === 'natural_attack';
}

export interface FeatDef {
  id: string;
  name: string;
  description: string;
  type: string;
  /** Which kind of one-off sub-choice this feat needs beyond just taking it
   *  (e.g. Waffenfokus -> "weapon") — see `BaseFeat.sub_choice_type` on the
   *  backend. `null` for the common case of a feat with no further choice.
   *  "skill_pair" (Kosmopolit) needs *two* distinct skill picks from one
   *  feat instance — see `CreationDraft.featSubChoices2`. "manifestation"
   *  (e.g. Inbegriff des Katzenvolkes) picks one of this feat's own
   *  `manifestationOptions` rather than a target from a shared catalog. */
  subChoiceType: FeatSubChoiceType;
  /** Valid picks for `subChoiceType === 'manifestation'` (e.g. "Scharfe
   *  Krallen"/"Schneller Spurter"/"Verbesserte Sinne") — see `BaseFeat.
   *  manifestation_options` on the backend — or the character's own natural
   *  attacks for `'natural_attack'`. `null` for every other feat. */
  manifestationOptions: string[] | null;
  /** Repeatable with the same pick, every pick adding up (Verbesserte Natürliche Rüstung). */
  isRepeatable?: boolean;
  /** On a companion's feat list: one of the PRD's recommended "Tiertalente". */
  recommended?: boolean;
  /** Whether `rules/handlers.py`'s `HANDLERS` registry actually computes this
   *  feat's effect, vs. it only ever showing as name/description text on the
   *  sheet. */
  hasHandler: boolean;
  /** Set when `hasHandler` is true but only some of the effect is computed — what the
   *  player still applies by hand (`rules/handlers.py`'s `partial_effect_note`). */
  partialNote: string | null;
}

export interface TraitDef {
  id: string;
  name: string;
  description: string;
  /** Plain categorization tag (e.g. "combat", "social", "campaign") — a
   *  character may take at most one trait per area, see `TraitsStep.tsx`. */
  area: string;
  /** Non-null means this trait needs a one-off skill sub-choice at creation,
   *  restricted to skills whose own `SkillDef.ability` is one of these values
   *  (Gewitztes Wortspiel: ["CH"], Personifizierte Weisheit: ["ST", "GE", "KO"])
   *  — same shape as `FeatDef.subChoiceType`, sized for traits' one sub-choice
   *  kind (a skill) instead of feats' three. `null` (every other trait) means
   *  no sub-choice is needed. */
  skillChoiceAbilities: string[] | null;
  hasHandler: boolean;
  /** Set when `hasHandler` is true but only some of the effect is computed — what the
   *  player still applies by hand (`rules/handlers.py`'s `partial_effect_note`). */
  partialNote: string | null;
}

export interface AbilityDef {
  key: AbilityKey;
  name: string;
}

export type ItemCategory = 'weapon' | 'armor' | 'shield' | 'gear' | 'tool' | 'consumable';

export interface ItemCatalogEntry {
  id: string;
  name: string;
  /** Plain categorization tag (see `BaseItem.category` on the backend) — not
   *  evaluated by any rule logic yet, only used to group/filter the gear
   *  picker (`EquipmentStep.tsx`). */
  category: ItemCategory;
  price: number;
}

export interface SpellDef {
  id: string;
  name: string;
  grade: number;
}

export interface GrantedSpellDef extends SpellDef {
  /** Class level (not overall character level) at which this grant's spell
   *  becomes part of the spellbook for free — matches `BaseClassSpellGrant.level`.
   *  Mirrors `ClassRow.level`'s own per-class-row meaning. */
  level: number;
}

export interface CreationOptions {
  races: RaceOption[];
  classes: ClassDef[];
  feats: FeatDef[];
  traits: TraitDef[];
  skills: SkillDef[];
  skillSpecializations: SkillSpecializationDef[];
  abilities: AbilityDef[];
  /** class name -> that class's spell list, sorted by grade then name.
   *  Only present for spontaneous/arcane-prepared classes (divine-prepared
   *  classes have no fixed known-spell list to pick from). */
  spellsByClass: Record<string, SpellDef[]>;
  /** class name -> option-choice name -> spells that choice grants for free
   *  as soon as their grade is accessible, no player pick or budget slot
   *  needed (Hexenmeister's Blutlinie, Mystiker's `heilfokus` Kurieren/
   *  Verletzen choice). `SpellsStep.tsx` shows these next to whichever
   *  choice(s) the player made and excludes them from the manual pick list,
   *  the same way grade-0 spells are handled for arcane-prepared casters. */
  grantedSpellsByChoice: Record<string, Record<string, GrantedSpellDef[]>>;
  pointBuyCosts: Record<number, number>;
  items: ItemCatalogEntry[];
  /** Distinct spell schools (`BaseSpell.school` values), sorted — feeds the
   *  picker for feats whose `subChoiceType` is "spell_school" (Zauberfokus,
   *  Mächtiger Zauberfokus). Not its own catalog table on the backend, see
   *  `GET /api/spell-schools`. */
  spellSchools: string[];
}
