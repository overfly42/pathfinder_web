import type { OpponentState } from '../types/campaign';

export const OPPONENT_STATE_LABELS: Record<OpponentState, string> = {
  prepared: 'Vorbereitet',
  active: 'Aktiv',
  done: 'Erledigt',
};
