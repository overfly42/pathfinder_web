import { useCallback, useEffect, useState } from 'react';
import { apiDelete, apiGet, apiPost } from '../../api/client';
import type { CharacterLanguages, LanguageSlot } from '../../types/languages';

interface LanguagesLineProps {
  characterId: string;
  /** Changes whenever the sheet is refetched, so slot counts (ranks, feats) stay current. */
  refreshKey: unknown;
}

/** "Sprachen" line in the vitals grid (roadmap slice 12): automatic and chosen languages,
 *  plus a picker for open slots (IN bonus, Sprachenkunde, Kosmopolit, ...). Hidden when the
 *  character speaks nothing and has no slots (animal companions). */
export function LanguagesLine({ characterId, refreshKey }: LanguagesLineProps) {
  const [data, setData] = useState<CharacterLanguages | null>(null);
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    apiGet<CharacterLanguages>(`/api/characters/${characterId}/languages`)
      .then(setData)
      .catch(() => setData(null));
  }, [characterId]);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  async function run(action: () => Promise<CharacterLanguages>) {
    setError(null);
    try {
      setData(await action());
    } catch {
      setError('Sprache konnte nicht gespeichert werden.');
    }
  }

  if (!data || (data.all.length === 0 && data.slots.length === 0)) return null;

  const overfilled = data.slots.some((slot) => slot.overfilled > 0) || data.orphaned.length > 0;
  const canEdit = data.slots.length > 0 || data.orphaned.length > 0;

  return (
    <div className="vital senses languages">
      <div className="k">Sprachen</div>
      <div className="v vital-senses">
        {data.all.map((language) => language.name).join(', ') || '—'}
        {data.openTotal > 0 && (
          <button type="button" className="languages-badge" onClick={() => setEditing(true)}>
            {data.openTotal} {data.openTotal === 1 ? 'Sprache' : 'Sprachen'} offen
          </button>
        )}
        {overfilled && (
          <button type="button" className="languages-badge warn" onClick={() => setEditing(true)}>
            zu viele gewählt
          </button>
        )}
        {canEdit && !editing && data.openTotal === 0 && !overfilled && (
          <button type="button" className="languages-edit" onClick={() => setEditing(true)}>ändern</button>
        )}
      </div>

      {editing && (
        <div className="languages-editor">
          {data.slots.map((slot) => (
            <SlotEditor
              key={slot.key}
              slot={slot}
              onChoose={(languageId) =>
                run(() => apiPost(`/api/characters/${characterId}/languages`, { slot: slot.key, language_id: languageId }))
              }
              onRemove={(languageId) => run(() => apiDelete(`/api/characters/${characterId}/languages/${languageId}`))}
            />
          ))}
          {data.orphaned.length > 0 && (
            <div className="languages-slot">
              <div className="languages-slot-head">Ohne Quelle (Talent o. Ä. entfernt)</div>
              <ChosenList
                languages={data.orphaned}
                onRemove={(languageId) => run(() => apiDelete(`/api/characters/${characterId}/languages/${languageId}`))}
              />
            </div>
          )}
          {data.automatic.length > 0 && (
            <p className="languages-note">
              Automatisch: {data.automatic.map((language) => language.name).join(', ')}
            </p>
          )}
          {error && <p className="languages-error">{error}</p>}
          <button type="button" className="languages-edit" onClick={() => setEditing(false)}>fertig</button>
        </div>
      )}
    </div>
  );
}

function SlotEditor({
  slot,
  onChoose,
  onRemove,
}: {
  slot: LanguageSlot;
  onChoose: (languageId: string) => Promise<void>;
  onRemove: (languageId: string) => Promise<void>;
}) {
  const [pick, setPick] = useState('');
  const status = slot.overfilled > 0 ? `${slot.overfilled} zu viel` : slot.open > 0 ? `${slot.open} offen` : 'voll';

  return (
    <div className="languages-slot">
      <div className="languages-slot-head">
        {slot.label} · {slot.chosen.length}/{slot.count} <span className="languages-status">({status})</span>
      </div>
      <ChosenList languages={slot.chosen} onRemove={onRemove} />
      {slot.open > 0 && (
        <form
          className="languages-pick"
          onSubmit={(e) => {
            e.preventDefault();
            if (!pick) return;
            void onChoose(pick).then(() => setPick(''));
          }}
        >
          <select className="text-input" value={pick} onChange={(e) => setPick(e.target.value)} aria-label={`Sprache für ${slot.label}`}>
            <option value="">Sprache wählen …</option>
            {slot.options.map((language) => (
              <option key={language.id} value={language.id}>{language.name}</option>
            ))}
          </select>
          <button type="submit" className="btn-outline" disabled={!pick}>Hinzufügen</button>
        </form>
      )}
    </div>
  );
}

function ChosenList({
  languages,
  onRemove,
}: {
  languages: { id: string; name: string }[];
  onRemove: (languageId: string) => Promise<void>;
}) {
  if (languages.length === 0) return null;
  return (
    <div className="chip-row">
      {languages.map((language) => (
        <span key={language.id} className="chip active">
          {language.name}
          <button type="button" className="languages-remove" aria-label={`${language.name} entfernen`} onClick={() => void onRemove(language.id)}>
            ×
          </button>
        </span>
      ))}
    </div>
  );
}
