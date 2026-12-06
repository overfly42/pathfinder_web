import { useCallback, useEffect, useMemo, useState } from 'react';
import { apiGet, apiPatch, apiPost } from '../../api/client';
import { Panel } from '../primitives/Panel';
import type { AdminItem, ItemFieldSpec, ItemFieldsResponse } from '../../types/admin';

/** Admin "Gegenstände": create and edit catalog items (backend `app/admin_items.py`).
 *  The form is rendered from the backend's field description, so a new item column
 *  needs no change here. Writes land in the database and in `base_items.json`. */
export function ItemCatalogAdmin({ onMessage }: { onMessage: (kind: 'ok' | 'error', text: string) => void }) {
  const [spec, setSpec] = useState<ItemFieldsResponse | null>(null);
  const [items, setItems] = useState<AdminItem[]>([]);
  const [category, setCategory] = useState('');
  const [search, setSearch] = useState('');
  /** null = nothing open, 'new' = creating, else the edited item's id. */
  const [selected, setSelected] = useState<string | null>(null);

  const reloadItems = useCallback(() => apiGet<AdminItem[]>('/api/admin/items').then(setItems), []);

  useEffect(() => {
    Promise.all([apiGet<ItemFieldsResponse>('/api/admin/items/fields').then(setSpec), reloadItems()]).catch((error: Error) =>
      onMessage('error', error.message),
    );
  }, [reloadItems, onMessage]);

  const categoryLabel = useMemo(
    () => Object.fromEntries((spec?.categories ?? []).map((c) => [c.value, c.label])),
    [spec],
  );

  const visible = useMemo(() => {
    const needle = search.trim().toLowerCase();
    return items.filter(
      (item) => (!category || item.category === category) && (!needle || item.name.toLowerCase().includes(needle)),
    );
  }, [items, category, search]);

  const current = selected && selected !== 'new' ? items.find((item) => item.id === selected) ?? null : null;

  async function save(body: Record<string, unknown>) {
    try {
      const saved =
        selected === 'new'
          ? await apiPost<AdminItem>('/api/admin/items', body)
          : await apiPatch<AdminItem>(`/api/admin/items/${selected}`, body);
      await reloadItems();
      setSelected(saved.id);
      onMessage('ok', selected === 'new' ? `„${saved.name}" angelegt.` : `„${saved.name}" gespeichert.`);
    } catch (error) {
      onMessage('error', (error as Error).message);
    }
  }

  if (!spec) return null;

  return (
    <div className="admin-items">
      <Panel title="Gegenstände" hint={`${visible.length} von ${items.length}`}>
        <div className="admin-items-filter">
          <select className="text-input" value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">Alle Kategorien</option>
            {spec.categories.map((c) => (
              <option key={c.value} value={c.value}>{c.label}</option>
            ))}
          </select>
          <input className="text-input" placeholder="Suchen …" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <button className="admin-btn admin-items-new" type="button" onClick={() => setSelected('new')}>
          + Neuer Gegenstand
        </button>
        <ul className="admin-items-list">
          {visible.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                className={item.id === selected ? 'active' : undefined}
                onClick={() => setSelected(item.id)}
              >
                <span>{item.name}</span>
                <span className="admin-meta">{categoryLabel[item.category] ?? item.category}</span>
              </button>
            </li>
          ))}
        </ul>
      </Panel>

      {selected && (
        <ItemForm
          // Remount per item so the draft is seeded from the newly selected row.
          key={selected}
          spec={spec}
          item={current}
          defaultCategory={category || spec.categories[0]?.value}
          onSave={save}
          onCancel={() => setSelected(null)}
        />
      )}
    </div>
  );
}

/** Form values are strings ('' = not set) except the tri-state booleans. */
type Draft = Record<string, string | boolean | null>;

function toDraftValue(field: Pick<ItemFieldSpec, 'type'>, value: unknown): string | boolean | null {
  if (field.type === 'bool') return typeof value === 'boolean' ? value : null;
  return value === null || value === undefined ? '' : String(value);
}

function toPayloadValue(value: string | boolean | null): unknown {
  return value === '' ? null : value;
}

function ItemForm({
  spec,
  item,
  defaultCategory,
  onSave,
  onCancel,
}: {
  spec: ItemFieldsResponse;
  item: AdminItem | null;
  defaultCategory: string | undefined;
  onSave: (body: Record<string, unknown>) => Promise<void>;
  onCancel: () => void;
}) {
  const initial = useMemo<Draft>(() => {
    const draft: Draft = { name: item?.name ?? '', category: item?.category ?? defaultCategory ?? '' };
    for (const field of spec.fields) draft[field.key] = toDraftValue(field, item?.[field.key]);
    if (!item) draft.price = '0';
    return draft;
  }, [spec, item, defaultCategory]);
  const [draft, setDraft] = useState<Draft>(initial);
  const [saving, setSaving] = useState(false);

  const set = (key: string, value: string | boolean | null) => setDraft((d) => ({ ...d, [key]: value }));

  // A field shows when it belongs to the category, or when the row already holds a value
  // for it (some imported rows do) — hiding that would make it uneditable.
  const shown = spec.fields.filter(
    (field) =>
      field.categories === null ||
      field.categories.includes(draft.category as string) ||
      (initial[field.key] !== '' && initial[field.key] !== null),
  );

  const changedKeys = Object.keys(draft).filter((key) => draft[key] !== initial[key]);

  async function submit() {
    // A new item sends every filled field; an edit only what changed.
    const keys = item ? changedKeys : Object.keys(draft).filter((key) => draft[key] !== '' && draft[key] !== null);
    const body = Object.fromEntries(keys.map((key) => [key, toPayloadValue(draft[key])]));
    setSaving(true);
    try {
      await onSave(body);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Panel title={item ? item.name : 'Neuer Gegenstand'} hint={item ? `id ${item.id}` : 'wird in Datenbank und Seed-JSON angelegt'}>
      <form
        className="admin-item-form"
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <label>
          <span>Name</span>
          <input className="text-input" value={draft.name as string} onChange={(e) => set('name', e.target.value)} />
        </label>
        <label>
          <span>Kategorie</span>
          <select className="text-input" value={draft.category as string} onChange={(e) => set('category', e.target.value)}>
            {spec.categories.map((c) => (
              <option key={c.value} value={c.value}>{c.label}</option>
            ))}
          </select>
        </label>
        {shown.map((field) => (
          <FieldInput key={field.key} field={field} value={draft[field.key]} onChange={(value) => set(field.key, value)} />
        ))}
        <div className="admin-item-actions">
          <button
            className="admin-btn"
            type="submit"
            disabled={saving || !(draft.name as string).trim() || (item !== null && changedKeys.length === 0)}
          >
            {item ? 'Speichern' : 'Anlegen'}
          </button>
          {item && changedKeys.length > 0 && (
            <button className="admin-link" type="button" onClick={() => setDraft(initial)}>Änderungen verwerfen</button>
          )}
          <button className="admin-link" type="button" onClick={onCancel}>schließen</button>
        </div>
      </form>
    </Panel>
  );
}

function FieldInput({
  field,
  value,
  onChange,
}: {
  field: ItemFieldSpec;
  value: string | boolean | null;
  onChange: (value: string | boolean | null) => void;
}) {
  let input;
  if (field.type === 'longtext') {
    input = <textarea className="text-input" rows={6} value={value as string} onChange={(e) => onChange(e.target.value)} />;
  } else if (field.type === 'bool') {
    input = (
      <select
        className="text-input"
        value={value === null ? '' : value ? 'yes' : 'no'}
        onChange={(e) => onChange(e.target.value === '' ? null : e.target.value === 'yes')}
      >
        <option value="">—</option>
        <option value="yes">Ja</option>
        <option value="no">Nein</option>
      </select>
    );
  } else if (field.type === 'choice') {
    const known = field.options.some((o) => o.value === value);
    input = (
      <select className="text-input" value={value as string} onChange={(e) => onChange(e.target.value)}>
        <option value="">—</option>
        {/* Keep a value the option list doesn't know visible instead of silently showing "—". */}
        {!known && value !== '' && <option value={value as string}>{value as string} (unbekannt)</option>}
        {field.options.map((o) => (
          <option key={o.value} value={o.value}>{o.label}</option>
        ))}
      </select>
    );
  } else {
    input = (
      <input
        className="text-input"
        inputMode={field.type === 'int' || field.type === 'float' ? 'decimal' : undefined}
        value={value as string}
        onChange={(e) => onChange(e.target.value)}
      />
    );
  }
  return (
    <label className={field.type === 'longtext' ? 'wide' : undefined}>
      <span>
        {field.label}
        {field.hint && <em> · {field.hint}</em>}
      </span>
      {input}
    </label>
  );
}
