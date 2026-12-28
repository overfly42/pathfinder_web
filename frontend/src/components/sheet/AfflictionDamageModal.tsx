import { useState } from 'react';
import type { ActiveEffect } from '../../types/character';
import { DAMAGE_KIND_LABELS } from '../../lib/affliction';

interface AfflictionDamageModalProps {
  effect: ActiveEffect;
  onCancel: () => void;
  onConfirm: (amount: number) => void;
}

/** Asks for the rolled ability damage after a failed save (the app never rolls dice itself). */
export function AfflictionDamageModal({ effect, onCancel, onConfirm }: AfflictionDamageModalProps) {
  const [amount, setAmount] = useState('');
  const { affliction } = effect;
  if (!affliction) return null;
  const parsed = parseInt(amount, 10);
  const valid = Number.isFinite(parsed) && parsed >= 0 && parsed <= 100;

  return (
    <div
      className="modal-overlay open"
      onClick={(e) => {
        if (e.target === e.currentTarget) onCancel();
      }}
    >
      <div className="modal-dialog" onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h2>{effect.name}: Fehlschlag</h2>
          <button type="button" className="modal-close" onClick={onCancel}>✕</button>
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (valid) onConfirm(parsed);
          }}
        >
          <div className="modal-body">
            <div className="activate-effect-field">
              <div className="detail-label">
                {affliction.damageDice} {affliction.ability}-{DAMAGE_KIND_LABELS[affliction.damageKind]} würfeln, Ergebnis:
              </div>
              <div className="activate-effect-value-row">
                <input
                  type="number"
                  min={0}
                  max={100}
                  autoFocus
                  aria-label="Würfelergebnis"
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                />
              </div>
            </div>
          </div>
          <div className="modal-foot">
            <button type="button" className="hp-btn ghost" onClick={onCancel}>Abbrechen</button>
            <button type="submit" className="hp-btn confirm" disabled={!valid}>Eintragen</button>
          </div>
        </form>
      </div>
    </div>
  );
}
