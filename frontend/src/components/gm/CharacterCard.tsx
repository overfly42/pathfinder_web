import { effectDurationLabel } from '../../lib/effectDuration';
import { formatSense } from '../../lib/senses';
import type { OverviewCharacter, OverviewEntry } from '../../types/campaign';

function Stats({ entry }: { entry: OverviewEntry }) {
  const save = (key: string) => entry.saves.find((stat) => stat.key === key)?.value ?? '–';
  const stats: [string, string | number][] = [
    ['RK', entry.armorClass],
    ['Berühr.', entry.armorClassTouch],
    ['Falscher F.', entry.armorClassFlatFooted],
    ['REF', save('ref')],
    ['WIL', save('will')],
    ['ZÄH', save('fort')],
    ['INI', entry.initiative],
    ['Wahrn.', entry.perception ?? '–'],
  ];
  return (
    <dl className="gm-stats">
      {stats.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Values, effects and senses — the same for a character and its companions. */
function Details({ entry }: { entry: OverviewEntry }) {
  return (
    <>
      <Stats entry={entry} />
      {entry.activeEffects && entry.activeEffects.length > 0 && (
        <div className="gm-effects">
          {entry.activeEffects.map((effect) => (
            <span className={`gm-effect${effect.conditionType ? ' bad' : ''}`} key={effect.id}>
              {effect.name} · {effectDurationLabel(effect)}
            </span>
          ))}
        </div>
      )}
      {entry.senses && entry.senses.length > 0 && <div className="gm-senses">{entry.senses.map(formatSense).join(', ')}</div>}
    </>
  );
}

interface CharacterCardProps {
  character: OverviewCharacter;
  onEditHp: () => void;
  onLeave: () => void;
}

export function CharacterCard({ character, onEditHp, onLeave }: CharacterCardProps) {
  const { hp } = character;
  const percent = hp.max > 0 ? Math.max(0, Math.min(100, (hp.current / hp.max) * 100)) : 0;
  return (
    <article className="gm-card" id={`gm-character-${character.id}`}>
      <div className="gm-row">
        <div className="gm-grow">
          <div className="gm-name">{character.name}</div>
          <div className="gm-sub">{character.race} · {character.classLabel}</div>
        </div>
        <button
          type="button"
          className={`gm-hp${percent <= 35 ? ' low' : ''}`}
          aria-label={`Trefferpunkte von ${character.name} ändern`}
          onClick={onEditHp}
        >
          {hp.current} / {hp.max}
          {hp.temporary > 0 && <small> +{hp.temporary}</small>}
          <span className="gm-hp-bar"><i style={{ width: `${percent}%` }} /></span>
        </button>
        <button
          type="button"
          className="gm-icon-btn"
          aria-label={`${character.name} aus der Kampagne nehmen`}
          onClick={onLeave}
        >
          ✕
        </button>
      </div>
      <Details entry={character} />
      {character.companions.map((companion) => (
        <details className="gm-more" key={companion.id}>
          <summary>
            {companion.name} ({companion.race}) · TP {companion.hp.current} / {companion.hp.max}
            {companion.hp.temporary > 0 && ` +${companion.hp.temporary}`} · RK {companion.armorClass}
          </summary>
          <Details entry={companion} />
        </details>
      ))}
    </article>
  );
}
