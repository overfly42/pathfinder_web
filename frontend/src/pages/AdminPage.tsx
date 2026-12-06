import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { apiGet, apiPatch, apiPost } from '../api/client';
import { ItemCatalogAdmin } from '../components/admin/ItemCatalogAdmin';
import { Panel } from '../components/primitives/Panel';
import { TabBar } from '../components/primitives/Tabs';
import type { ChoiceListDetail, ChoiceListEntry, ChoiceListSummary, FreeTextValue, PromoteResult } from '../types/admin';
import './AdminPage.css';

const TABS = [
  { key: 'lists', label: 'Auswahllisten' },
  { key: 'items', label: 'Gegenstände' },
];

/** Admin view (roadmap slice 11): extend the catalogs behind choice-based picks, and
 *  edit the item catalog. A plain route without login — the app only runs locally
 *  (decided 2026-11-13). */
export function AdminPage() {
  const [tab, setTab] = useState('lists');
  const [lists, setLists] = useState<ChoiceListSummary[]>([]);
  const [listKey, setListKey] = useState<string | null>(null);
  const [detail, setDetail] = useState<ChoiceListDetail | null>(null);
  const [freeText, setFreeText] = useState<FreeTextValue[]>([]);
  const [message, setMessage] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null);
  const showMessage = useCallback((kind: 'ok' | 'error', text: string) => setMessage({ kind, text }), []);

  useEffect(() => {
    apiGet<ChoiceListSummary[]>('/api/admin/lists')
      .then((result) => {
        setLists(result);
        setListKey((current) => current ?? result[0]?.key ?? null);
      })
      .catch((error: Error) => setMessage({ kind: 'error', text: error.message }));
  }, []);

  const reload = useCallback(async () => {
    if (!listKey) return;
    const next = await apiGet<ChoiceListDetail>(`/api/admin/lists/${listKey}`);
    setDetail(next);
    setFreeText(next.hasFreeText ? await apiGet<FreeTextValue[]>(`/api/admin/lists/${listKey}/free-text`) : []);
  }, [listKey]);

  useEffect(() => {
    reload().catch((error: Error) => setMessage({ kind: 'error', text: error.message }));
  }, [reload]);

  /** Runs a write, reports its outcome and reloads the list. */
  async function run(action: () => Promise<string>) {
    try {
      setMessage({ kind: 'ok', text: await action() });
      await reload();
    } catch (error) {
      setMessage({ kind: 'error', text: (error as Error).message });
    }
  }

  const base = `/api/admin/lists/${listKey}`;

  return (
    <div className="app">
      <header>
        <div className="brand">
          <div className="sigil">P</div>
          <div>
            <div className="title">GEFÄHRTENBUCH</div>
            <span className="subtitle">Verwaltung</span>
          </div>
        </div>
        <div className="spacer" />
        <Link className="btn-outline" to="/">← Zurück zum Charakterbogen</Link>
      </header>

      <div className="admin-wrap">
        <div className={`admin${tab === 'items' ? ' wide' : ''}`}>
          <TabBar tabs={TABS} active={tab} onChange={(key) => { setTab(key); setMessage(null); }} />

          {tab === 'items' && (
            <>
              {message && <p className={`admin-message ${message.kind}`}>{message.text}</p>}
              <ItemCatalogAdmin onMessage={showMessage} />
            </>
          )}

          {tab === 'lists' && lists.length > 1 && (
            <select className="text-input admin-list-select" value={listKey ?? ''} onChange={(e) => setListKey(e.target.value)}>
              {lists.map((list) => (
                <option key={list.key} value={list.key}>{list.label}</option>
              ))}
            </select>
          )}

          {tab === 'lists' && message && <p className={`admin-message ${message.kind}`}>{message.text}</p>}

          {tab === 'lists' && detail && (
            <Panel title={`Auswahllisten · ${detail.label}`} hint="Änderungen landen in Datenbank und Seed-JSON">
              {/* A flat list (no parents) is shown as one group without a heading. */}
              {(detail.parents.length > 0 ? detail.parents : [null]).map((parent) => (
                <ParentGroup
                  key={parent?.id ?? 'all'}
                  name={parent?.name ?? null}
                  entries={detail.entries.filter((entry) => entry.parentId === (parent?.id ?? null))}
                  onAdd={(name) =>
                    run(async () => {
                      const entry = await apiPost<ChoiceListEntry>(`${base}/entries`, { parent_id: parent?.id ?? null, name });
                      return `„${entry.name}" angelegt.`;
                    })
                  }
                  onRename={(entry, name) =>
                    run(async () => {
                      await apiPatch<ChoiceListEntry>(`${base}/entries/${entry.id}`, { name });
                      return `„${entry.name}" heißt jetzt „${name}".`;
                    })
                  }
                />
              ))}
            </Panel>
          )}

          {tab === 'lists' && detail?.hasFreeText && (
            <Panel title="Freitext-Einträge" hint="von Spielern eingetippt, ohne Katalogeintrag">
              <p className="admin-note">
                Übernehmen schreibt die Fertigkeitsränge aller betroffenen Charaktere um. Vorher{' '}
                <code>./backup_db.sh</code> laufen lassen.
              </p>
              {freeText.length === 0 && <p className="admin-empty">Keine Freitext-Einträge.</p>}
              {freeText.map((value) => (
                <FreeTextRow
                  key={`${value.parentId}#${value.text}`}
                  value={value}
                  entries={detail.entries.filter((entry) => entry.parentId === value.parentId)}
                  onPromote={(target) =>
                    run(async () => {
                      const result = await apiPost<PromoteResult>(`${base}/free-text/promote`, {
                        parent_id: value.parentId,
                        text: value.text,
                        ...target,
                      });
                      const merged = result.merged ? `, ${result.merged} zusammengeführt` : '';
                      return `„${value.text}" → „${result.entry.name}"${result.created ? ' (neu)' : ''}: ${result.rewritten} Einträge umgeschrieben${merged}.`;
                    })
                  }
                />
              ))}
            </Panel>
          )}
        </div>
      </div>
    </div>
  );
}

function ParentGroup({
  name,
  entries,
  onAdd,
  onRename,
}: {
  name: string | null;
  entries: ChoiceListEntry[];
  onAdd: (name: string) => Promise<void>;
  onRename: (entry: ChoiceListEntry, name: string) => Promise<void>;
}) {
  const [draft, setDraft] = useState('');
  return (
    <section className="admin-group">
      {name && <h3>{name}</h3>}
      <ul className="admin-entries">
        {entries.map((entry) => (
          <EntryRow key={entry.id} entry={entry} onRename={onRename} />
        ))}
      </ul>
      <form
        className="admin-inline"
        onSubmit={(e) => {
          e.preventDefault();
          if (!draft.trim()) return;
          void onAdd(draft).then(() => setDraft(''));
        }}
      >
        <input className="text-input" placeholder={name ? `Neuer Eintrag für ${name}` : 'Neuer Eintrag'} value={draft} onChange={(e) => setDraft(e.target.value)} />
        <button className="admin-btn" type="submit" disabled={!draft.trim()}>Hinzufügen</button>
      </form>
    </section>
  );
}

function EntryRow({ entry, onRename }: { entry: ChoiceListEntry; onRename: (entry: ChoiceListEntry, name: string) => Promise<void> }) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(entry.name);
  if (!editing) {
    return (
      <li>
        <span>{entry.name}</span>
        <button className="admin-link" type="button" onClick={() => { setDraft(entry.name); setEditing(true); }}>umbenennen</button>
      </li>
    );
  }
  return (
    <li>
      <form
        className="admin-inline"
        onSubmit={(e) => {
          e.preventDefault();
          if (!draft.trim() || draft.trim() === entry.name) { setEditing(false); return; }
          void onRename(entry, draft).then(() => setEditing(false));
        }}
      >
        <input className="text-input" autoFocus value={draft} onChange={(e) => setDraft(e.target.value)} />
        <button className="admin-btn" type="submit">Speichern</button>
        <button className="admin-link" type="button" onClick={() => setEditing(false)}>abbrechen</button>
      </form>
    </li>
  );
}

const NEW_ENTRY = '__new__';

function FreeTextRow({
  value,
  entries,
  onPromote,
}: {
  value: FreeTextValue;
  entries: ChoiceListEntry[];
  onPromote: (target: { target_id: string } | { name: string }) => Promise<void>;
}) {
  // Default: an existing entry of the same name (any case), else a new one named like the text.
  const sameName = entries.find((entry) => entry.name.toLowerCase() === value.text.trim().toLowerCase());
  const [target, setTarget] = useState(sameName?.id ?? NEW_ENTRY);
  const [name, setName] = useState(value.text.trim());

  return (
    <div className="admin-freetext">
      <div className="admin-freetext-head">
        <strong>{value.parentName} ({value.text})</strong>
        <span className="admin-meta">
          {value.rowCount} {value.rowCount === 1 ? 'Eintrag' : 'Einträge'} · {value.characters.join(', ')}
        </span>
      </div>
      <form
        className="admin-inline"
        onSubmit={(e) => {
          e.preventDefault();
          void onPromote(target === NEW_ENTRY ? { name } : { target_id: target });
        }}
      >
        <select className="text-input" value={target} onChange={(e) => setTarget(e.target.value)}>
          <option value={NEW_ENTRY}>Neuer Eintrag …</option>
          {entries.map((entry) => (
            <option key={entry.id} value={entry.id}>→ {entry.name}</option>
          ))}
        </select>
        {target === NEW_ENTRY && (
          <input className="text-input" value={name} onChange={(e) => setName(e.target.value)} aria-label="Name des neuen Eintrags" />
        )}
        <button className="admin-btn" type="submit" disabled={target === NEW_ENTRY && !name.trim()}>Übernehmen</button>
      </form>
    </div>
  );
}
