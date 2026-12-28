import type { Affliction, ActiveEffect } from '../types/character';

export const SAVE_TYPE_LABELS: Record<Affliction['saveType'], string> = {
  fort: 'Zähigkeit',
  reflex: 'Reflex',
  will: 'Willen',
};

export const DAMAGE_KIND_LABELS: Record<Affliction['damageKind'], string> = {
  damage: 'Schaden',
  drain: 'Entzug',
};

/** A plain number is applied by the backend itself; dice are rolled at the table. */
export function needsDamageRoll(effect: ActiveEffect): boolean {
  return effect.affliction != null && !/^\d+$/.test(effect.affliction.damageDice);
}

/** Mirrors the backend's check (`CustomAfflictionCreate.damage_dice`). */
export function isValidDamageDice(value: string): boolean {
  return /^([1-9]\d?|([1-9]\d?)?[wd][1-9]\d{0,2}([+-]\d{1,2})?)$/i.test(value.replace(/\s/g, ''));
}
