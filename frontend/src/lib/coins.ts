/** Coin amounts (backend `rules/item_value.py`): everything is counted in copper (KM);
 *  10 KM = 1 SM, 10 SM = 1 GM, 10 GM = 1 PM. */
import type { Coins } from '../types/character';

export const COIN_KINDS: { key: keyof Coins; label: string; title: string }[] = [
  { key: 'pp', label: 'PM', title: 'Platinmünzen' },
  { key: 'gp', label: 'GM', title: 'Goldmünzen' },
  { key: 'sp', label: 'SM', title: 'Silbermünzen' },
  { key: 'cp', label: 'KM', title: 'Kupfermünzen' },
];

/** "12 GM 3 SM 5 KM" — prices are quoted in gold, so no platinum; zero parts are left out. */
export function formatCp(totalCp: number): string {
  const cp = Math.max(0, Math.round(totalCp));
  const gp = Math.floor(cp / 100);
  const sp = Math.floor((cp % 100) / 10);
  const rest = cp % 10;
  const parts = [
    gp ? `${gp.toLocaleString('de-DE')} GM` : '',
    sp ? `${sp} SM` : '',
    rest ? `${rest} KM` : '',
  ].filter(Boolean);
  return parts.length ? parts.join(' ') : '0 GM';
}
