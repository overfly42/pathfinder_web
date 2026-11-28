import type { Sense } from '../types/character';

/** "Dunkelsicht 18 m (lichtempfindlich)" — shared by the sheet, print page and PDF export. */
export function formatSense(sense: Sense): string {
  return `${sense.label}${sense.range ? ` ${sense.range}` : ''}${sense.note ? ` (${sense.note})` : ''}`;
}

/** "9 m", "4,5 m" — a range in meters the way the backend's `format_meters` writes it. */
export function formatRange(meters: number): string {
  return `${String(meters).replace('.', ',')} m`;
}
