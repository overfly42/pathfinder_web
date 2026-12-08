import { useEffect, useState } from 'react';
import type { Coins, Wealth } from '../../types/character';
import { COIN_KINDS, formatCp } from '../../lib/coins';

interface CoinPurseProps {
  coins: Coins;
  wealth: Wealth;
  onSave: (coins: Coins) => void;
}

/** Coin purse (PM/GM/SM/KM, edited count by count, never exchanged automatically) plus the
 *  inventory totals: coins, item value, and both together. */
export function CoinPurse({ coins, wealth, onSave }: CoinPurseProps) {
  const [draft, setDraft] = useState<Coins>(coins);
  useEffect(() => setDraft(coins), [coins]);

  const dirty = COIN_KINDS.some(({ key }) => draft[key] !== coins[key]);
  const lowerBound = wealth.itemsIncomplete ? '≥ ' : '';
  const lowerBoundTitle = wealth.itemsIncomplete
    ? 'Mindestwert: Material, einige besondere Eigenschaften und Freitext-Eigenschaften sind nicht eingepreist.'
    : undefined;

  return (
    <div className="coin-purse">
      <div className="coin-row">
        {COIN_KINDS.map(({ key, label, title }) => (
          <label className={`coin coin-${key}`} key={key} title={title}>
            <input
              type="number"
              min={0}
              value={draft[key]}
              onChange={(e) => setDraft((prev) => ({ ...prev, [key]: Math.max(0, parseInt(e.target.value, 10) || 0) }))}
            />
            <span>{label}</span>
          </label>
        ))}
        {dirty && (
          <div className="coin-actions">
            <button type="button" className="hp-btn ghost" onClick={() => setDraft(coins)}>Zurück</button>
            <button type="button" className="hp-btn confirm" onClick={() => onSave(draft)}>Speichern</button>
          </div>
        )}
      </div>
      <div className="coin-totals">
        <span>Münzen <b>{formatCp(wealth.coinsCp)}</b></span>
        <span title={lowerBoundTitle}>Gegenstände <b>{lowerBound}{formatCp(wealth.itemsCp)}</b></span>
        <span title={lowerBoundTitle}>Gesamt <b>{lowerBound}{formatCp(wealth.coinsCp + wealth.itemsCp)}</b></span>
      </div>
    </div>
  );
}
