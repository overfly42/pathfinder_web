/** One printed value next to the calculated one. */
export interface StatBlockValue {
  key: string;
  label: string;
  value: number | string;
  /** `null` for an attack whose weapon isn't wielded. */
  calculated: number | string | null;
  /** The accepted delta already contained in `calculated`. */
  correction: number;
  correctable: boolean;
}

/** An imported monster's printed stat block, `GET /api/characters/{id}/stat-block`. */
export interface StatBlock {
  challengeRating: string;
  experience: number;
  environment: string | null;
  organization: string | null;
  treasure: string | null;
  specialAbilities: { name: string; text: string }[];
  text: string;
  source: string;
  prdUrl: string | null;
  values: StatBlockValue[];
}
