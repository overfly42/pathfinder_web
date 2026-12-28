import { formatBreakdown } from '../../lib/breakdown';
import type { AbilityScore } from '../../types/character';

interface AbilityScoresProps {
  abilities: AbilityScore[];
  /** Opens the correction of an ability's damage/drain; absent for the fixture characters. */
  onEditDamage?: (ability: AbilityScore) => void;
}

export function AbilityScores({ abilities, onEditDamage }: AbilityScoresProps) {
  return (
    <div className="abilities">
      {abilities.map((ability) => (
        <div className="ability" key={ability.key}>
          <div className="name">{ability.label}</div>
          <div className="score" title={formatBreakdown(ability.breakdown)}>{ability.score}</div>
          <div className="mod" title={formatBreakdown(ability.breakdown)}>{ability.mod}</div>
          {ability.damage > 0 && onEditDamage && (
            <button
              type="button"
              className="penalty"
              title="Attributsschaden/-entzug anpassen"
              onClick={() => onEditDamage(ability)}
            >
              -{ability.damage}
            </button>
          )}
          {ability.damage > 0 && !onEditDamage && (
            <div className="penalty" title="Schaden/Entzug/Verbrennung — heilt separat von der Ursache">
              -{ability.damage}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
