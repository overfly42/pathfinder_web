import type { Sense } from '../types/character';

/** "Dunkelsicht 18 m (lichtempfindlich)" — shared by the sheet, print page and PDF export. */
export function formatSense(sense: Sense): string {
  return `${sense.label}${sense.range ? ` ${sense.range}` : ''}${sense.note ? ` (${sense.note})` : ''}`;
}
