import { useCallback, useEffect, useState } from 'react';
import { apiGet, apiPatch } from '../../api/client';
import type { CharacterChoice } from '../../types/campaign';
import { GmDialog } from './GmDialog';

interface AddCharactersDialogProps {
  campaignId: string;
  onAdd: (characterIds: string[]) => void;
  onClose: () => void;
}

export function AddCharactersDialog({ campaignId, onAdd, onClose }: AddCharactersDialogProps) {
  const [choices, setChoices] = useState<CharacterChoice[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState<string[]>([]);
  const [confirmingId, setConfirmingId] = useState<string | null>(null);

  const load = useCallback(() => apiGet<CharacterChoice[]>('/api/campaigns/character-choices').then(setChoices), []);
  useEffect(() => {
    load().catch((err: Error) => setError(`Charaktere konnten nicht geladen werden: ${err.message}`));
  }, [load]);

  async function makeNpc(characterId: string) {
    setError(null);
    try {
      await apiPatch(`/api/characters/${characterId}/role`, { role: 'npc' });
      setSelected((prev) => prev.filter((id) => id !== characterId));
      setConfirmingId(null);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  const needle = query.trim().toLowerCase();
  const matches = (choices ?? []).filter((choice) =>
    [choice.name, choice.race, choice.classLabel, choice.userName].join(' ').toLowerCase().includes(needle),
  );

  function toggle(id: string) {
    setSelected((prev) => (prev.includes(id) ? prev.filter((other) => other !== id) : [...prev, id]));
  }

  function note(choice: CharacterChoice): string | null {
    if (!choice.campaign) return null;
    return choice.campaign.id === campaignId ? 'Bereits dabei' : `Spielt gerade in „${choice.campaign.name}“`;
  }

  return (
    <GmDialog
      title="Charaktere auswählen"
      onClose={onClose}
      onSubmit={() => selected.length > 0 && onAdd(selected)}
      footer={
        <button type="submit" className="hp-btn confirm" disabled={selected.length === 0}>
          {selected.length > 0 ? `${selected.length} hinzufügen` : 'Hinzufügen'}
        </button>
      }
    >
      <input
        className="gm-field"
        placeholder="Name, Volk, Klasse oder Nutzer"
        aria-label="Charaktere suchen"
        autoComplete="off"
        autoFocus
        value={query}
        onChange={(event) => setQuery(event.target.value)}
      />
      {error && <p role="alert">{error}</p>}
      {!choices && !error && <p>Lade Charaktere …</p>}
      {choices && matches.length === 0 && <p>Kein Charakter gefunden.</p>}
      {matches.map((choice) => (
        <div className={`gm-pick${choice.campaign ? ' off' : ''}`} key={choice.id}>
          <label className="gm-pick-label">
            <input
              type="checkbox"
              disabled={choice.campaign !== null}
              checked={selected.includes(choice.id) || choice.campaign?.id === campaignId}
              onChange={() => toggle(choice.id)}
            />
            <span className="gm-grow">
              <span className="gm-name">{choice.name}</span>
              <span className="gm-sub">{choice.race} · {choice.classLabel} · {choice.userName}</span>
            </span>
          </label>
          {choice.campaign && <span className="gm-hint">{note(choice)}</span>}
          {!choice.campaign &&
            (confirmingId === choice.id ? (
              <button type="button" className="hp-btn dmg" onClick={() => makeNpc(choice.id)}>
                {choice.userName} den Charakter entziehen
              </button>
            ) : (
              <button type="button" className="hp-btn ghost" onClick={() => setConfirmingId(choice.id)}>Zum NSC machen</button>
            ))}
        </div>
      ))}
    </GmDialog>
  );
}
