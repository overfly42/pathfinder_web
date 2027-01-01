import { formatSense } from '../../lib/senses';
import type { OverviewEntry } from '../../types/campaign';
import { EffectChips } from './EntryParts';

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
export function EntryDetails({ entry }: { entry: OverviewEntry }) {
  return (
    <>
      <Stats entry={entry} />
      <EffectChips entry={entry} />
      {entry.senses && entry.senses.length > 0 && <div className="gm-senses">{entry.senses.map(formatSense).join(', ')}</div>}
    </>
  );
}

export function CompanionDetails({ companions }: { companions: OverviewEntry[] }) {
  return companions.map((companion) => (
    <details className="gm-more" key={companion.id}>
      <summary>
        {companion.name} ({companion.race}) · TP {companion.hp.current} / {companion.hp.max}
        {companion.hp.temporary > 0 && ` +${companion.hp.temporary}`} · RK {companion.armorClass}
      </summary>
      <EntryDetails entry={companion} />
    </details>
  ));
}
