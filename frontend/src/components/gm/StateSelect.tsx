import { OPPONENT_STATE_LABELS } from '../../lib/opponentStates';
import type { OpponentState } from '../../types/campaign';

interface StateSelectProps {
  state: OpponentState;
  label: string;
  onChange: (state: OpponentState) => void;
}

export function StateSelect({ state, label, onChange }: StateSelectProps) {
  return (
    <select
      className={`gm-state ${state}`}
      aria-label={label}
      value={state}
      onChange={(event) => onChange(event.target.value as OpponentState)}
    >
      {Object.entries(OPPONENT_STATE_LABELS).map(([value, text]) => (
        <option value={value} key={value}>{text}</option>
      ))}
    </select>
  );
}
