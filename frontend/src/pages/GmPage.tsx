import { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { apiDelete, apiGet, apiPatch, apiPost } from '../api/client';
import { AddCharactersDialog } from '../components/gm/AddCharactersDialog';
import { AddOpponentsDialog, type NewOpponents } from '../components/gm/AddOpponentsDialog';
import { CampaignPicker } from '../components/gm/CampaignPicker';
import { CampaignSearch } from '../components/gm/CampaignSearch';
import { CharacterCard } from '../components/gm/CharacterCard';
import { ConfirmDialog } from '../components/gm/ConfirmDialog';
import { FightView } from '../components/gm/FightView';
import { HpDialog } from '../components/gm/HpDialog';
import { NameDialog } from '../components/gm/NameDialog';
import { OpponentsDialog } from '../components/gm/OpponentsDialog';
import { OpponentsPanel, type OpponentFilter } from '../components/gm/OpponentsPanel';
import { RefreshStatus } from '../components/sheet/RefreshStatus';
import { useRefreshedResource } from '../hooks/useRefreshedResource';
import { OPPONENT_STATE_LABELS } from '../lib/opponentStates';
import type { Campaign, CampaignOverview, Encounter, Opponent, OpponentState, OverviewCharacter, OverviewEntry } from '../types/campaign';
import './GmPage.css';

type Dialog =
  | { kind: 'new-campaign' }
  | { kind: 'delete-campaign'; campaign: Campaign }
  | { kind: 'add-characters' }
  | { kind: 'opponents' }
  | { kind: 'hp' | 'leave'; characterId: string }
  | { kind: 'add-opponents'; encounterId: string | null }
  | { kind: 'opponent-hp' | 'remove-opponent'; opponentId: string }
  | { kind: 'new-encounter' }
  | { kind: 'rename-encounter' | 'delete-encounter'; encounter: Encounter }
  | { kind: 'end-encounter'; encounter: Encounter; state: OpponentState };

/** The game master's view (roadmap slice 14): a campaign's characters at a glance. A plain route
 *  without login, like `/admin`. */
export function GmPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [campaigns, setCampaigns] = useState<Campaign[] | null>(null);
  const [dialog, setDialog] = useState<Dialog | null>(null);
  const [opponentFilter, setOpponentFilter] = useState<OpponentFilter>('all');
  const [error, setError] = useState<string | null>(null);

  const fightMode = searchParams.get('view') === 'fight';
  const wantedId = searchParams.get('campaign');
  const current = campaigns?.find((campaign) => campaign.id === wantedId) ?? campaigns?.[0] ?? null;
  const base = current && `/api/campaigns/${current.id}`;
  const overview = useRefreshedResource<CampaignOverview>(base && `${base}/overview`, { autoRefresh: true });
  // Right after switching, the hook still holds the previous campaign for one render.
  const data = overview.data?.id === current?.id ? overview.data : null;
  const dialogCharacter =
    dialog && 'characterId' in dialog ? data?.characters.find((character) => character.id === dialog.characterId) : undefined;

  const dialogOpponent =
    dialog && 'opponentId' in dialog ? data?.opponents.find((opponent) => opponent.id === dialog.opponentId) : undefined;

  const loadCampaigns = useCallback(() => apiGet<Campaign[]>('/api/campaigns').then(setCampaigns), []);
  useEffect(() => {
    loadCampaigns().catch((err: Error) => setError(err.message));
  }, [loadCampaigns]);

  const closeDialog = useCallback(() => setDialog(null), []);

  /** In the URL, so a reload stays where it was. */
  function setParam(name: 'campaign' | 'view', value: string | null) {
    setSearchParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        if (value) next.set(name, value);
        else next.delete(name);
        return next;
      },
      { replace: true },
    );
  }
  const select = (id: string) => setParam('campaign', id);

  /** Runs a change and closes the dialog; a failure is shown on the page. */
  async function run(change: () => Promise<void>) {
    setDialog(null);
    setError(null);
    try {
      await change();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  const createCampaign = (name: string) =>
    run(async () => {
      const created = await apiPost<Campaign>('/api/campaigns', { name });
      await loadCampaigns();
      select(created.id);
    });

  const renameCampaign = (id: string, name: string) =>
    run(async () => {
      await apiPatch(`/api/campaigns/${id}`, { name });
      await loadCampaigns();
    });

  const deleteCampaign = (id: string) =>
    run(async () => {
      await apiDelete(`/api/campaigns/${id}`);
      await loadCampaigns();
    });

  const addCharacters = (characterIds: string[]) =>
    run(async () => {
      await apiPost(`${base}/characters`, { character_ids: characterIds });
      overview.refetch();
    });

  const endMembership = (character: OverviewCharacter) =>
    run(async () => {
      await apiDelete(`${base}/characters/${character.id}`);
      overview.refetch();
    });

  /** `path`: of the character or the opponent. */
  const changeHp = (path: string, id: string, change: { delta: number } | { temporary_hit_points: number }) =>
    run(async () => {
      const saved = await apiPatch<{ damage_taken: number | null; temporary_hit_points: number }>(`${path}/hp`, change);
      const withHp = <T extends OverviewEntry>(entry: T): T =>
        entry.id === id
          ? {
              ...entry,
              hp: {
                ...entry.hp,
                current: entry.hp.max - (saved.damage_taken ?? 0),
                temporary: saved.temporary_hit_points,
              },
            }
          : entry;
      // Shown at once; the reload of all sheets takes a moment longer.
      overview.setData(
        (prev) => prev && { ...prev, characters: prev.characters.map(withHp), opponents: prev.opponents.map(withHp) },
      );
      overview.refetch();
    });

  const addOpponents = (added: NewOpponents) =>
    run(async () => {
      await apiPost(`${base}/opponents`, added);
      setOpponentFilter('all');
      overview.refetch();
    });

  const updateOpponents = (opponentIds: string[], change: { state: OpponentState } | { encounter_id: string | null }) =>
    run(async () => {
      await apiPatch(`${base}/opponents`, { opponent_ids: opponentIds, ...change });
      overview.refetch();
    });

  const removeOpponent = (opponent: Opponent) =>
    run(async () => {
      await apiDelete(`${base}/opponents/${opponent.id}`);
      overview.refetch();
    });

  /** The dialog for its first opponents follows right away. */
  const createEncounter = (name: string) =>
    run(async () => {
      const created = await apiPost<Encounter>(`${base}/encounters`, { name });
      overview.setData((prev) => prev && { ...prev, encounters: [...prev.encounters, created] });
      overview.refetch();
      setDialog({ kind: 'add-opponents', encounterId: created.id });
    });

  const updateEncounter = (encounter: Encounter, change: { name: string } | { state: OpponentState }) =>
    run(async () => {
      await apiPatch(`${base}/encounters/${encounter.id}`, change);
      overview.refetch();
    });

  /** Ending a running fight forgets its turn order, so it asks first. */
  function setEncounterState(encounter: Encounter, state: OpponentState) {
    if (encounter.round > 0) setDialog({ kind: 'end-encounter', encounter, state });
    else updateEncounter(encounter, { state });
  }

  const showEncounter = (changed: Encounter) =>
    overview.setData(
      (prev) =>
        prev && { ...prev, encounters: prev.encounters.map((encounter) => (encounter.id === changed.id ? changed : encounter)) },
    );

  const deleteEncounter = (encounter: Encounter) =>
    run(async () => {
      await apiDelete(`${base}/encounters/${encounter.id}`);
      overview.refetch();
    });

  const running = data?.encounters.find((encounter) => encounter.round > 0);

  function jump(elementId: string) {
    setParam('view', null);
    // The opponent's row may be filtered out right now.
    setOpponentFilter('all');
    requestAnimationFrame(() => {
      const element = document.getElementById(elementId);
      if (!element) return;
      element.scrollIntoView({ behavior: 'smooth', block: 'center' });
      element.classList.add('search-hit');
      setTimeout(() => element.classList.remove('search-hit'), 1600);
    });
  }

  const addButton = (label: string) => (
    <button type="button" className="hp-btn confirm gm-head-btn" onClick={() => setDialog({ kind: 'add-characters' })}>
      {label}
    </button>
  );

  return (
    <div className="app gm">
      <RefreshStatus refreshing={overview.refreshing} failed={overview.refreshFailed} lastUpdated={overview.lastUpdated} />
      <header>
        <div className="brand">
          <div className="sigil">P</div>
          <div>
            <div className="title">GEFÄHRTENBUCH</div>
            <span className="subtitle">Spielleitung</span>
          </div>
        </div>
        <CampaignPicker
          campaigns={campaigns ?? []}
          current={current}
          onSelect={select}
          onRename={renameCampaign}
          onDelete={(campaign) => setDialog({ kind: 'delete-campaign', campaign })}
        />
        {data && <CampaignSearch overview={data} onJump={jump} />}
        {data && (
          <div className="gm-modes">
            <button type="button" className={fightMode ? '' : 'active'} aria-pressed={!fightMode} onClick={() => setParam('view', null)}>
              Übersicht
            </button>
            <button type="button" className={fightMode ? 'active' : running ? 'running' : ''} aria-pressed={fightMode} onClick={() => setParam('view', 'fight')}>
              {running ? `Kampf: Runde ${running.round}` : 'Kampf'}
            </button>
          </div>
        )}
        <div className="spacer" />
        <div className="header-actions">
          <button type="button" className="btn-outline" onClick={() => setDialog({ kind: 'new-campaign' })}>
            <span className="plus">+</span>
            Kampagne
          </button>
          <button type="button" className="btn-outline" onClick={() => setDialog({ kind: 'opponents' })}>NSC und Monster</button>
          <Link className="btn-outline" to="/">Charakterbogen</Link>
        </div>
      </header>

      {error && (
        <div className="gm-error" role="alert">
          <span className="gm-grow">{error}</span>
          <button type="button" className="gm-icon-btn light" aria-label="Meldung schließen" onClick={() => setError(null)}>✕</button>
        </div>
      )}

      {fightMode && data ? (
        <main className="gm-main gm-fight">
          <FightView
            key={data.id}
            overview={data}
            run={run}
            onChanged={overview.refetch}
            onEncounter={showEncounter}
            onAddEncounter={() => setDialog({ kind: 'new-encounter' })}
            onEncounterState={setEncounterState}
            onOpponentState={(opponent, state) => updateOpponents([opponent.id], { state })}
            onEditHp={({ entry, opponent }) =>
              setDialog(opponent ? { kind: 'opponent-hp', opponentId: entry.id } : { kind: 'hp', characterId: entry.id })
            }
          />
        </main>
      ) : (
        <main className="gm-main">
          <section className="panel">
            <div className="panel-head">
              <h2>Charaktere</h2>
              {data && data.characters.length > 0 && addButton('+ Charaktere')}
            </div>
            <div className="panel-body">
              {campaigns?.length === 0 && (
                <div className="gm-empty">
                  <p>Lege eine Kampagne an, um Charaktere auszuwählen.</p>
                  <button type="button" className="hp-btn confirm gm-head-btn" onClick={() => setDialog({ kind: 'new-campaign' })}>
                    Neue Kampagne
                  </button>
                </div>
              )}
              {!data && (current || (!campaigns && !error)) && (
                <p>{overview.error ? `Kampagne konnte nicht geladen werden: ${overview.error}` : 'Lade Kampagne …'}</p>
              )}
              {data && data.characters.length === 0 && (
                <div className="gm-empty">
                  <p>Wer spielt in dieser Kampagne mit?</p>
                  {addButton('Charaktere auswählen')}
                </div>
              )}
              {data && (
                <div className="gm-cards">
                  {data.characters.map((character) => (
                    <CharacterCard
                      key={character.id}
                      character={character}
                      onEditHp={() => setDialog({ kind: 'hp', characterId: character.id })}
                      onLeave={() => setDialog({ kind: 'leave', characterId: character.id })}
                    />
                  ))}
                </div>
              )}
              {data && data.formerCharacters.length > 0 && (
                <details className="gm-more">
                  <summary>Ehemalige ({data.formerCharacters.length})</summary>
                  {data.formerCharacters.map((character) => character.name).join(', ')}
                </details>
              )}
            </div>
          </section>
          {data && (
            <OpponentsPanel
              key={data.id}
              overview={data}
              filter={opponentFilter}
              onFilterChange={setOpponentFilter}
              onAddOpponents={(encounterId) => setDialog({ kind: 'add-opponents', encounterId })}
              onAddEncounter={() => setDialog({ kind: 'new-encounter' })}
              onRenameEncounter={(encounter) => setDialog({ kind: 'rename-encounter', encounter })}
              onDeleteEncounter={(encounter) => setDialog({ kind: 'delete-encounter', encounter })}
              onEncounterState={setEncounterState}
              onOpponentState={(opponent, state) => updateOpponents([opponent.id], { state })}
              onAssign={(opponentIds, encounterId) => updateOpponents(opponentIds, { encounter_id: encounterId })}
              onEditHp={(opponent) => setDialog({ kind: 'opponent-hp', opponentId: opponent.id })}
              onRemove={(opponent) => setDialog({ kind: 'remove-opponent', opponentId: opponent.id })}
            />
          )}
        </main>
      )}

      {dialog?.kind === 'new-campaign' && (
        <NameDialog
          title="Neue Kampagne"
          fieldLabel="Name der Kampagne"
          confirmLabel="Kampagne anlegen"
          onConfirm={createCampaign}
          onClose={closeDialog}
        />
      )}
      {dialog?.kind === 'delete-campaign' && (
        <ConfirmDialog
          title="Kampagne löschen"
          text={`„${dialog.campaign.name}“ löschen? Ihre Kämpfe und Gegner werden mit gelöscht. Die Charaktere bleiben erhalten, ihre Teilnahmen an dieser Kampagne nicht.`}
          confirmLabel="Löschen"
          onConfirm={() => deleteCampaign(dialog.campaign.id)}
          onClose={closeDialog}
        />
      )}
      {dialog?.kind === 'add-characters' && current && (
        <AddCharactersDialog campaignId={current.id} onAdd={addCharacters} onClose={closeDialog} />
      )}
      {dialog?.kind === 'opponents' && <OpponentsDialog onClose={closeDialog} />}
      {dialog?.kind === 'hp' && dialogCharacter && (
        <HpDialog character={dialogCharacter} onApply={(change) => changeHp(`/api/characters/${dialogCharacter.id}`, dialogCharacter.id, change)} onClose={closeDialog} />
      )}
      {dialog?.kind === 'opponent-hp' && dialogOpponent && (
        <HpDialog character={dialogOpponent} onApply={(change) => changeHp(`/api/occurrences/${dialogOpponent.id}`, dialogOpponent.id, change)} onClose={closeDialog} />
      )}
      {dialog?.kind === 'add-opponents' && data && (
        <AddOpponentsDialog
          key={dialog.encounterId}
          encounters={data.encounters}
          encounterId={dialog.encounterId}
          onAdd={addOpponents}
          onClose={closeDialog}
        />
      )}
      {dialog?.kind === 'remove-opponent' && dialogOpponent && (
        <ConfirmDialog
          title="Gegner entfernen"
          text={`${dialogOpponent.name} mit Schaden, Zuständen und Ausrüstung entfernen? Besiegte Gegner kannst du stattdessen auf „Erledigt“ setzen.`}
          confirmLabel="Entfernen"
          onConfirm={() => removeOpponent(dialogOpponent)}
          onClose={closeDialog}
        />
      )}
      {dialog?.kind === 'new-encounter' && (
        <NameDialog
          title="Neuer Kampf"
          fieldLabel="Name des Kampfes"
          confirmLabel="Anlegen"
          onConfirm={createEncounter}
          onClose={closeDialog}
        />
      )}
      {dialog?.kind === 'rename-encounter' && (
        <NameDialog
          title="Kampf umbenennen"
          fieldLabel="Name des Kampfes"
          confirmLabel="Speichern"
          initialName={dialog.encounter.name}
          onConfirm={(name) => updateEncounter(dialog.encounter, { name })}
          onClose={closeDialog}
        />
      )}
      {dialog?.kind === 'end-encounter' && (
        <ConfirmDialog
          title="Kampf beenden"
          text={`Alle Gegner in „${dialog.encounter.name}“ werden auf „${OPPONENT_STATE_LABELS[dialog.state]}“ gesetzt. Schaden und Zustände bleiben erhalten, Rundenzähler und Reihenfolge nicht.`}
          confirmLabel="Beenden"
          onConfirm={() => updateEncounter(dialog.encounter, { state: dialog.state })}
          onClose={closeDialog}
        />
      )}
      {dialog?.kind === 'delete-encounter' && (
        <ConfirmDialog
          title="Kampf löschen"
          text={`„${dialog.encounter.name}“ löschen? Seine Gegner bleiben ohne Kampf in der Kampagne.`}
          confirmLabel="Löschen"
          onConfirm={() => deleteEncounter(dialog.encounter)}
          onClose={closeDialog}
        />
      )}
      {dialog?.kind === 'leave' && dialogCharacter && (
        <ConfirmDialog
          title="Teilnahme beenden"
          text={`${dialogCharacter.name} aus der Kampagne nehmen? Trefferpunkte und Zustände bleiben am Charakter.`}
          confirmLabel="Beenden"
          onConfirm={() => endMembership(dialogCharacter)}
          onClose={closeDialog}
        />
      )}
    </div>
  );
}
