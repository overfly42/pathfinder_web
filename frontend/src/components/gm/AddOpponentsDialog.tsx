import { useEffect, useState } from 'react';
import { apiGet } from '../../api/client';
import type { Encounter, OpponentChoice } from '../../types/campaign';
import { GmDialog } from './GmDialog';

export interface NewOpponents {
  encounter_id: string | null;
  opponents: { character_id: string; count: number }[];
}

interface AddOpponentsDialogProps {
  encounters: Encounter[];
  /** The fight to start with; `null` = none. */
  encounterId: string | null;
  onAdd: (added: NewOpponents) => void;
  onClose: () => void;
}

const ROLES = [['all', 'Alle'], ['monster', 'Monster'], ['npc', 'NSC']] as const;
/** Same limit as the backend's `OpponentSelection.count`. */
const MAX_COUNT = 20;

export function AddOpponentsDialog({ encounters, encounterId, onAdd, onClose }: AddOpponentsDialogProps) {
  const [choices, setChoices] = useState<OpponentChoice[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [role, setRole] = useState<(typeof ROLES)[number][0]>('all');
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [target, setTarget] = useState(encounterId ?? '');

  useEffect(() => {
    apiGet<OpponentChoice[]>('/api/campaigns/opponent-choices')
      .then(setChoices)
      .catch((err: Error) => setError(`Gegner konnten nicht geladen werden: ${err.message}`));
  }, []);

  const needle = query.trim().toLowerCase();
  const matches = (choices ?? []).filter(
    (choice) =>
      (role === 'all' || choice.role === role) &&
      [choice.name, choice.race, choice.classLabel].join(' ').toLowerCase().includes(needle),
  );
  const total = Object.values(counts).reduce((sum, count) => sum + count, 0);

  function submit() {
    if (!total) return;
    onAdd({
      encounter_id: target || null,
      opponents: Object.entries(counts)
        .filter(([, count]) => count > 0)
        .map(([character_id, count]) => ({ character_id, count })),
    });
  }

  return (
    <GmDialog
      title="Gegner auswählen"
      onClose={onClose}
      onSubmit={submit}
      footer={
        <>
          <select className="gm-state gm-grow" aria-label="Kampf" value={target} onChange={(event) => setTarget(event.target.value)}>
            <option value="">Ohne Kampf</option>
            {encounters
              .filter((encounter) => encounter.state !== 'done' || encounter.id === encounterId)
              .map((encounter) => (
                <option value={encounter.id} key={encounter.id}>{encounter.name}</option>
              ))}
          </select>
          <button type="submit" className="hp-btn confirm" disabled={!total}>
            {total ? `${total} hinzufügen` : 'Hinzufügen'}
          </button>
        </>
      }
    >
      <input
        className="gm-field"
        placeholder="Name, Volk oder Klasse"
        aria-label="Gegner suchen"
        autoComplete="off"
        autoFocus
        value={query}
        onChange={(event) => setQuery(event.target.value)}
      />
      <div className="gm-tabs">
        {ROLES.map(([value, label]) => (
          <button
            type="button"
            className={`gm-tab${role === value ? ' active' : ''}`}
            aria-pressed={role === value}
            key={value}
            onClick={() => setRole(value)}
          >
            {label}
          </button>
        ))}
      </div>
      {error && <p role="alert">{error}</p>}
      {!choices && !error && <p>Lade Gegner …</p>}
      {choices && matches.length === 0 && <p>Kein Gegner gefunden.</p>}
      {matches.map((choice) => {
        const count = counts[choice.id] ?? 0;
        const change = (next: number) => setCounts((prev) => ({ ...prev, [choice.id]: next }));
        return (
          <div className="gm-pick off" key={choice.id}>
            <span className="gm-grow">
              <span className="gm-name">{choice.name}</span>
              <span className="gm-sub">
                {choice.race} · {choice.classLabel} · {choice.role === 'monster' ? 'Monster' : 'NSC'}
              </span>
            </span>
            <span className="gm-count">
              <button type="button" aria-label={`Weniger ${choice.name}`} disabled={count === 0} onClick={() => change(count - 1)}>−</button>
              <output>{count}</output>
              <button type="button" aria-label={`Mehr ${choice.name}`} disabled={count === MAX_COUNT} onClick={() => change(count + 1)}>+</button>
            </span>
          </div>
        );
      })}
    </GmDialog>
  );
}
