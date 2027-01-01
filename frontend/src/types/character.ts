export interface SpellComponents {
  verbal: boolean;
  somatic: boolean;
  material: boolean;
  materialDescription: string | null;
  focus: boolean;
  focusDescription: string | null;
  divineFocus: boolean;
}

export interface AbilityScore {
  key: string;
  label: string;
  score: number;
  mod: string;
  /** Ability damage/drain/burn already subtracted from `score` — shown as an annotation so the
   *  penalty stays visible even though nothing removes it when its source effect is cured. */
  damage: number;
  /** `damage` split by kind; absent for the fixture characters. */
  damageByKind?: { damage: number; drain: number };
  /** What moved `score` away from its race/gear/ability-damage baseline — a feat/trait/active-
   *  effect bonus or penalty (e.g. Erschöpft's -2 ST/GE). Absent when nothing did; the baseline
   *  itself isn't itemized further (race/flex/gear/damage collapse into one "Basis" line), same
   *  "only what's worth showing" scope `SkillEntry.breakdown` already keeps. */
  breakdown?: BreakdownEntry[];
}

export interface StatEntry {
  key: string;
  label: string;
  value: string;
  /** Situational reminder not folded into `value` (KMB: Ergreifen), shown behind an info
   *  button. */
  note?: string;
}

/** One line item in a value-origin breakdown (e.g. "Klassenfertigkeit: +3") —
 * `label`s sum to the stat's own displayed total. */
export interface BreakdownEntry {
  label: string;
  value: number;
}

export interface SkillEntry {
  key: string;
  label: string;
  value: string;
  /** Situational note that doesn't apply to `value` itself (e.g. Akrobatik's
   * jump-only speed bonus) — shown as an info affordance, not folded into
   * the displayed skill total. */
  note?: string;
  /** What `value` is made of (ranks, ability mod, class skill bonus, every
   * contributing feat/race/... bonus) — absent when there's nothing to show
   * (e.g. an untrained skill with a 0 total). Deliberately excludes `note`'s
   * situational bonus, which was never folded into `value` in the first
   * place. */
  breakdown?: BreakdownEntry[];
}

export interface DescribedEntry {
  key: string;
  name: string;
  description: string;
  /** Whether the backend's `HANDLERS` registry actually computes this
   *  entry's mechanical effect, vs. it only ever being name/description
   *  text with no effect applied anywhere on the sheet. */
  hasHandler: boolean;
  /** Set when `hasHandler` is true but only some of the effect is computed —
   *  what the player still applies at the table (`rules/handlers.py`'s
   *  `partial_effect_note`). `SheetTabs.tsx` badges it "Teilweise". */
  partialNote?: string | null;
  /** Only ever set on `classFeatures` entries: whether this feature came
   *  from the "Sekundärklasse" alternate rule (`rules/secondary_class.py`)
   *  rather than a real class level — `SheetTabs.tsx` badges it distinctly.
   *  `undefined` for every other `DescribedEntry` use (skills/feats/traits/
   *  race abilities never set this field at all). */
  isSecondary?: boolean;
  /** Only ever set on `classFeatures` entries: a short computed read-out
   *  (backend `FEATURE_SUMMARY_HANDLERS`, e.g. Tierempathie's "1W20 + 7"),
   *  `null` when the feature has none. */
  summary?: string | null;
}

/** One race-scoped favored-class-bonus choice the character has picked at
 *  least once, with its accumulated pick count and (if the bonus is a
 *  single accumulating number) the current whole-number value derived from
 *  it — `null` when a pick doesn't reduce to one number (e.g. a choice that
 *  grants two different effects per pick, or adds a known spell instead of
 *  a numeric bonus); read the full `description` instead in that case. */
export interface FavoredClassBonusEntry extends DescribedEntry {
  pickCount: number;
  currentBonus: number | null;
}

export interface SpellRef {
  key: string;
  name: string;
}

/** One spell's real prepared/cast state for the day (roadmap slice 6) —
 *  `preparedCount` copies prepared, `usedCount` of those already cast; the
 *  remaining castable copies are always `preparedCount - usedCount`. Shared
 *  shape between `CastableSpellGrade` (cast bar) and `PreparableSpellGrade`
 *  (spellbook prepare UI) — the same underlying `CharacterSpellPreparation`
 *  row, just filtered/rendered differently per tab. */
export type PreparedSpellRef = SpellRef & {
  baseClassId: string;
  /** This spell's own grade (`BaseClassSpell.grade`) — *not* necessarily the grade of the row
   *  it's rendered in. Usually the same, but a prepared caster can prepare a spell into a
   *  higher-than-own-grade slot ("Zauber in einem höheren Slot vorbereiten", `roadmap.md`); such
   *  an entry shows up a second time, in that higher slot's grade row, while keeping its own real
   *  `grade` here (used for `dc` and the small grade tag `Spellbook.tsx` shows when it differs
   *  from the row). Optional only for a mock-character spellbook addition
   *  (`handleAddSpellToBook`'s local-state fallback), which never round-trips through `sheet.py`. */
  grade?: number;
  preparedCount: number;
  usedCount: number;
  /** Spell's full description text, for the cast-confirmation popup (`CastSpellModal`). */
  description: string;
  /** Component flags (`sheet.py`'s `_spell_components_payload`), formatted per language by
   *  `lib/spellComponents.ts` — `null` when no `BaseSpellComponent` row exists for this
   *  spell/tradition yet. */
  components: SpellComponents | null;
  /** `BaseSpell.range`/`BaseSpell.saving_throw` free-text PRD stat-block fields — `null` where
   *  not yet imported for this spell (most spells' components are missing this way too; see
   *  `components`'s own docstring). */
  range: string | null;
  savingThrow: string | null;
  /** Remaining PRD stat-block fields (`BaseSpell.school`/`casting_time`/`target_or_area`/
   *  `duration`/`spell_resistance`), shown in the cast-confirmation popup; free text, German only
   *  for now. `null` where not imported. */
  school: string | null;
  castingTime: string | null;
  target: string | null;
  duration: string | null;
  spellResistance: string | null;
  /** Save DC for this spell (`10 + grade + casting ability modifier`, `sheet.py`'s
   *  `casting_mod`) — same value for every spell in the same grade/class, carried per-spell
   *  (rather than only on the grade) so the cast-confirmation popup (`CastSpellModal`) can show
   *  it without needing the grade context. Absent for a mock-character spellbook addition
   *  (`handleAddSpellToBook`'s local-state fallback), which never round-trips through `sheet.py`
   *  to get a computed value. */
  dc?: number;
};

export interface CastableSpellGrade {
  grade: number;
  locked: boolean;
  availableAtLevel?: number;
  /** Total slots/day at this grade (class table + ability-modifier bonus) — absent for a
   *  locked grade. */
  perDay?: number;
  /** Save DC for this grade (`10 + grade + casting ability modifier`) — absent for a locked
   *  grade, same as `perDay`. */
  dc?: number;
  /** Which class this grade entry belongs to — a grade number is never merged across classes
   *  (`sheet.py`'s `_build_prepared_spell_grades` docstring), so this is unambiguous. Absent for
   *  the two hardcoded mock fixtures, which predate this field. */
  baseClassId?: string;
  /** `"arcane-prepared" | "divine-prepared" | "spontaneous"` — only arcane-prepared grades allow
   *  the "add to spellbook" action (`Spellbook.tsx`), matching what `POST .../spellbook` accepts.
   *  Absent for the two hardcoded mock fixtures, which predate this field. */
  spellType?: string;
  spells: PreparedSpellRef[];
  /** Pooled Perle-der-Macht counter for this grade (`sheet.py`'s `pearls_by_grade`) — the sum
   *  across every owned pearl of this grade, not per physical item. Present only when the
   *  character owns at least one such pearl. A spell chip with no casts left becomes clickable
   *  again (restore instead of cast) whenever `pearlsAvailable > 0`. */
  pearlsAvailable?: number;
  pearlsTotal?: number;
  /** Real remaining today for a spontaneous caster's (Barde/Hexenmeister/Mystiker) shared
   *  per-grade slot pool (`sheet.py`'s `remaining_spontaneous_slots_by_grade`) — absent for
   *  arcane-/divine-prepared grades, where each spell's own `preparedCount`/`usedCount` already
   *  tracks real per-spell state. Only present because that per-spell pair is a synthetic
   *  `1`/`0-or-1` flag for spontaneous grades, not a running count — this is the one place the
   *  actual "X of perDay left" number exists. */
  slotsAvailable?: number;
}

export interface PreparableSpellGrade {
  grade: number;
  locked: boolean;
  availableAtLevel?: number;
  perDay?: number;
  /** Save DC for this grade (`10 + grade + casting ability modifier`) — absent for a locked
   *  grade, same as `perDay`. */
  dc?: number;
  /** Which class this grade entry belongs to — see `CastableSpellGrade.baseClassId`. */
  baseClassId?: string;
  /** `"arcane-prepared" | "divine-prepared" | "spontaneous"` — only arcane-prepared grades show
   *  the "+ Zauber hinzufügen" picker (`Spellbook.tsx`), the one caster type `POST .../spellbook`
   *  accepts (spontaneous casters only learn spells at level-up; divine-prepared casters already
   *  have their whole class list available, nothing to add). Absent for the two hardcoded mock
   *  fixtures, which predate this field. */
  spellType?: string;
  spells: PreparedSpellRef[];
}

/** Only set for the small set of flat on-hit energy abilities (Aufflammen/Blitz/Eis/Säure and their
 *  crit-only siblings) — `rules/weapon_abilities.py`'s one exception to "no computed effect".
 *  `requiresActive` is always true today (they're all command-word-toggled), kept explicit rather
 *  than assumed in case a future non-toggled flat-damage ability is added. */
export interface GearSpecialAbilityBonusDamage {
  dice: string;
  type: string;
  requiresActive: boolean;
}

export interface GearSpecialAbility {
  name: string;
  description: string | null;
  bonusDamage?: GearSpecialAbilityBonusDamage | null;
}

/** Computed attack-bonus/damage-dice readout for one equipped weapon slot (backend `sheet.py`'s
 *  `_build_weapon_attacks`) — a static display number, not a dice roll (this app never rolls for
 *  the player, see `rules/weapon_abilities.py`'s module docstring). */
export interface WeaponAttack {
  key: string;
  hand: string;
  name: string;
  attackBonus: string;
  damage: string;
  /** Confirms an own-state-activated bonus is already folded into `attackBonus`/`damage` above
   *  (e.g. "Heftiger Angriff aktiv") — present only while the player has actually activated it
   *  (backend `POST .../effects`, `source_type: "feat"`), absent otherwise. */
  note?: string;
}

export interface GearItem {
  id: string;
  name: string;
  qty: number;
  /** Weapon/armor enhancement bonus, e.g. "+1". Only meaningful for magic gear. */
  enhancement?: string;
  /** Whether this character's copy is masterwork quality (PATCH .../gear/{item_id} with is_masterwork). */
  isMasterwork?: boolean;
  /** Freetext properties not (yet) in the BaseWeaponSpecialAbility catalog. */
  properties?: string[];
  /** Named catalog abilities (e.g. "Flammend") resolved from BaseWeaponSpecialAbility. */
  specialAbilities?: GearSpecialAbility[];
  /** "permanent" | "activatable" — only set for wondrous/ring/wand items. */
  activation?: string;
  /** Wand-style depleting charge counter; never resets. Present only when the item has BaseItem.maxCharges. */
  chargesRemaining?: number | null;
  maxCharges?: number;
  /** "N-mal pro Tag" counter; reset by POST .../rest. Present only when the item has BaseItem.usesPerDay. */
  usesRemainingToday?: number | null;
  usesPerDay?: number;
  /** On/off state for unlimited-use "activatable" items whose effect is toggled, not consumed. */
  isActive?: boolean;
  /** Spell stored in a wand instance (PATCH .../gear/{item_id} with stored_spell_id). */
  storedSpell?: string;
  /** Which special materials fit this item (`BaseMaterial.appliesTo`): armor_light/medium/heavy,
   *  shield, weapon, ammunition. Absent when no material can be picked. */
  materialKind?: string;
  /** The item's one special material (PATCH .../gear/{item_id} with material_id). */
  material?: GearMaterial;
  /** Market value of one copy / of all copies, in KM (backend `rules/item_value.py`).
   *  Absent for the hardcoded mock fixtures. */
  unitValueCp?: number;
  valueCp?: number;
  /** Part of the value isn't priced (material, flat-price ability, freetext property): a lower bound. */
  valueIncomplete?: boolean;
}

/** A gear item's special material with its computed effect lines (backend `rules/materials.py`). */
export interface GearMaterial {
  id: string;
  name: string;
  countsAsMasterwork: boolean;
  effects: string[];
  description: string | null;
}

/** One row of the special material catalog (`GET /api/materials`). */
export interface MaterialOption {
  id: string;
  name: string;
  appliesTo: string[];
  restrictionNote: string | null;
  countsAsMasterwork: boolean;
  /** PRD price table rows verbatim, display only. */
  priceModifiers: { item: string; price: string }[];
  description: string | null;
}

/** One physical wand (`CharacterWand`) — own stored spell and own charge counter. */
export interface Wand {
  id: string;
  spellId: string;
  spellName: string;
  /** Lowest grade any class has the stored spell at. */
  spellGrade: number;
  /** Minimum caster level for that grade (`2 * grade - 1`, at least 1). */
  casterLevel: number;
  chargesRemaining: number;
  maxCharges: number;
  /** Market value in KM, prorated by charges left. Absent for the hardcoded mock fixtures. */
  valueCp?: number;
}

/** Coin purse (PATCH .../coins). 10 KM = 1 SM, 10 SM = 1 GM, 10 GM = 1 PM. */
export interface Coins {
  pp: number;
  gp: number;
  sp: number;
  cp: number;
}

/** Inventory sums in KM (backend `sheet.py`). */
export interface Wealth {
  coinsCp: number;
  itemsCp: number;
  /** Some item value is only a lower bound (see `GearItem.valueIncomplete`). */
  itemsIncomplete: boolean;
}

export interface EquipmentSlotOption {
  value: string;
  label: string;
}

export interface EquipmentSlot {
  key: string;
  label: string;
  side: 'left' | 'right';
  row: number;
  options: EquipmentSlotOption[];
  selected: string;
}

export type ActionTag = 'standard' | 'reaction' | 'move' | 'full';

export interface ActionOption {
  id: string;
  icon: string;
  name: string;
  /** `null` when no real action-cost data exists for this entry's source (backend `sheet.py`'s
   *  `_build_actions`, roadmap slice 6 thin cut) — no field for it exists anywhere in the schema yet,
   *  so this stays unset rather than guessed. */
  tag: ActionTag | null;
  description: string;
  /** Absent on the older mock fixture characters' hardcoded action cards (never meant to be
   *  interactive) — present for every real, DB-backed entry. */
  sourceType?: 'spell' | 'class_ability' | 'feat' | 'gear';
  sourceId?: string;
  /** Only meaningful when `sourceType` is `'gear'` — which endpoint a click should call. */
  gearActionKind?: 'use' | 'toggle';
  /** Only meaningful when `sourceType` is `'gear'` — the item's current `CharacterGear.is_active`.
   *  Purely a display flag on this card (a toggle never creates a `CharacterEffect` row, so it
   *  never shows up in "Aktive Effekte" — this is the only place its on/off state is visible). */
  isActive?: boolean;
  /** Only meaningful when `sourceType` is `'feat'` — pre-fills the activation modal's duration
   *  field from `BaseFeat.default_duration_rounds` (e.g. Heftiger Angriff's 1 round), same role
   *  `ConditionCatalogEntry.defaultDurationRounds` plays for conditions; the player can still
   *  override it. */
  defaultDurationRounds?: number | null;
  /** Present for a discrete once-a-day action with no duration to track as an active effect: a
   *  `sourceType: 'class_ability'` entry with no `gearActionKind` (e.g. Erneuerte Lebenskraft) —
   *  a click opens `UseAbilityModal` and confirming calls `PATCH .../class-abilities/{id}/use`
   *  instead of the duration-form `ActivateEffectModal` other class-ability cards use. Reset to
   *  `usesPerDay` by the same "+1 Tag"/rest calls that clear every other `DAILY_LIMITS` pool. The
   *  card is disabled once this reaches 0. */
  usesRemainingToday?: number | null;
  usesPerDay?: number | null;
  /** Present only for a `usesRemainingToday`-shaped entry whose ability has a computed save DC
   *  registered in the backend's `SAVE_DC_HANDLERS` (e.g. Hexenmeister's Wasserstoß, "SG 10 + halbe
   *  Hexenmeisterstufe + CH-Modifikator") — same idea as `PreparedSpellRef.dc`, just for a class
   *  ability instead of a spell. `undefined`/`null` for every other daily-limited ability rather
   *  than a guessed value. */
  dc?: number | null;
  /** Same computed read-out as the ability's `classFeatures` entry `summary` (e.g. Blendender
   *  Blitz's "1W6+3 Elektrizität ..."), repeated on its action card. */
  summary?: string | null;
  /** Present for a `sourceType: 'class_ability'` entry whose ability is both `is_persistent_effect`
   *  (needs the full `ActivateEffectModal` for duration/target-item, e.g. Kampfrausch, Kampfmagus's
   *  Arkaner Vorrat) *and* daily-pool-limited — deliberately a different pair from
   *  `usesRemainingToday`/`usesPerDay` above, which also switches `handleActionClick` to the
   *  simple "/use" endpoint; this pair is display-only; routing stays on `usesRemainingToday`.
   *  Same numbers as this ability's `ActiveEffect.dailyLimitRemaining`/`dailyLimitTotal`. */
  dailyLimitRemaining?: number | null;
  dailyLimitTotal?: number | null;
  /** Same as `ActivatableRef.options`/`optionLimit`. */
  options?: EffectOption[];
  optionLimit?: number;
  /** Same as `ActivatableRef.formChoices`. */
  formChoices?: FormChoices | null;
}

export type EffectVariant = 'buff' | 'debuff' | 'neutral';

/** A condition/effect definition from the shared catalog (`/api/effects`) — the same for every
 *  character, same as a feat or trait definition. Not character state. */
export interface EffectDef {
  id: string;
  icon: string;
  amount: string;
  name: string;
  detail: string;
  /** Instructional label for the catalog entry, e.g. "Aktivieren" / "Wirken". */
  durationLabel: string;
}

/** An effect currently applied to a specific character — character state, part of the
 *  character resource just like feats or gear. */
export interface Effect {
  id: string;
  icon: string;
  amount: string;
  name: string;
  detail: string;
  variant: EffectVariant;
  active: boolean;
  /** Rounds remaining, or null for "until rest" / "while active" effects that only clear on rest/day-advance. */
  durationRounds: number | null;
  durationLabel: string;
}

/** Combined view the effects panel/search renders: this character's active effects plus the
 *  full catalog of effects not currently active on them. Assembled client-side, not fetched
 *  as one resource, since the two halves come from different endpoints with different scope. */
export interface EffectsView {
  effectsActive: Effect[];
  effectsAvailable: EffectDef[];
}

export type EffectSourceType = 'spell' | 'class_ability' | 'condition' | 'feat' | 'custom';

/** What a custom poison/disease (`sourceType: 'custom'`) does on a failed save. */
export interface Affliction {
  saveType: 'fort' | 'reflex' | 'will';
  saveDc: number;
  /** Ability key ("ST", "GE", ...). */
  ability: string;
  damageKind: 'damage' | 'drain';
  /** A plain number ("1") or dice ("1W3"). */
  damageDice: string;
  /** Saves left before it ends on its own, `null` without a cap. */
  savesRemaining: number | null;
}
export type ConditionType = 'condition' | 'poison' | 'disease';

/** One row from the shared condition/poison/disease catalog (`/api/conditions`) — same for every
 *  character, same as a feat or trait definition. Not character state. Distinct from the older
 *  `EffectDef`/`/api/effects` mock catalog (icon/amount/variant), which predates this backend model. */
export interface ConditionCatalogEntry {
  id: string;
  name: string;
  description: string;
  type: ConditionType;
  /** Fixed-number defaults parsed out of `description` at seed time (rounds-normalized) —
   *  `null` where the source text was dice-based, unstated, or in an unsupported unit (e.g.
   *  weeks). Used to pre-fill the activation form; the player can still override them. */
  defaultIncubationRounds: number | null;
  defaultDurationRounds: number | null;
  defaultFrequencyRounds: number | null;
  defaultSuccessesRequired: number | null;
  /** See `todos.md`'s "Effekt-Handler-Inventar" — most conditions still only
   *  have a classification decision pending, no `EFFECT_HANDLERS[id]` entry
   *  yet. */
  hasHandler: boolean;
}

/** A persistent-effect spell, class ability, or feat this character actually knows/has, minimal
 *  shape since the picker just needs something to activate by id. `description`, when set, is only
 *  ever a daily-limited ability's remaining-today count (e.g. Kampfrausch's rounds/day) — most
 *  entries have none. `defaultDurationRounds` (feats, e.g. Heftiger Angriff's 1 round; class
 *  abilities, e.g. Kampfmagus's Arkaner Vorrat's 1 minute) pre-fills the activation modal's
 *  duration field, same role `ConditionCatalogEntry`'s own default plays for conditions — the
 *  player can still override it. `durationRoundsPerLevel` (spells only, e.g. Magierrüstung's 600 =
 *  "1 Stunde/Stufe") is that field's per-level counterpart: unlike a flat `defaultDurationRounds`,
 *  a spell whose PRD duration scales with caster level has no single constant to pre-fill with —
 *  the activation modal instead recomputes the duration field live as the player types a level. */
/** One pickable option of an activatable ability whose effect is "pick N of these" (backend
 *  `BaseClassAbilityEffectOption`, e.g. the Jäger's Tieraspekt: Bär, Falke, ...). `hasHandler`/
 *  `partialNote` — same "Nur Text"/"Teilweise" meaning as on `classFeatures`. */
export interface EffectOption {
  key: string;
  name: string;
  description: string;
  hasHandler: boolean;
  partialNote: string | null;
}

/** One creature a form spell allows (backend `app/forms.py`'s `form_choices`). */
export interface FormCreatureChoice {
  key: string;
  name: string;
  size: string;
  creatureType: string;
}

/** The active form on the sheet (backend `sheet.py`'s `_form_payload`): the creature taken, the
 *  form spell whose rules apply, and the abilities it passes on (`rangeM` where it has one). While
 *  `meldsGear`, armor/shield bonuses and weapons are off; the sheet's other values already include
 *  the form. */
export interface ActiveForm {
  creature: string;
  spell: string;
  size: string;
  meldsGear: boolean;
  abilities: { name: string; rangeM: number | null }[];
}

/** What a form source (Tiergestalt, roadmap slice 13) offers right now: the form spells whose
 *  rules may apply, strongest first, each with the creatures it allows. `durationRounds` pre-fills
 *  the activation modal (Tiergestalt: 1 hour per druid level). */
export interface FormChoices {
  durationRounds: number | null;
  forms: { spellId: string; spellName: string; creatures: FormCreatureChoice[] }[];
}

export interface ActivatableRef {
  key: string;
  name: string;
  description?: string | null;
  defaultDurationRounds?: number | null;
  durationRoundsPerLevel?: number | null;
  /** Present for a "pick N of these" ability — the activation modal asks for 1..`optionLimit`
   *  of them (e.g. Tieraspekt: one aspect, two from 8th). */
  options?: EffectOption[];
  optionLimit?: number;
  /** Present for a form source (Tiergestalt) — the activation modal asks for a form spell and a
   *  creature. `null` for every other ability. */
  formChoices?: FormChoices | null;
}

/** One applied `CharacterEffect` instance (backend roadmap slice 5) — real character state, distinct
 *  from the older mock `Effect`/`effectsActive` seal system. `null` fields are simply not tracked for
 *  this instance (e.g. a plain buff has no frequency/successes, a poison has no plain duration). */
export interface ActiveEffect {
  id: string;
  sourceType: EffectSourceType;
  sourceId: string;
  /** Only set when `sourceType` is `'condition'` or `'custom'` — spells/class abilities have no equivalent
   *  subcategory. Used to pick the right icon without a second lookup into the catalog. */
  conditionType: ConditionType | null;
  /** Set only for `sourceType: 'custom'`. */
  affliction?: Affliction | null;
  /** Already names the picked options for a "pick N" effect ("Tieraspekt: Bär, Falke"). */
  name: string;
  /** The picked `EffectOption` keys — empty for every other effect. */
  optionIds: string[];
  level: number | null;
  incubationRemaining: number | null;
  durationRemaining: number | null;
  frequencyRounds: number | null;
  nextCheckIn: number | null;
  successesCurrent: number;
  successesRequired: number | null;
  /** Set only for an ability registered in the backend's `DAILY_LIMITS` (e.g. Kampfrausch) — its
   *  rounds/uses remaining today out of the computed daily total. `null` for everything else,
   *  including this same ability once its own pool is exhausted and it's no longer active. */
  dailyLimitRemaining: number | null;
  dailyLimitTotal: number | null;
  /** `false` for an effect derived from equipped gear (e.g. an item that permanently grants a
   *  spell's effect while worn) — there is no underlying row to delete, it goes away on its own
   *  when the item is unequipped, so the seal hides its remove button for these. */
  removable: boolean;
}

export interface CompanionLevel {
  track: 'animal_companion' | 'familiar';
  /** "Tiergefährte/Reittier" | "Vertrauter". */
  label: string;
  /** Capped at the character level. */
  level: number;
  /** Sum before that cap. */
  uncapped: number;
  breakdown: { label: string; value: number; detail: string | null }[];
  /** This track's entitlements (backend `app/companions.py`): allowed species and the
   *  companion filling each slot. `hitDice` = HP values a new companion needs right now. */
  slots: CompanionSlot[];
}

export interface CompanionSlot {
  track: 'animal_companion' | 'familiar';
  slotKey: string;
  level: number;
  hitDice: number | null;
  species: { id: string; name: string }[];
  /** Selectable archetypes (house rule) — empty for a familiar slot. */
  archetypes: CompanionArchetype[];
  companion: { id: string; name: string } | null;
}

/** An animal companion archetype (house rule, backend `BaseCompanionArchetype`). */
export interface CompanionArchetype {
  id: string;
  name: string;
  description: string;
}

/** A companion's own sheet section (backend `companion_payload`). */
export interface CompanionInfo {
  master: { id: string; name: string };
  track: 'animal_companion' | 'familiar';
  trackLabel: string;
  slotKey: string;
  /** `null` once the master lost the entitlement (`orphaned`). */
  effectiveLevel: number | null;
  breakdown: { label: string; value: number; detail: string | null }[];
  orphaned: boolean;
  hitDice: number;
  expectedHitDice: number | null;
  bonusTricks: number;
  advancementChoice: 'species' | 'dex_con';
  advanced: boolean;
  /** The companion's archetype, `null` for none; `archetypeOptions` empty for a familiar. */
  archetype: { id: string; name: string } | null;
  archetypeOptions: CompanionArchetype[];
  /** HD whose choices (skills, feats, ability increase, HP) are still open — filled in the
   *  level-up wizard's companion mode (roadmap slice 10 step 3); `openHitPoints` of those
   *  still need their HP roll (added by the HD sync on the master's level-up). */
  openHitDice: number;
  openHitPoints: number;
  /** What the master shares that the sheet only describes (Waldläufer's Erzfeinde, Paladin
   *  mount extras). */
  masterNotes: string[];
  /** Known tricks (roadmap slice 10 step 5) — always empty for a familiar. */
  tricks: CompanionTrick[];
  trickPurpose: { id: string; name: string } | null;
  /** `null` for a familiar. `trained.max` `null` = no limit (IN 3+). `overLimit`: a limit
   *  dropped below the stored picks — kept, only flagged. */
  trickLimits: {
    bonus: { used: number; max: number };
    trained: { used: number; max: number | null };
    intelligence: number;
    overLimit: boolean;
  } | null;
}

export interface CompanionTrick {
  id: string;
  name: string;
  dc: number;
  /** Slots it takes up — 2 for "Angreifen (alle Wesen)". */
  cost: number;
  description: string;
  source: 'bonus' | 'trained';
  /** The training (Aufgabe) it came with, if any. */
  purposeName: string | null;
}

/** `GET /api/companion-tricks?character_id=…` — the catalog, with why this companion can't
 *  learn an entry (`unavailableReason`, e.g. "braucht Geruchssinn"). */
export interface TrickCatalog {
  tricks: {
    id: string;
    name: string;
    dc: number;
    cost: number;
    description: string;
    variantOfId: string | null;
    requiredAbility: string | null;
    unavailableReason: string | null;
  }[];
  purposes: {
    id: string;
    name: string;
    dc: number;
    weeks: number;
    description: string;
    trickIds: string[];
    unavailableReason: string | null;
  }[];
}

export type CharacterRole = 'player' | 'npc' | 'monster';

export interface Character {
  id: string;
  name: string;
  race: string;
  className: string;
  /** Structured per-class breakdown behind the single `className` display string above —
   *  `sheet.py`'s `character.classes` — one entry per taken class, real `base_class_id`s. Lets
   *  the "add to spellbook" picker (`Spellbook.tsx`) resolve a spell grade's `baseClassId` back
   *  to a class name for `GET /api/spells-by-class` (keyed by name, not id). Optional/absent for
   *  the two hardcoded mock fixtures, which predate this field. */
  classes?: { id: string; className: string }[];
  archetype: string;
  /** Alignment code (`lib/alignment.ts`) or `null` — characters created before alignment
   *  existed have none. Absent for the two hardcoded mock fixtures. */
  alignment?: string | null;
  level: number;
  hp: { current: number; max: number; temporary: number };
  armorClass: number;
  /** What `armorClass` is made of (base 10, Dex mod, every equipped/granted
   * AC bonus) — absent for the two hardcoded mock fixtures, which predate
   * this field. */
  armorClassBreakdown?: BreakdownEntry[];
  /** Berührungs-RK: `armorClass` without armor, shield and natural armor. */
  armorClassTouch: number;
  armorClassTouchBreakdown?: BreakdownEntry[];
  /** RK while denied the Dexterity bonus to AC ("auf dem falschen Fuß") —
   * `armorClass` minus the Dex mod and any dodge-type bonus (both are lost
   * in that case per PF1e RAW). */
  armorClassFlatFooted: number;
  armorClassFlatFootedBreakdown?: BreakdownEntry[];
  initiative: string;
  speed: string;
  /** Non-land movement speed, if any (e.g. Katzenvolk's Kletterer, 6 m
   * Klettern) — `null` for the overwhelming majority of characters who have
   * none. */
  climbSpeed: string | null;
  /** Non-land movement speed, if any (e.g. Hexenmeister's Aquatische
   * Anpassung, 9/18 m Schwimmen) — `null` for the overwhelming majority of
   * characters who have none. */
  swimSpeed: string | null;
  /** Fly speed while an activatable source is running (Mystiker's Luftschwingen), plus its
   * maneuverability label ("Durchschnittlich"/"Perfekt") — both `null` otherwise. */
  flySpeed: string | null;
  flyManeuverability: string | null;
  /** Burrow speed (backend `ModifierTarget.BURROW_SPEED`), `null` without one. Absent for the
   *  two hardcoded mock fixtures. */
  burrowSpeed?: string | null;
  /** Senses (backend `rules/senses.py`): Dunkelsicht, Dämmersicht, Geruchssinn — empty without
   *  any. Absent for the two hardcoded mock fixtures. */
  senses?: Sense[];
  /** Defenses (backend `rules/defenses.py`): ZR, SR, Energieresistenzen — empty without any.
   *  Absent for the two hardcoded mock fixtures. */
  defenses?: Defense[];
  roundLabel: string;
  abilities: AbilityScore[];
  saves: StatEntry[];
  combat: StatEntry[];
  skills: SkillEntry[];
  feats: DescribedEntry[];
  traits: DescribedEntry[];
  classFeatures: DescribedEntry[];
  /** Effective master level per companion track (backend `rules/companions.py`) — only tracks
   *  the character has a companion source for. Absent for the two hardcoded mock fixtures. */
  companionLevels?: CompanionLevel[];
  /** "companion" for an animal companion's own sheet. Absent for the two mock fixtures. */
  kind?: 'character' | 'companion';
  /** NPCs and monsters belong to the game master. Absent for the two mock fixtures. */
  role?: CharacterRole;
  /** A monster whose hit dice aren't class levels: it has no level-up. */
  racialHitDice?: boolean;
  companion?: CompanionInfo | null;
  raceAbilities: DescribedEntry[];
  /** The active form (Gestalt, roadmap slice 13), `null` outside one. Absent for the two mock
   *  fixtures. */
  form?: ActiveForm | null;
  /** Values currently legal for a favored-class-bonus level-up pick
   *  (`"hp"`/`"skill"` plus this character's race+class-specific
   *  alternates) — empty without a favored class. Absent for the two
   *  hardcoded mock fixtures, which predate this field. */
  favoredClassBonusOptions?: string[];
  /** Accumulated favored-class-bonus picks across the character's whole
   *  career (any favored class, not just the current one) — "hp"/"skill"
   *  picks never appear here, see `FavoredClassBonusEntry`'s docstring.
   *  Absent for the two hardcoded mock fixtures. */
  favoredClassBonuses?: FavoredClassBonusEntry[];
  spellsKnown: CastableSpellGrade[];
  gear: GearItem[];
  /** Absent for the two hardcoded mock fixtures. */
  wands?: Wand[];
  /** Absent for the two hardcoded mock fixtures. */
  coins?: Coins;
  /** Absent for the two hardcoded mock fixtures. */
  wealth?: Wealth;
  weaponAttacks: WeaponAttack[];
  equipmentSlots: EquipmentSlot[];
  spellbook: PreparableSpellGrade[];
  actions: ActionOption[];
  effectsActive: Effect[];
  activeEffects: ActiveEffect[];
  activatableSpells: ActivatableRef[];
  activatableClassAbilities: ActivatableRef[];
  /** Known feats flagged `is_persistent_effect` (backend `BaseFeat`, 2026-08-16, e.g. Heftiger
   *  Angriff) — the feat counterpart to `activatableSpells`/`activatableClassAbilities`. */
  activatableFeats: ActivatableRef[];
  /** Persistent-effect class abilities with `activation_scope` `'external'`/`'both'` (backend
   *  `BaseClassAbility`) — effects this character can receive from someone else's ability (e.g. a
   *  Barde's Lied des Mutes) even if they don't have it granted themselves. Not gated by ownership,
   *  same as `conditionsCatalog`. */
  externalClassAbilities: ActivatableRef[];
  /** Persistent-effect spells (backend `BaseSpell`) whose `range` isn't `"Persönlich"` — a touch/
   *  close/medium/long-range spell (e.g. Magierrüstung) can be cast on this character by someone
   *  else's caster, so it's offered regardless of whether this character knows it themselves, same
   *  reasoning as `externalClassAbilities`. `activatableSpells` stays the character's own known
   *  spells only (any range, including `"Persönlich"`, self-only by definition). */
  externalSpells: ActivatableRef[];
}

/** One sense on the sheet's "Sinne" line. `range` is `null` for a sense without one
 *  (Dämmersicht); `note` carries a drawback (lichtempfindlich); `sources` names the granting
 *  abilities. */
export interface Sense {
  key: string;
  label: string;
  range: string | null;
  note: string | null;
  sources: string[];
}

/** One entry on the sheet's "Verteidigung" line, already formatted by the backend ("ZR 11",
 *  "SR 5/Böses", "Resistenz Kälte 10"); `sources` names the granting abilities. */
export interface Defense {
  key: string;
  targetId: string | null;
  text: string;
  sources: string[];
}

