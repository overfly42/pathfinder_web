import { effectDurationLabel } from '../../lib/effectDuration';
import type { OverviewEntry } from '../../types/campaign';

/** Active effects and conditions with their remaining duration. */
export function EffectChips({ entry }: { entry: OverviewEntry }) {
  if (!entry.activeEffects?.length) return null;
  return (
    <div className="gm-effects">
      {entry.activeEffects.map((effect) => (
        <span className={`gm-effect${effect.conditionType ? ' bad' : ''}`} key={effect.id}>
          {effect.name} · {effectDurationLabel(effect)}
        </span>
      ))}
    </div>
  );
}

export function HpButton({ entry, onClick }: { entry: OverviewEntry; onClick: () => void }) {
  const { hp } = entry;
  const percent = hp.max > 0 ? Math.max(0, Math.min(100, (hp.current / hp.max) * 100)) : 0;
  return (
    <button
      type="button"
      className={`gm-hp${percent <= 35 ? ' low' : ''}`}
      aria-label={`Trefferpunkte von ${entry.name} ändern`}
      onClick={onClick}
    >
      {hp.current} / {hp.max}
      {hp.temporary > 0 && <small> +{hp.temporary}</small>}
      <span className="gm-hp-bar"><i style={{ width: `${percent}%` }} /></span>
    </button>
  );
}
