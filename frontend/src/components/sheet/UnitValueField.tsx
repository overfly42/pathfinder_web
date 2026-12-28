import { TIME_UNIT_LABELS, type TimeUnit, type UnitField } from '../../lib/time';

interface UnitValueFieldProps {
  label: string;
  field: UnitField;
  onChange: (field: UnitField) => void;
}

/** A number plus its time unit (Runde/Minute/Stunde/Tag). */
export function UnitValueField({ label, field, onChange }: UnitValueFieldProps) {
  return (
    <div className="activate-effect-field">
      <div className="detail-label">{label}</div>
      <div className="activate-effect-value-row">
        <input
          type="number"
          min={0}
          aria-label={label}
          value={field.value}
          onChange={(e) => onChange({ ...field, value: e.target.value })}
        />
        <select
          aria-label={`${label}: Einheit`}
          value={field.unit}
          onChange={(e) => onChange({ ...field, unit: e.target.value as TimeUnit })}
        >
          {(Object.entries(TIME_UNIT_LABELS) as [TimeUnit, string][]).map(([unit, unitLabel]) => (
            <option key={unit} value={unit}>{unitLabel}</option>
          ))}
        </select>
      </div>
    </div>
  );
}
