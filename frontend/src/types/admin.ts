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

/** Admin item catalog — see backend `app/admin_items.py` (`ITEM_FIELDS`). */
export interface ItemOption {
  value: string;
  label: string;
}

export interface ItemFieldSpec {
  /** `BaseItem` column name, also the key in `AdminItem` and in write bodies. */
  key: string;
  label: string;
  type: 'text' | 'longtext' | 'int' | 'float' | 'bool' | 'choice';
  /** Categories the form shows the field for; null = every category. */
  categories: string[] | null;
  options: ItemOption[];
  hint: string | null;
}

export interface ItemFieldsResponse {
  categories: ItemOption[];
  fields: ItemFieldSpec[];
}

/** A catalog item with every editable column (snake_case, like the seed JSON). */
export interface AdminItem {
  id: string;
  name: string;
  category: string;
  [column: string]: string | number | boolean | null;
}
