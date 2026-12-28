import { useState } from 'react';
import type { Affliction } from '../../types/character';
import { DAMAGE_KIND_LABELS, SAVE_TYPE_LABELS, isValidDamageDice } from '../../lib/affliction';
import { fieldToRounds, type UnitField } from '../../lib/time';
import { UnitValueField } from './UnitValueField';

/** Request body of `POST /api/characters/{id}/afflictions`. */
export interface CustomAfflictionInput {
  name: string;
  type: 'poison' | 'disease';
  save_type: Affliction['saveType'];
  save_dc: number;
  damage_ability: string;
  damage_kind: Affliction['damageKind'];
  damage_dice: string;
  frequency_rounds: number;
  incubation_remaining: number | null;
  saves_total: number | null;
  successes_required: number | null;
}

interface CustomAfflictionModalProps {
  abilities: { key: string; label: string }[];
  onCancel: () => void;
  onAdd: (input: CustomAfflictionInput) => void;
}

function toInt(value: string): number | null {
  const parsed = parseInt(value, 10);
  return Number.isFinite(parsed) ? parsed : null;
}

/** Form for a poison/disease of this one character only — mounted while open, so every opening
 *  starts with a fresh form. */
export function CustomAfflictionModal({ abilities, onCancel, onAdd }: CustomAfflictionModalProps) {
  const [name, setName] = useState('');
  const [type, setType] = useState<CustomAfflictionInput['type']>('poison');
  const [ability, setAbility] = useState(abilities[0]?.key ?? 'ST');
  const [damageKind, setDamageKind] = useState<Affliction['damageKind']>('damage');
  const [damageDice, setDamageDice] = useState('');
  const [saveType, setSaveType] = useState<Affliction['saveType']>('fort');
  const [saveDc, setSaveDc] = useState('');
  const [frequency, setFrequency] = useState<UnitField>({ value: '1', unit: 'round' });
  const [incubation, setIncubation] = useState<UnitField>({ value: '', unit: 'day' });
  const [savesTotal, setSavesTotal] = useState('');
  const [successesRequired, setSuccessesRequired] = useState('1');

  const dc = toInt(saveDc);
  const frequencyRounds = fieldToRounds(frequency);
  const valid = Boolean(name.trim()) && isValidDamageDice(damageDice) && dc != null && dc >= 0 && Boolean(frequencyRounds);

  function handleTypeChange(next: CustomAfflictionInput['type']) {
    setType(next);
    // Poisons usually tick per round, diseases per day.
    setFrequency({ value: '1', unit: next === 'poison' ? 'round' : 'day' });
  }

  function handleAdd() {
    if (!valid || dc == null || !frequencyRounds) return;
    onAdd({
      name: name.trim(),
      type,
      save_type: saveType,
      save_dc: dc,
      damage_ability: ability,
      damage_kind: damageKind,
      damage_dice: damageDice,
      frequency_rounds: frequencyRounds,
      incubation_remaining: fieldToRounds(incubation) || null,
      saves_total: toInt(savesTotal) || null,
      successes_required: toInt(successesRequired) || null,
    });
  }

  return (
    <div
      className="modal-overlay open"
      onClick={(e) => {
        if (e.target === e.currentTarget) onCancel();
      }}
    >
      <div className="modal-dialog" onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h2>Eigenes Gift / Krankheit</h2>
          <button type="button" className="modal-close" onClick={onCancel}>✕</button>
        </div>
        <div className="modal-body">
          <div className="activate-effect-field">
            <div className="detail-label">Name</div>
            <div className="activate-effect-value-row">
              <input type="text" aria-label="Name" maxLength={255} value={name} onChange={(e) => setName(e.target.value)} />
              <select
                aria-label="Art"
                value={type}
                onChange={(e) => handleTypeChange(e.target.value as CustomAfflictionInput['type'])}
              >
                <option value="poison">Gift</option>
                <option value="disease">Krankheit</option>
              </select>
            </div>
          </div>
          <div className="activate-effect-field">
            <div className="detail-label">Wirkung je Fehlschlag (z. B. 1W3 oder 1)</div>
            <div className="activate-effect-value-row">
              <input
                type="text"
                aria-label="Höhe"
                placeholder="1W3"
                maxLength={16}
                value={damageDice}
                onChange={(e) => setDamageDice(e.target.value)}
              />
              <select aria-label="Attribut" value={ability} onChange={(e) => setAbility(e.target.value)}>
                {abilities.map((entry) => (
                  <option key={entry.key} value={entry.key}>{entry.label}</option>
                ))}
              </select>
              <select
                aria-label="Schaden oder Entzug"
                value={damageKind}
                onChange={(e) => setDamageKind(e.target.value as Affliction['damageKind'])}
              >
                {Object.entries(DAMAGE_KIND_LABELS).map(([key, label]) => (
                  <option key={key} value={key}>{label}</option>
                ))}
              </select>
            </div>
          </div>
          <div className="activate-effect-field">
            <div className="detail-label">Rettungswurf und SG</div>
            <div className="activate-effect-value-row">
              <input
                type="number"
                min={0}
                max={100}
                aria-label="SG"
                placeholder="SG"
                value={saveDc}
                onChange={(e) => setSaveDc(e.target.value)}
              />
              <select
                aria-label="Rettungswurf"
                value={saveType}
                onChange={(e) => setSaveType(e.target.value as Affliction['saveType'])}
              >
                {Object.entries(SAVE_TYPE_LABELS).map(([key, label]) => (
                  <option key={key} value={key}>{label}</option>
                ))}
              </select>
            </div>
          </div>
          <UnitValueField label="Frequenz: ein Rettungswurf alle" field={frequency} onChange={setFrequency} />
          <UnitValueField label="Inkubation (optional)" field={incubation} onChange={setIncubation} />
          <div className="activate-effect-field">
            <div className="detail-label">Anzahl Rettungswürfe insgesamt (leer = unbegrenzt)</div>
            <div className="activate-effect-value-row">
              <input
                type="number"
                min={1}
                aria-label="Anzahl Rettungswürfe"
                value={savesTotal}
                onChange={(e) => setSavesTotal(e.target.value)}
              />
            </div>
          </div>
          <div className="activate-effect-field">
            <div className="detail-label">Erfolge in Folge zur Heilung (leer = keine Heilung durch Würfe)</div>
            <div className="activate-effect-value-row">
              <input
                type="number"
                min={1}
                aria-label="Erfolge zur Heilung"
                value={successesRequired}
                onChange={(e) => setSuccessesRequired(e.target.value)}
              />
            </div>
          </div>
        </div>
        <div className="modal-foot">
          <button type="button" className="hp-btn ghost" onClick={onCancel}>Abbrechen</button>
          <button type="button" className="hp-btn confirm" onClick={handleAdd} disabled={!valid}>Hinzufügen</button>
        </div>
      </div>
    </div>
  );
}
