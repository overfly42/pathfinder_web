import { useEffect, useState } from 'react';
import { apiGet } from '../../api/client';
import { effectDurationLabel } from '../../lib/effectDuration';
import type { Fighter } from '../../lib/fighters';
import type { Opponent, OpponentState } from '../../types/campaign';
import type { ConditionCatalogEntry } from '../../types/character';
import type { StatBlock } from '../../types/statBlock';
import { CompanionDetails, EntryDetails } from './EntryDetails';
import { HpButton } from './EntryParts';
import { StateSelect } from './StateSelect';

function OpponentValues({ opponent }: { opponent: Opponent }) {
  const [block, setBlock] = useState<StatBlock | null>(null);
  const { characterId, role } = opponent;
  useEffect(() => {
    setBlock(null);
    if (role !== 'monster') return;
    let cancelled = false;
    apiGet<StatBlock>(`/api/characters/${characterId}/stat-block`)
      .then((data) => !cancelled && setBlock(data))
      // The calculated values above stay usable without the printed text.
      .catch((err: Error) => console.error('Failed to load the stat block', err));
    return () => {
      cancelled = true;
    };
  }, [characterId, role]);

  return (
    <>
      <h3>Angriffe</h3>
      {opponent.weaponAttacks.length === 0 && <p className="gm-hint">Keine angelegte Waffe.</p>}
      {opponent.weaponAttacks.map((weapon) => (
        <p key={weapon.key}>
          <b>{weapon.name}</b> {weapon.attackBonus} ({weapon.damage})
          {weapon.note && <span className="gm-hint"> {weapon.note}</span>}
        </p>
      ))}
      <p className="gm-hint">Bewegungsrate {opponent.speed}</p>
      {block && (
        <>
          {block.specialAbilities.length > 0 && <h3>Besondere Fähigkeiten</h3>}
          {block.specialAbilities.map((ability) => (
            <p key={ability.name}><b>{ability.name}</b> {ability.text}</p>
          ))}
          <h3>Spielwerteblock aus dem Buch</h3>
          <p className="gm-printed">{block.text}</p>
        </>
      )}
    </>
  );
}

interface FighterDetailProps {
  fighter: Fighter;
  /** Poisons and diseases need more than a duration: they are added on the sheet. */
  conditions: ConditionCatalogEntry[];
  /** Opened by a tap: on a narrow screen the details lie over the list. */
  open: boolean;
  onClose: () => void;
  onEditHp: () => void;
  onState: (state: OpponentState) => void;
  onAddCondition: (conditionId: string, rounds: number | null) => void;
  onRemoveEffect: (effectId: string) => void;
  /** Act earlier or later; `null` where there is no one to change places with. */
  onMove: Record<'up' | 'down', (() => void) | null>;
  onRemove: () => void;
}

export function FighterDetail({
  fighter,
  conditions,
  open,
  onClose,
  onEditHp,
  onState,
  onAddCondition,
  onRemoveEffect,
  onMove,
  onRemove,
}: FighterDetailProps) {
  const { entry, opponent } = fighter;
  const [conditionId, setConditionId] = useState('');
  const [rounds, setRounds] = useState('');
  const validRounds = rounds === '' || /^[1-9]\d{0,3}$/.test(rounds);

  return (
    <aside className={`panel gm-detail${open ? ' open' : ''}`} aria-label={`Details zu ${entry.name}`}>
      <div className="panel-head">
        <div className="gm-grow">
          <h2>{entry.name}</h2>
          <span className="gm-sub">{entry.race} · {fighter.entry.classLabel}</span>
        </div>
        <HpButton entry={entry} onClick={onEditHp} />
        <button type="button" className="gm-icon-btn gm-detail-close" aria-label="Details schließen" onClick={onClose}>✕</button>
      </div>
      <div className="panel-body">
        <div className="gm-detail-actions">
          {opponent && <StateSelect state={opponent.state} label={`Zustand von ${entry.name}`} onChange={onState} />}
          <button type="button" className="hp-btn ghost" disabled={!onMove.up} onClick={() => onMove.up?.()}>▲ Früher</button>
          <button type="button" className="hp-btn ghost" disabled={!onMove.down} onClick={() => onMove.down?.()}>▼ Später</button>
          <button type="button" className="hp-btn ghost" onClick={onRemove}>Aus dem Kampf</button>
          <a
            className="hp-btn ghost gm-head-btn"
            href={opponent ? `/occurrence/${opponent.id}` : `/?character=${entry.id}`}
            target="_blank"
            rel="noreferrer"
          >
            Bogen
          </a>
        </div>
        <EntryDetails entry={opponent ? { ...entry, activeEffects: [] } : entry} />
        {opponent ? (
          <>
            <h3>Zustände</h3>
            {!entry.activeEffects?.length && <p className="gm-hint">Keine Zustände</p>}
            {entry.activeEffects?.map((effect) => (
              <div className="gm-line" key={effect.id}>
                <span className="gm-grow">{effect.name} · {effectDurationLabel(effect)}</span>
                {effect.removable && (
                  <button type="button" className="gm-icon-btn" aria-label={`${effect.name} entfernen`} onClick={() => onRemoveEffect(effect.id)}>
                    ✕
                  </button>
                )}
              </div>
            ))}
            <form
              className="gm-condition-form"
              onSubmit={(event) => {
                event.preventDefault();
                if (!conditionId || !validRounds) return;
                onAddCondition(conditionId, rounds ? Number(rounds) : null);
                setConditionId('');
                setRounds('');
              }}
            >
              <select className="gm-state gm-grow" aria-label="Neuer Zustand" value={conditionId} onChange={(event) => setConditionId(event.target.value)}>
                <option value="">Zustand wählen …</option>
                {conditions.map((condition) => (
                  <option value={condition.id} key={condition.id}>{condition.name}</option>
                ))}
              </select>
              <input
                className="gm-field gm-rounds-field"
                type="number"
                min={1}
                inputMode="numeric"
                placeholder="Runden"
                aria-label="Dauer in Runden, leer = ohne Ende"
                value={rounds}
                onChange={(event) => setRounds(event.target.value)}
              />
              <button type="submit" className="hp-btn confirm" disabled={!conditionId || !validRounds}>Hinzufügen</button>
            </form>
            <OpponentValues opponent={opponent} />
          </>
        ) : (
          <CompanionDetails companions={fighter.entry.companions} />
        )}
      </div>
    </aside>
  );
}
