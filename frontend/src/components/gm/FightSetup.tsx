import { useState } from 'react';
import { OPPONENT_STATE_LABELS } from '../../lib/opponentStates';
import type { Fighter } from '../../lib/fighters';
import type { Combatant, Encounter } from '../../types/campaign';

interface FightSetupProps {
  encounter: Encounter;
  /** Everyone not fighting yet. */
  candidates: Fighter[];
  onJoin: (combatants: Combatant[]) => void;
  /** Back to the running fight. */
  onCancel?: () => void;
}

const d20 = () => 1 + Math.floor(Math.random() * 20);

/** Who takes part, and with which initiative: to begin a fight or to join a running one. */
export function FightSetup({ encounter, candidates, onJoin, onCancel }: FightSetupProps) {
  const running = encounter.round > 0;
  const [picks, setPicks] = useState<Record<string, boolean>>({});
  const [values, setValues] = useState<Record<string, string>>({});

  // To begin with, the party and the fight's own opponents are ticked.
  const joins = (fighter: Fighter) =>
    picks[fighter.id] ??
    (!running && (!fighter.opponent || (fighter.opponent.encounterId === encounter.id && fighter.opponent.state === 'active')));
  const initiativeOf = (fighter: Fighter) => {
    const value = values[fighter.id] ?? '';
    return /^-?\d{1,2}$/.test(value) ? Number(value) : null;
  };
  const joining = candidates.filter(joins);
  const missing = joining.filter((fighter) => initiativeOf(fighter) === null).length;

  function roll(fighters: Fighter[]) {
    setValues((prev) => ({
      ...prev,
      ...Object.fromEntries(fighters.map((fighter) => [fighter.id, String(d20() + Number(fighter.entry.initiative))])),
    }));
  }

  const row = (fighter: Fighter) => (
    <div className="gm-pick static" key={fighter.id}>
      <label className="gm-pick-label">
        <input
          type="checkbox"
          checked={joins(fighter)}
          onChange={(event) => setPicks((prev) => ({ ...prev, [fighter.id]: event.target.checked }))}
        />
        <span className="gm-grow">
          <span className="gm-name">{fighter.entry.name}</span>
          <span className="gm-sub">
            {fighter.opponent &&
              `${fighter.opponent.encounterId ? OPPONENT_STATE_LABELS[fighter.opponent.state] : 'Ohne Kampf'} · `}
            INI {fighter.entry.initiative}
          </span>
        </span>
      </label>
      <input
        className="gm-field gm-initiative-field"
        type="number"
        inputMode="numeric"
        aria-label={`Initiative von ${fighter.entry.name}`}
        disabled={!joins(fighter)}
        value={values[fighter.id] ?? ''}
        onChange={(event) => setValues((prev) => ({ ...prev, [fighter.id]: event.target.value }))}
      />
    </div>
  );

  const characters = candidates.filter((fighter) => !fighter.opponent);
  const opponents = candidates.filter((fighter) => fighter.opponent);

  return (
    <section className="panel gm-narrow">
      <div className="panel-head">
        <h2>{running ? 'Weitere Teilnehmer' : encounter.name}</h2>
        <div className="gm-head-actions">
          {onCancel && <button type="button" className="hp-btn ghost gm-head-btn" onClick={onCancel}>Abbrechen</button>}
          <button
            type="button"
            className="hp-btn confirm gm-head-btn"
            disabled={joining.length === 0 || missing > 0}
            onClick={() => onJoin(joining.map((fighter) => ({ id: fighter.id, initiative: initiativeOf(fighter)! })))}
          >
            {running ? 'Dazunehmen' : 'Kampf beginnen'}
          </button>
        </div>
      </div>
      <div className="gm-setup-tools">
        <button type="button" className="hp-btn ghost gm-head-btn" onClick={() => roll(joining.filter((fighter) => fighter.opponent))}>
          Gegner würfeln
        </button>
        <button type="button" className="hp-btn ghost gm-head-btn" onClick={() => roll(joining)}>Alle würfeln</button>
        <span className="gm-hint" role="status">
          {joining.length === 0 ? 'Niemand ausgewählt' : missing ? `Initiative fehlt noch bei ${missing}` : 'Alle Werte eingetragen'}
        </span>
      </div>
      <div className="panel-body">
        {characters.length > 0 && <h3 className="gm-name">Charaktere</h3>}
        {characters.map(row)}
        {opponents.length > 0 && <h3 className="gm-name gm-setup-group">Gegner und NSC</h3>}
        {opponents.map(row)}
        {candidates.length === 0 && <p className="gm-empty">Alle aus der Kampagne kämpfen schon mit.</p>}
        {!running && opponents.length === 0 && (
          <p className="gm-hint">Dieser Kampf hat noch keine Gegner. Du kannst sie in der Übersicht hinzufügen.</p>
        )}
      </div>
    </section>
  );
}
