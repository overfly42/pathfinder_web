import { useState } from 'react';
import type { OverviewEntry } from '../../types/campaign';
import { GmDialog } from './GmDialog';

interface HpDialogProps {
  character: Pick<OverviewEntry, 'name' | 'hp'>;
  onApply: (change: { delta: number } | { temporary_hit_points: number }) => void;
  onClose: () => void;
}

export function HpDialog({ character, onApply, onClose }: HpDialogProps) {
  const [value, setValue] = useState('');
  const amount = /^\d+$/.test(value) ? Number(value) : null;
  const { hp } = character;

  return (
    <GmDialog
      title={character.name}
      onClose={onClose}
      footer={
        <>
          <button
            type="button"
            className="hp-btn ghost"
            disabled={amount === null}
            onClick={() => amount !== null && onApply({ temporary_hit_points: amount })}
          >
            Temporär
          </button>
          <button type="button" className="hp-btn heal" disabled={!amount} onClick={() => amount && onApply({ delta: amount })}>
            Heilen
          </button>
          <button type="button" className="hp-btn dmg" disabled={!amount} onClick={() => amount && onApply({ delta: -amount })}>
            Schaden
          </button>
        </>
      }
    >
      <p>
        Trefferpunkte: <b>{hp.current} / {hp.max}</b>
        {hp.temporary > 0 && `, dazu ${hp.temporary} temporäre`}
      </p>
      <input
        className="gm-field"
        type="number"
        min={0}
        inputMode="numeric"
        placeholder="Betrag"
        aria-label="Betrag"
        autoFocus
        value={value}
        onChange={(event) => setValue(event.target.value)}
      />
    </GmDialog>
  );
}
