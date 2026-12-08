import type { CreationDraft } from '../../types/creationDraft';
import type { CreationOptions } from '../../types/creationOptions';
import { alignmentLabel } from '../../lib/alignment';
import {
  abilityIncreaseLevels,
  abilityMod,
  classDef,
  favoredLevels,
  formatMod,
  formatPrice,
  genderLabel,
  gearTotalValue,
  grantedSpellsForClass,
  selectedRace,
  skillBonus,
  skillSpecializationBonus,
  spellcastingClasses,
  spellIdsForSubmission,
  totalAbility,
  totalLevel,
} from '../../lib/creationCalculations';

type SubmitState = 'idle' | 'submitting' | 'success' | 'error';

interface SummaryStepProps {
  draft: CreationDraft;
  options: CreationOptions;
  submitState: SubmitState;
  submitErrorMessage: string;
}

export function SummaryStep({ draft, options, submitState, submitErrorMessage }: SummaryStepProps) {
  const race = selectedRace(draft, options);
  const level = totalLevel(draft);
  const gearValue = gearTotalValue(draft.gear);

  const skillLines = options.skills.filter((s) => (draft.skillRanks[s.id] || 0) > 0);
  const specializationLines = draft.skillSpecializations.filter((e) => e.ranks > 0);
  const skillById = new Map(options.skills.map((s) => [s.id, s]));
  const specializationNameById = new Map(options.skillSpecializations.map((s) => [s.id, s.name]));
  const featById = new Map(options.feats.map((f) => [f.id, f]));
  const traitById = new Map(options.traits.map((t) => [t.id, t]));
  const itemNameById = new Map(options.items.map((i) => [i.id, i.name]));
  const skillNameById = new Map(options.skills.map((s) => [s.id, s.name]));

  // Appends the chosen weapon/skill/school to a feat's display name (e.g.
  // "Waffenfokus (Langschwert)") — same formatting as the real character
  // sheet's build_character_sheet (backend/app/sheet.py).
  function featLabel(featId: string): string {
    const feat = featById.get(featId);
    if (!feat) return featId;
    const subChoice = draft.featSubChoices[featId];
    if (!subChoice) return feat.name;
    const label =
      feat.subChoiceType === 'weapon'
        ? itemNameById.get(subChoice)
        : feat.subChoiceType === 'skill'
          ? skillNameById.get(subChoice)
          : feat.subChoiceType === 'spell_school' || feat.subChoiceType === 'manifestation'
            ? subChoice
            : undefined;
    return label ? `${feat.name} (${label})` : feat.name;
  }

  // Appends the chosen skill to a trait's display name (e.g. "Gewitztes
  // Wortspiel (Bluffen)") — same reasoning and formatting as `featLabel`,
  // sized for traits' one sub-choice kind (see backend/app/sheet.py's
  // `_build_traits`).
  function traitLabel(traitId: string): string {
    const trait = traitById.get(traitId);
    if (!trait) return traitId;
    const skillChoice = draft.traitSkillChoices[traitId];
    const label = skillChoice ? skillNameById.get(skillChoice) : undefined;
    return label ? `${trait.name} (${label})` : trait.name;
  }

  const optionLines: { label: string; value: string }[] = [];
  for (const row of draft.classRows) {
    const cls = classDef(options, row.className);
    for (const group of cls?.optionGroups ?? []) {
      const chosen = row.options[group.key] ?? [];
      if (chosen.length) {
        optionLines.push({ label: `${row.className} — ${group.label.replace(/\s*\(.*\)/, '')}`, value: chosen.join(', ') });
      }
    }
  }

  const spellNameById = new Map(Object.values(options.spellsByClass).flat().map((s) => [s.id, s.name]));
  // Picked spells (`spellIdsForSubmission`, keyed by base_class_id) plus
  // whatever `grantedSpellsForClass` adds for free (a curse/bloodline/
  // patron choice, e.g. Heimgesucht's Magierhand/Telekinese/...) — the
  // latter never appears in `spellIdsForSubmission` at all (that function
  // deliberately strips them, since the backend inserts them on its own),
  // so without merging it back in here the Übersicht would silently omit
  // spells the character actually ends up knowing.
  const pickedByBaseClassId = spellIdsForSubmission(draft, options);
  const spellLines = spellcastingClasses(draft, options)
    .map((className) => {
      const baseClassId = classDef(options, className)?.id;
      const pickedNames = (baseClassId ? pickedByBaseClassId[baseClassId] : undefined)?.map(
        (id) => spellNameById.get(id) ?? id,
      ) ?? [];
      const grantedNames = grantedSpellsForClass(draft, options, className).map((s) => s.name);
      return [className, [...pickedNames, ...grantedNames]] as const;
    })
    .filter(([, names]) => names.length > 0);

  return (
    <>
      <div className="summary-grid">
        <div className="summary-block">
          <div className="sb-title">Grunddaten</div>
          <div className="sb-line"><span>Name</span><span className="val">{draft.name.trim() || '—'}</span></div>
          <div className="sb-line"><span>Geschlecht</span><span className="val">{genderLabel(draft.gender)}</span></div>
          <div className="sb-line"><span>Gesinnung</span><span className="val">{alignmentLabel(draft.alignment)}</span></div>
          <div className="sb-line"><span>Rasse</span><span className="val">{race ? race.name : '—'}</span></div>
          <div className="sb-line">
            <span>Rassenbonus-Attribut</span>
            <span className="val">
              {race && race.flex
                ? draft.flexAbility
                  ? options.abilities.find((a) => a.key === draft.flexAbility)?.name ?? draft.flexAbility
                  : '— noch nicht gewählt —'
                : race
                  ? '– (feste Werte)'
                  : '—'}
            </span>
          </div>
          <div className="sb-line"><span>Alt. Volksmerkmale</span><span className="val">{draft.altTraits.length ? draft.altTraits.join(', ') : 'Keine'}</span></div>
          <div className="sb-line"><span>Charakterstufe</span><span className="val">{level}</span></div>
        </div>

        <div className="summary-block">
          <div className="sb-title">Klassen</div>
          {draft.classRows.length === 0 ? (
            <div className="sb-line"><span>—</span></div>
          ) : (
            draft.classRows.map((row) => (
              <div className="sb-line" key={row.id}>
                <span>{row.className}{row.archetypes.length ? ` (${row.archetypes.join(', ')})` : ''}</span>
                <span className="val">Stufe {row.level}</span>
              </div>
            ))
          )}
          {favoredLevels(draft).map((lvl) => {
            const value = draft.favoredClassBonus[String(lvl)];
            const label = value === 'hp' ? '+1 Trefferpunkt' : value === 'skill' ? '+1 Fertigkeitsrang' : value ?? '— noch nicht gewählt —';
            return (
              <div className="sb-line" key={lvl}>
                <span>Bevorzugte Klasse — Bonus (Stufe {lvl})</span>
                <span className="val">{label}</span>
              </div>
            );
          })}
          {draft.secondaryClassName && (
            <div className="sb-line">
              <span>Sekundärklasse (Alternativregel)</span>
              <span className="val">
                {draft.secondaryClassName}
                {Object.values(draft.secondaryClassOptions).flat().length > 0
                  ? ` (${Object.values(draft.secondaryClassOptions).flat().join(', ')})`
                  : ''}
              </span>
            </div>
          )}
          {level > 1 && (
            <div className="sb-line">
              <span>Trefferpunkte-Würfe (Stufe 2–{level})</span>
              <span className="val">
                {Array.from({ length: level - 1 }, (_, i) => i + 2)
                  .map((lvl) => draft.hitPoints[String(lvl)] ?? '?')
                  .join(', ')}
              </span>
            </div>
          )}
        </div>

        <div className="summary-block">
          <div className="sb-title">Attribute</div>
          {options.abilities.map((a) => {
            const total = totalAbility(draft, options, a.key);
            return (
              <div className="sb-line" key={a.key}>
                <span>{a.name}</span>
                <span className="val">{total} ({formatMod(abilityMod(total))})</span>
              </div>
            );
          })}
          {abilityIncreaseLevels(draft).map((lvl) => {
            const key = draft.abilityIncreases[String(lvl)];
            const abilityName = key ? options.abilities.find((a) => a.key === key)?.name ?? key : null;
            return (
              <div className="sb-line" key={lvl}>
                <span>Attributssteigerung (Stufe {lvl})</span>
                <span className="val">{abilityName ?? '— noch nicht gewählt —'}</span>
              </div>
            );
          })}
        </div>

        <div className="summary-block">
          <div className="sb-title">Ausrüstung</div>
          <div className="sb-line"><span>Startgold</span><span className="val">{draft.gold} GM</span></div>
          <div className="sb-line"><span>Gegenstände</span><span className="val">{draft.gear.length}</span></div>
          <div className="sb-line"><span>Inventarwert</span><span className="val">{formatPrice(gearValue)}</span></div>
          <div className="sb-line">
            <span>Restgold (Startbörse)</span>
            <span className="val">{formatPrice(Math.max(0, draft.gold - gearValue))}</span>
          </div>
        </div>

        <div className="summary-block summary-full">
          <div className="sb-title">Fertigkeiten</div>
          {skillLines.length === 0 && specializationLines.length === 0 ? (
            <div className="sb-line"><span>Keine Fertigkeitsränge vergeben.</span></div>
          ) : (
            <>
              {skillLines.map((s) => {
                const ranks = draft.skillRanks[s.id] || 0;
                const bonus = skillBonus(draft, options, s.id, s.ability);
                return (
                  <div className="sb-line" key={s.id}>
                    <span>{s.name} ({ranks} Rang)</span>
                    <span className="val">{formatMod(bonus)}</span>
                  </div>
                );
              })}
              {specializationLines.map((entry) => {
                const skill = skillById.get(entry.skillId);
                if (!skill) return null;
                const label = entry.specializationId
                  ? specializationNameById.get(entry.specializationId) ?? '?'
                  : entry.customSpecialization || '…';
                const bonus = skillSpecializationBonus(draft, options, entry, skill.ability);
                return (
                  <div className="sb-line" key={entry.localId}>
                    <span>{skill.name} ({label}) ({entry.ranks} Rang)</span>
                    <span className="val">{formatMod(bonus)}</span>
                  </div>
                );
              })}
            </>
          )}
        </div>

        <div className="summary-block summary-full">
          <div className="sb-title">Talente</div>
          <div className="summary-chips">
            {draft.feats.length === 0 ? (
              <span className="selected-empty">Keine Talente gewählt.</span>
            ) : (
              draft.feats.map((id) => <span className="chip active" key={id}>{featLabel(id)}</span>)
            )}
          </div>
        </div>

        <div className="summary-block summary-full">
          <div className="sb-title">Wesenszüge</div>
          <div className="summary-chips">
            {draft.traits.length === 0 ? (
              <span className="selected-empty">Keine Wesenszüge gewählt.</span>
            ) : (
              draft.traits.map((id) => <span className="chip active" key={id}>{traitLabel(id)}</span>)
            )}
          </div>
        </div>

        <div className="summary-block summary-full">
          <div className="sb-title">Klassenoptionen</div>
          {optionLines.length === 0 ? (
            <div className="sb-line"><span>Keine Zusatzoptionen.</span></div>
          ) : (
            optionLines.map((line, i) => (
              <div className="sb-line" key={i}><span>{line.label}</span><span className="val">{line.value}</span></div>
            ))
          )}
        </div>

        <div className="summary-block summary-full">
          <div className="sb-title">Zauber</div>
          {spellLines.length === 0 ? (
            <div className="sb-line"><span>Keine Zauber ausgewählt.</span></div>
          ) : (
            spellLines.map(([className, spells]) => (
              <div className="sb-line" key={className}><span>{className}</span><span className="val">{spells.join(', ')}</span></div>
            ))
          )}
        </div>
      </div>

      {submitState === 'success' && (
        <div className="confirm-banner">✦ Charakter wurde erstellt und gespeichert.</div>
      )}
      {submitState === 'error' && (
        <div className="confirm-banner confirm-banner-error">{submitErrorMessage}</div>
      )}
    </>
  );
}
