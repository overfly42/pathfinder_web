import { useCallback, useEffect, useState } from 'react';
import { apiGet, apiPut } from '../../api/client';
import type { StatBlock, StatBlockValue } from '../../types/statBlock';
import './StatBlockSection.css';

interface StatBlockSectionProps {
  characterId: string;
  /** Called after a correction changed the sheet. */
  onChanged: () => void;
}

/** An imported monster's stat block: what the sheet has no place for, where the calculated
 *  values differ from the book, and the text as printed. */
export function StatBlockSection({ characterId, onChanged }: StatBlockSectionProps) {
  const [block, setBlock] = useState<StatBlock | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(
    () => apiGet<StatBlock>(`/api/characters/${characterId}/stat-block`).then(setBlock),
    [characterId],
  );
  useEffect(() => {
    load().catch((err: Error) => setError(err.message));
  }, [load]);

  async function correct(row: StatBlockValue, value: number) {
    setError(null);
    try {
      await apiPut(`/api/characters/${characterId}/stat-block/corrections`, { key: row.key, value });
      await load();
      onChanged();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  const rows = block?.values.filter((row) => row.calculated !== row.value || row.correction !== 0) ?? [];

  return (
    <section className="stat-block">
      {error && <p role="alert">{error}</p>}
      {block && (
        <>
          <div className="section-label">
            Spielwerteblock · HG {block.challengeRating} · {block.experience} EP
          </div>
          <p><strong>Abweichungen vom Buch</strong></p>
          {rows.length === 0 && <p>Alle {block.values.length} gedruckten Werte stimmen.</p>}
          {rows.map((row) => (
            <div className="stat-block-row" key={row.key}>
              <span className="stat-block-name">{row.label}</span>
              <span>
                Buch {row.value}, Bogen {row.calculated ?? '– (Waffe nicht angelegt)'}
                {row.correction !== 0 && ` (Korrektur ${row.correction > 0 ? '+' : ''}${row.correction})`}
              </span>
              {row.correctable && row.calculated !== row.value && (
                <button
                  type="button"
                  className="hp-btn confirm"
                  onClick={() => correct(row, row.correction + Number(row.value) - Number(row.calculated))}
                >
                  Buchwert übernehmen
                </button>
              )}
              {row.correction !== 0 && (
                <button type="button" className="hp-btn ghost" onClick={() => correct(row, 0)}>Zurücksetzen</button>
              )}
            </div>
          ))}

          {block.specialAbilities.length > 0 && <div className="section-label">Besondere Fähigkeiten</div>}
          {block.specialAbilities.map((ability) => (
            <p key={ability.name}><strong>{ability.name}</strong> {ability.text}</p>
          ))}

          <div className="section-label">Lebensweise</div>
          {block.environment && <p><strong>Umgebung</strong> {block.environment}</p>}
          {block.organization && <p><strong>Organisation</strong> {block.organization}</p>}
          {block.treasure && <p><strong>Schätze</strong> {block.treasure}</p>}

          <details className="stat-block-text">
            <summary>Originaltext</summary>
            <p>{block.text}</p>
            <p>
              Quelle: {block.prdUrl ? <a href={block.prdUrl} target="_blank" rel="noreferrer">{block.source}</a> : block.source}
            </p>
          </details>
        </>
      )}
    </section>
  );
}
