import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { apiGet, apiPatch } from '../../api/client';
import { useAppState } from '../../state/AppStateContext';
import type { OpponentChoice } from '../../types/campaign';
import { GmDialog } from './GmDialog';

interface OpponentsDialogProps {
  onClose: () => void;
}

/** Every NPC and monster, to open its sheet or hand an NPC to a player. */
export function OpponentsDialog({ onClose }: OpponentsDialogProps) {
  const { users } = useAppState();
  const [choices, setChoices] = useState<OpponentChoice[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [assigningId, setAssigningId] = useState<string | null>(null);

  const load = useCallback(() => apiGet<OpponentChoice[]>('/api/campaigns/opponent-choices').then(setChoices), []);
  useEffect(() => {
    load().catch((err: Error) => setError(err.message));
  }, [load]);

  async function makePlayerCharacter(characterId: string, userId: string) {
    setError(null);
    try {
      await apiPatch(`/api/characters/${characterId}/role`, { role: 'player', user_id: userId });
      setAssigningId(null);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  const needle = query.trim().toLowerCase();
  const matches = (choices ?? []).filter((choice) =>
    [choice.name, choice.race, choice.classLabel].join(' ').toLowerCase().includes(needle),
  );

  return (
    <GmDialog
      title="NSC und Monster"
      onClose={onClose}
      footer={<Link className="hp-btn confirm gm-head-btn" to="/create?npc=1">+ NSC</Link>}
    >
      <input
        className="gm-field"
        placeholder="Name, Volk oder Klasse"
        aria-label="NSC und Monster suchen"
        autoComplete="off"
        autoFocus
        value={query}
        onChange={(event) => setQuery(event.target.value)}
      />
      {error && <p role="alert">{error}</p>}
      {!choices && !error && <p>Lade NSC und Monster …</p>}
      {choices && matches.length === 0 && <p>Nichts gefunden.</p>}
      {matches.map((choice) => (
        <div className="gm-pick off" key={choice.id}>
          <a className="gm-grow gm-sheet-link" href={`/?character=${choice.id}`} target="_blank" rel="noreferrer">
            <span className="gm-name">{choice.name}</span>
            <span className="gm-sub">
              {choice.race} · {choice.classLabel} · {choice.role === 'monster' ? 'Monster' : 'NSC'}
            </span>
          </a>
          {choice.role === 'npc' &&
            (assigningId === choice.id ? (
              <select
                className="gm-field gm-user-select"
                aria-label={`Nutzer für ${choice.name}`}
                autoFocus
                defaultValue=""
                onChange={(event) => makePlayerCharacter(choice.id, event.target.value)}
              >
                <option value="" disabled>Wer spielt ihn?</option>
                {users.map((user) => (
                  <option value={user.id} key={user.id}>{user.name}</option>
                ))}
              </select>
            ) : (
              <button type="button" className="hp-btn ghost" onClick={() => setAssigningId(choice.id)}>Zum SC machen</button>
            ))}
        </div>
      ))}
    </GmDialog>
  );
}
