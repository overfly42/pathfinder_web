import { useState } from 'react';
import type { AbilityScore } from '../../types/character';

export interface AbilityDamageTotals {
  damage: number;
  drain: number;
}

interface AbilityDamageModalProps {
  ability: AbilityScore;
  onCancel: () => void;
  onSave: (totals: AbilityDamageTotals) => void;
}

/** Corrects one ability's damage and drain totals by hand, e.g. after a healing spell. */
export function AbilityDamageModal({ ability, onCancel, onSave }: AbilityDamageModalProps) {
  const [damage, setDamage] = useState(String(ability.damageByKind?.damage ?? 0));
  const [drain, setDrain] = useState(String(ability.damageByKind?.drain ?? 0));
  const totals = { damage: Number(damage || 0), drain: Number(drain || 0) };
  const valid = Object.values(totals).every((value) => Number.isInteger(value) && value >= 0 && value <= 100);

  return (
    <div
      className="modal-overlay open"
      onClick={(e) => {
        if (e.target === e.currentTarget) onCancel();
      }}
    >
      <div className="modal-dialog" onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h2>{ability.label}: Schaden und Entzug</h2>
          <button type="button" className="modal-close" onClick={onCancel}>✕</button>
        </div>
        <div className="modal-body">
          <div className="activate-effect-field">
            <div className="detail-label">Attributsschaden (heilt 1 pro Tag)</div>
            <div className="activate-effect-value-row">
              <input type="number" min={0} max={100} aria-label="Attributsschaden" value={damage} onChange={(e) => setDamage(e.target.value)} />
            </div>
          </div>
          <div className="activate-effect-field">
            <div className="detail-label">Attributsentzug (heilt nicht von selbst)</div>
            <div className="activate-effect-value-row">
              <input type="number" min={0} max={100} aria-label="Attributsentzug" value={drain} onChange={(e) => setDrain(e.target.value)} />
            </div>
          </div>
        </div>
        <div className="modal-foot">
          <button type="button" className="hp-btn ghost" onClick={onCancel}>Abbrechen</button>
          <button type="button" className="hp-btn confirm" onClick={() => onSave(totals)} disabled={!valid}>Speichern</button>
        </div>
      </div>
    </div>
  );
}
