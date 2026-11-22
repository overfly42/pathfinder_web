/** Admin "Auswahllisten" (roadmap slice 11) — see backend `app/admin_lists.py`. */

export interface ChoiceListSummary {
  key: string;
  label: string;
}

export interface ChoiceListEntry {
  id: string;
  /** Null in a flat list without parents (languages). */
  parentId: string | null;
  name: string;
}

export interface ChoiceListDetail {
  key: string;
  label: string;
  parentLabel: string | null;
  /** Empty for a flat list: all entries form one group. */
  parents: { id: string; name: string }[];
  entries: ChoiceListEntry[];
  hasFreeText: boolean;
}

/** A value players typed instead of picking a catalog entry. */
export interface FreeTextValue {
  parentId: string;
  parentName: string;
  text: string;
  rowCount: number;
  characters: string[];
}

export interface PromoteResult {
  entry: ChoiceListEntry;
  created: boolean;
  rewritten: number;
  merged: number;
}
