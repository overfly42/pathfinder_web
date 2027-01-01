import { formatRounds } from './time';
import type { ActiveEffect } from '../types/character';

/** How long an active effect still lasts, or what it is waiting for. */
export function effectDurationLabel(effect: ActiveEffect): string {
  const isFrequencyTracked = effect.frequencyRounds != null;
  const isIncubating = isFrequencyTracked && (effect.incubationRemaining ?? 0) > 0;

  if (!effect.removable) {
    // Item-granted (`_build_item_granted_effects` on the backend): stays on for as long as the
    // gear is equipped, no duration to count down and nothing here to remove independently.
    return 'Solange ausgerüstet';
  } else if (isIncubating) {
    return `Inkubation: noch ${formatRounds(effect.incubationRemaining ?? 0)}`;
  } else if (isFrequencyTracked) {
    return effect.nextCheckIn ? `Nächster Wurf: ${formatRounds(effect.nextCheckIn)}` : 'Rettungswurf fällig';
  } else if (effect.durationRemaining != null) {
    return `${effect.durationRemaining} ${effect.durationRemaining === 1 ? 'Runde' : 'Runden'}`;
  } else if (effect.incubationRemaining != null) {
    return `Inkubation ${effect.incubationRemaining}`;
  } else if (effect.dailyLimitRemaining != null) {
    // Kampfrausch-shaped abilities: no fixed duration on the effect itself (see `dailyLimitRemaining`'s
    // own docstring on the backend) — the daily pool is the only "how much longer" info there is.
    return `${effect.dailyLimitRemaining} von ${effect.dailyLimitTotal} Runden heute`;
  } else {
    return 'bis Entfernen';
  }
}
