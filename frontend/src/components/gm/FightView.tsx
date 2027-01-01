import { useEffect, useMemo, useState } from 'react';
import { apiDelete, apiPost, apiPut } from '../../api/client';
import { useConditionsCatalog } from '../../hooks/useConditionsCatalog';
import { fightersOf, type Fighter } from '../../lib/fighters';
import type { CampaignOverview, Combatant, Encounter, Opponent, OpponentState } from '../../types/campaign';
import { EffectChips, HpButton } from './EntryParts';
import { FighterDetail } from './FighterDetail';
import { FightSetup } from './FightSetup';

interface FightViewProps {
  overview: CampaignOverview;
  /** Runs a change; a failure is shown on the page. */
  run: (change: () => Promise<void>) => Promise<void>;
  /** Reloads the overview. */
  onChanged: () => void;
  /** Shows a changed encounter at once. */
  onEncounter: (encounter: Encounter) => void;
  onAddEncounter: () => void;
  onEncounterState: (encounter: Encounter, state: OpponentState) => void;
  onOpponentState: (opponent: Opponent, state: OpponentState) => void;
  onEditHp: (fighter: Fighter) => void;
}

/** The fight mode: choose a prepared fight, enter initiatives, then turns and rounds. */
export function FightView(props: FightViewProps) {
  const { overview, run, onChanged, onEncounter, onAddEncounter, onEncounterState } = props;
  const [joining, setJoining] = useState(false);
  const fighters = useMemo(() => fightersOf(overview), [overview]);
  const active = overview.encounters.find((encounter) => encounter.state === 'active');

  if (!active) {
    const prepared = overview.encounters.filter((encounter) => encounter.state === 'prepared');
    return (
      <section className="panel gm-narrow">
        <div className="panel-head">
          <h2>Kampf wählen</h2>
          <button type="button" className="hp-btn confirm gm-head-btn" onClick={onAddEncounter}>+ Kampf</button>
        </div>
        <div className="panel-body">
          {prepared.length === 0 && (
            <p className="gm-empty">Kein Kampf vorbereitet. Lege einen an und wähle die Gegner dafür aus.</p>
          )}
          {prepared.map((encounter) => (
            <div className="gm-pick static" key={encounter.id}>
              <span className="gm-grow">
                <span className="gm-name">{encounter.name}</span>
                <span className="gm-sub">
                  {overview.opponents
                    .filter((opponent) => opponent.encounterId === encounter.id)
                    .map((opponent) => opponent.name)
                    .join(', ') || 'Noch keine Gegner'}
                </span>
              </span>
              <button type="button" className="hp-btn confirm" onClick={() => onEncounterState(encounter, 'active')}>Aktiv setzen</button>
            </div>
          ))}
        </div>
      </section>
    );
  }

  const fighting = new Set(active.combatants.map((combatant) => combatant.id));
  if (active.round === 0 || joining) {
    // Opponents of other fights and those already done stay out.
    const candidates = fighters.filter(
      ({ id, opponent }) =>
        !fighting.has(id) &&
        (!opponent || (opponent.state !== 'done' && (!opponent.encounterId || opponent.encounterId === active.id))),
    );
    const join = (combatants: Combatant[]) =>
      run(async () => {
        onEncounter(await apiPost<Encounter>(`/api/campaigns/${overview.id}/encounters/${active.id}/combatants`, { combatants }));
        setJoining(false);
        onChanged();
      });
    return (
      <FightSetup
        key={active.id}
        encounter={active}
        candidates={candidates}
        onJoin={join}
        onCancel={active.round > 0 ? () => setJoining(false) : undefined}
      />
    );
  }
  return <RunningFight key={active.id} {...props} encounter={active} fighters={fighters} onJoin={() => setJoining(true)} />;
}

interface RunningFightProps extends FightViewProps {
  encounter: Encounter;
  fighters: Fighter[];
  onJoin: () => void;
}

function RunningFight({
  overview,
  encounter,
  fighters,
  run,
  onChanged,
  onEncounter,
  onEncounterState,
  onOpponentState,
  onEditHp,
  onJoin,
}: RunningFightProps) {
  const { catalog: conditions } = useConditionsCatalog();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [passing, setPassing] = useState(false);
  const path = `/api/campaigns/${overview.id}/encounters/${encounter.id}`;

  const order = encounter.combatants.flatMap((combatant) => {
    const fighter = fighters.find((candidate) => candidate.id === combatant.id);
    return fighter ? [{ ...combatant, fighter }] : [];
  });
  const isOut = ({ opponent }: Fighter) => opponent?.state === 'done';
  const currentIndex = order.findIndex((entry) => entry.id === encounter.currentId);
  const current = order[currentIndex];
  const isLastTurn = !order.some((entry, index) => index > currentIndex && !isOut(entry.fighter));
  const isOver = !order.some(({ fighter }) => fighter.opponent && !isOut(fighter));
  // Without a choice the details follow the turn.
  const shownIndex = order.findIndex((entry) => entry.id === selectedId);
  const shown = order[shownIndex] ?? current;

  // Also when another device passed the turn on.
  useEffect(() => {
    document.getElementById(`gm-fighter-${encounter.currentId}`)?.scrollIntoView({ block: 'nearest' });
  }, [encounter.currentId, encounter.round]);

  async function nextTurn() {
    if (!encounter.currentId) return;
    setPassing(true);
    setNotice(null);
    await run(async () => {
      try {
        const { endedEffectIds, ...next } = await apiPost<Encounter & { endedEffectIds: string[] }>(`${path}/next-turn`, {
          round: encounter.round,
          current_id: encounter.currentId,
        });
        const ended = order
          .flatMap(({ fighter }) => [fighter.entry, ...(fighter.opponent ? [] : fighter.entry.companions)])
          .flatMap((entry) =>
            (entry.activeEffects ?? [])
              .filter((effect) => endedEffectIds.includes(effect.id))
              .map((effect) => `${effect.name} (${entry.name})`),
          );
        if (ended.length) setNotice(`Abgelaufen: ${ended.join(', ')}`);
        setSelectedId(null);
        onEncounter(next);
      } finally {
        // After a refusal too: another device was faster.
        onChanged();
      }
    });
    setPassing(false);
  }

  function move(from: number, to: number) {
    const ids = order.map((entry) => entry.id);
    ids.splice(to, 0, ...ids.splice(from, 1));
    return run(async () => {
      onEncounter(await apiPut<Encounter>(`${path}/order`, { combatant_ids: ids }));
      onChanged();
    });
  }

  /** Changes to the shown fighter's effects. */
  const change = (request: () => Promise<unknown>) =>
    run(async () => {
      await request();
      onChanged();
    });

  const detailIndex = shown ? order.indexOf(shown) : -1;
  return (
    <>
      <section className="panel">
        <div className="gm-turnbar">
          <div className="gm-grow">
            <div className="gm-round">Runde {encounter.round}</div>
            <span className="gm-sub">{encounter.name}</span>
            {current && <div>Am Zug: <b>{current.fighter.entry.name}</b></div>}
          </div>
          <div className="gm-head-actions">
            <button type="button" className="hp-btn ghost gm-head-btn" onClick={onJoin}>+ Teilnehmer</button>
            <button type="button" className="hp-btn ghost gm-head-btn" onClick={() => onEncounterState(encounter, 'done')}>Beenden</button>
            <button type="button" className="hp-btn confirm gm-head-btn" disabled={passing || !current} onClick={nextTurn}>
              {isLastTurn ? 'Nächste Runde' : 'Nächster Zug'}
            </button>
          </div>
        </div>
        {(notice || isOver) && (
          <div className="gm-notice" role="status">
            {notice && <div>{notice}</div>}
            {isOver && <div>Keine Gegner mehr im Kampf.</div>}
          </div>
        )}
        <div className="panel-body">
          {order.map(({ id, initiative, fighter }) => (
            <div
              className={`gm-fighter${id === encounter.currentId ? ' turn' : ''}${id === shown?.id ? ' selected' : ''}${isOut(fighter) ? ' done' : ''}`}
              id={`gm-fighter-${id}`}
              key={id}
            >
              <button type="button" className="gm-fighter-main" aria-label={`Details zu ${fighter.entry.name}`} onClick={() => setSelectedId(id)}>
                <span className="gm-initiative">{initiative}</span>
                <span className="gm-grow">
                  <span className="gm-name">{fighter.entry.name}</span>
                  <span className="gm-sub">RK {fighter.entry.armorClass}</span>
                  <EffectChips entry={fighter.entry} />
                </span>
              </button>
              <HpButton entry={fighter.entry} onClick={() => onEditHp(fighter)} />
            </div>
          ))}
          {order.length === 0 && <p className="gm-empty">Niemand mehr im Kampf.</p>}
        </div>
      </section>
      {shown && (
        <FighterDetail
          key={shown.id}
          fighter={shown.fighter}
          conditions={(conditions ?? []).filter((condition) => condition.type === 'condition')}
          open={shownIndex >= 0}
          onClose={() => setSelectedId(null)}
          onEditHp={() => onEditHp(shown.fighter)}
          onState={(state) => shown.fighter.opponent && onOpponentState(shown.fighter.opponent, state)}
          onAddCondition={(conditionId, rounds) =>
            change(() =>
              apiPost(`${shown.fighter.path}/effects`, {
                source_type: 'condition',
                source_id: conditionId,
                duration_remaining: rounds,
              }),
            )
          }
          onRemoveEffect={(effectId) => change(() => apiDelete(`${shown.fighter.path}/effects/${effectId}`))}
          onMove={{
            up: detailIndex > 0 ? () => move(detailIndex, detailIndex - 1) : null,
            down: detailIndex < order.length - 1 ? () => move(detailIndex, detailIndex + 1) : null,
          }}
          onRemove={() => change(() => apiDelete(`${path}/combatants/${shown.id}`))}
        />
      )}
    </>
  );
}
