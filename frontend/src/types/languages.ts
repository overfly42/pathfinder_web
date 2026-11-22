/** A character's languages (roadmap slice 12) — see backend `app/languages.py`. */

export interface LanguageRef {
  id: string;
  name: string;
}

export interface LanguageSlot {
  /** `int_bonus`, `linguistics`, `feat:<id>`, `trait:<id>`, `race_ability:<id>`. */
  key: string;
  label: string;
  count: number;
  chosen: LanguageRef[];
  open: number;
  overfilled: number;
  /** Allowed picks not yet known. */
  options: LanguageRef[];
}

export interface CharacterLanguages {
  automatic: LanguageRef[];
  slots: LanguageSlot[];
  /** Picks whose slot no longer exists (the feat/trait was removed). */
  orphaned: (LanguageRef & { slot: string })[];
  openTotal: number;
  /** Every language the character speaks, automatic and chosen. */
  all: LanguageRef[];
}
