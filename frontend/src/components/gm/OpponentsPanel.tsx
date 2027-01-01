import { useState } from 'react';
import { Link } from 'react-router-dom';
import { OPPONENT_STATE_LABELS } from '../../lib/opponentStates';
import type { CampaignOverview, Encounter, Opponent, OpponentState } from '../../types/campaign';
import { EffectChips, HpButton } from './EntryParts';
import { StateSelect } from './StateSelect';

export type OpponentFilter = 'all' | OpponentState;

const FILTERS: [OpponentFilter, string][] = [
  ['all', 'Alle'],
  ...(Object.entries(OPPONENT_STATE_LABELS) as [OpponentState, string][]),
];

interface OpponentsPanelProps {
  overview: CampaignOverview;
  filter: OpponentFilter;
  onFilterChange: (filter: OpponentFilter) => void;
  onAddOpponents: (encounterId: string | null) => void;
  onAddEncounter: () => void;
  onRenameEncounter: (encounter: Encounter) => void;
  onDeleteEncounter: (encounter: Encounter) => void;
  onEncounterState: (encounter: Encounter, state: OpponentState) => void;
  onOpponentState: (opponent: Opponent, state: OpponentState) => void;
  onAssign: (opponentIds: string[], encounterId: string | null) => void;
  onEditHp: (opponent: Opponent) => void;
  onRemove: (opponent: Opponent) => void;
}

/** A campaign's NPCs and monsters, grouped by the fights they are prepared for. */
export function OpponentsPanel({
  overview,
  filter,
  onFilterChange,
  onAddOpponents,
  onAddEncounter,
  onRenameEncounter,
  onDeleteEncounter,
  onEncounterState,
  onOpponentState,
  onAssign,
  onEditHp,
  onRemove,
}: OpponentsPanelProps) {
  const { opponents, encounters } = overview;
  const [picked, setPicked] = useState<string[]>([]);
  const [target, setTarget] = useState('');

  const shown = opponents.filter((opponent) => filter === 'all' || opponent.state === filter);
  const inEncounter = (id: string | null) => shown.filter((opponent) => opponent.encounterId === id);
  const shownEncounters = encounters.filter(
    (encounter) => filter === 'all' || encounter.state === filter || inEncounter(encounter.id).length > 0,
  );
  const loose = inEncounter(null);
  // Only what is on screen: another filter or device may have taken a ticked one away.
  const pickedShown = shown.filter((opponent) => picked.includes(opponent.id)).map((opponent) => opponent.id);
  const targets = encounters.filter((encounter) => encounter.state !== 'done');
  const currentTarget = targets.some((encounter) => encounter.id === target) ? target : '';

  const row = (opponent: Opponent) => (
    <div className={`gm-opponent ${opponent.state}`} id={`gm-opponent-${opponent.id}`} key={opponent.id}>
      <input
        type="checkbox"
        aria-label={`${opponent.name} auswählen`}
        checked={picked.includes(opponent.id)}
        onChange={(event) =>
          setPicked((prev) => (event.target.checked ? [...prev, opponent.id] : prev.filter((id) => id !== opponent.id)))
        }
      />
      <div className="gm-grow">
        <Link className="gm-sheet-link" to={`/occurrence/${opponent.id}`}>
          <span className="gm-name">{opponent.name}</span>
          <span className="gm-sub">
            {opponent.race} · {opponent.classLabel} · RK&nbsp;{opponent.armorClass} · INI&nbsp;{opponent.initiative}
          </span>
        </Link>
        <EffectChips entry={opponent} />
      </div>
      <div className="gm-opponent-actions">
        <HpButton entry={opponent} onClick={() => onEditHp(opponent)} />
        <StateSelect
          state={opponent.state}
          label={`Zustand von ${opponent.name}`}
          onChange={(state) => onOpponentState(opponent, state)}
        />
        <button type="button" className="gm-icon-btn" aria-label={`${opponent.name} entfernen`} onClick={() => onRemove(opponent)}>
          ✕
        </button>
      </div>
    </div>
  );

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Gegner und NSC</h2>
        <div className="gm-head-actions">
          <button type="button" className="hp-btn confirm gm-head-btn" onClick={onAddEncounter}>+ Kampf</button>
          <button type="button" className="hp-btn confirm gm-head-btn" onClick={() => onAddOpponents(null)}>+ Gegner</button>
        </div>
      </div>
      <div className="panel-body">
        {opponents.length === 0 && encounters.length === 0 ? (
          <p className="gm-empty">Bereite Monster und NSC vor, auf die die Gruppe treffen kann.</p>
        ) : (
          <div className="gm-tabs">
            {FILTERS.map(([value, label]) => (
              <button
                type="button"
                className={`gm-tab${filter === value ? ' active' : ''}`}
                aria-pressed={filter === value}
                key={value}
                onClick={() => onFilterChange(value)}
              >
                {label} <span>{opponents.filter((opponent) => value === 'all' || opponent.state === value).length}</span>
              </button>
            ))}
          </div>
        )}
        {shownEncounters.map((encounter) => {
          const own = inEncounter(encounter.id);
          const total = opponents.filter((opponent) => opponent.encounterId === encounter.id).length;
          return (
            <section className={`gm-encounter ${encounter.state}`} id={`gm-encounter-${encounter.id}`} key={encounter.id}>
              <div className="gm-encounter-head">
                <div className="gm-grow">
                  <h3 className="gm-name">{encounter.name}</h3>
                  <span className="gm-sub">{total} Gegner</span>
                </div>
                <div className="gm-opponent-actions">
                  <button
                    type="button"
                    className="gm-icon-btn"
                    aria-label={`Gegner zu ${encounter.name} hinzufügen`}
                    onClick={() => onAddOpponents(encounter.id)}
                  >
                    +
                  </button>
                  <button
                    type="button"
                    className="gm-icon-btn"
                    aria-label={`${encounter.name} umbenennen`}
                    onClick={() => onRenameEncounter(encounter)}
                  >
                    ✎
                  </button>
                  <StateSelect
                    state={encounter.state}
                    label={`Zustand des Kampfes ${encounter.name}`}
                    onChange={(state) => onEncounterState(encounter, state)}
                  />
                  <button
                    type="button"
                    className="gm-icon-btn"
                    aria-label={`${encounter.name} löschen`}
                    onClick={() => onDeleteEncounter(encounter)}
                  >
                    ✕
                  </button>
                </div>
              </div>
              {own.map(row)}
              {total === 0 && <p className="gm-hint">Noch keine Gegner in diesem Kampf.</p>}
            </section>
          );
        })}
        {loose.length > 0 && encounters.length > 0 && <h3 className="gm-name">Ohne Kampf</h3>}
        {loose.map(row)}
        {opponents.length + encounters.length > 0 && shownEncounters.length + loose.length === 0 && (
          <p className="gm-empty">Nichts mit diesem Zustand.</p>
        )}
      </div>
      {pickedShown.length > 0 && (
        <div className="gm-assign">
          <span>{pickedShown.length} ausgewählt</span>
          <select className="gm-state gm-grow" aria-label="Kampf wählen" value={currentTarget} onChange={(event) => setTarget(event.target.value)}>
            <option value="">Ohne Kampf</option>
            {targets.map((encounter) => (
              <option value={encounter.id} key={encounter.id}>{encounter.name}</option>
            ))}
          </select>
          <button
            type="button"
            className="hp-btn confirm gm-head-btn"
            onClick={() => {
              onAssign(pickedShown, currentTarget || null);
              setPicked([]);
            }}
          >
            Zuordnen
          </button>
        </div>
      )}
    </section>
  );
}
