import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { createId } from '../lib/id';
import { apiDelete, apiPatch, apiPost, apiPut } from '../api/client';
import { useAppState } from '../state/AppStateContext';
import { useCharacter } from '../hooks/useCharacter';
import { useEffectsCatalog } from '../hooks/useEffectsCatalog';
import { useConditionsCatalog } from '../hooks/useConditionsCatalog';
import { useItemsCatalog } from '../hooks/useItemsCatalog';
import { useSpellsByClassCatalog } from '../hooks/useSpellsByClassCatalog';
import { Panel } from '../components/primitives/Panel';
import { AppHeader } from '../components/sheet/AppHeader';
import { CharacterHeader } from '../components/sheet/CharacterHeader';
import { CompanionBanner, CompanionSwitcher } from '../components/sheet/CompanionPanels';
import { RefreshStatus } from '../components/sheet/RefreshStatus';
import { formatClock } from '../lib/clock';
import { VitalsBar } from '../components/sheet/VitalsBar';
import { LanguagesLine } from '../components/sheet/LanguagesLine';
import { AbilityScores } from '../components/sheet/AbilityScores';
import { SavesAndCombat } from '../components/sheet/SavesAndCombat';
import { SheetTabs } from '../components/sheet/SheetTabs';
import { useWandSpellsCatalog } from '../hooks/useWandSpellsCatalog';
import { InventoryTabs } from '../components/sheet/InventoryTabs';
import { StatBlockSection } from '../components/sheet/StatBlockSection';
import { ActionsPanel } from '../components/sheet/ActionsPanel';
import { EffectsPanel, type TimeUnit } from '../components/sheet/EffectsPanel';
import { RealEffectsPanel, type ActivateEffectInput } from '../components/sheet/RealEffectsPanel';
import { ActivateEffectModal, type AvailableEntry } from '../components/sheet/ActivateEffectModal';
import { AbilityDamageModal, type AbilityDamageTotals } from '../components/sheet/AbilityDamageModal';
import { AfflictionDamageModal } from '../components/sheet/AfflictionDamageModal';
import { CustomAfflictionModal, type CustomAfflictionInput } from '../components/sheet/CustomAfflictionModal';
import { UseAbilityModal } from '../components/sheet/UseAbilityModal';
import { CastSpellModal } from '../components/sheet/CastSpellModal';
import { RestoreSpellModal } from '../components/sheet/RestoreSpellModal';
import { ItemDetailModal } from '../components/sheet/ItemDetailModal';
import type { AbilityScore, ActionOption, ActivatableRef, Coins, ConditionType, Effect, EffectsView, PreparedSpellRef } from '../types/character';
import type { SearchEntry } from '../search/types';
import { ROUNDS_PER_UNIT } from '../lib/time';
import { needsDamageRoll } from '../lib/affliction';
import { SOURCE_TYPE_ICONS } from '../lib/effectIcons';
import './CharacterSheetPage.css';

// The two mock sheet fixtures (`backend/app/main.py`'s CHARACTER_FIXTURES) have no
// backing database row — gear/slot mutations for them stay local-only (nothing to write to).
const FIXTURE_CHARACTER_IDS = new Set(['1', '2']);

// Aktionen-panel card tag by source type, for the activation modal opened via `handleActionClick`
// below — 'gear' never reaches this map (handled separately, no modal). Mirrors the tag each
// `sourceType` gets when picked from the Effekte panel's own picker (`RealEffectsPanel.tsx`).
const ACTIVATABLE_ACTION_TAGS: Record<NonNullable<ActionOption['sourceType']>, string> = {
  spell: 'Zauber',
  class_ability: 'Klassenfähigkeit',
  feat: 'Talent',
  gear: '',
};

export function CharacterSheetPage() {
  const { currentCharacterId, setCurrentCharacterId, nameOverrides, reloadCharacters } = useAppState();
  const isRealCharacter = !FIXTURE_CHARACTER_IDS.has(currentCharacterId);
  const {
    character: rawCharacter, setCharacter, loading, error, refetch, refreshing, refreshFailed, lastUpdated,
  } = useCharacter(currentCharacterId, { autoRefresh: isRealCharacter });
  const nameOverride = nameOverrides[currentCharacterId];
  const character = rawCharacter && nameOverride ? { ...rawCharacter, name: nameOverride } : rawCharacter;
  const { catalog: effectsCatalog, loading: catalogLoading, error: catalogError } = useEffectsCatalog();
  const { catalog: conditionsCatalog, loading: conditionsLoading, error: conditionsError } = useConditionsCatalog();
  const { catalog: itemsCatalog, loading: itemsLoading, error: itemsError } = useItemsCatalog();
  const { catalog: spellsByClassCatalog } = useSpellsByClassCatalog();
  const wandSpellCatalog = useWandSpellsCatalog() ?? [];
  const [skillsTab, setSkillsTab] = useState('skills');
  const [inventoryTab, setInventoryTab] = useState('inventory');
  const [itemDetailId, setItemDetailId] = useState<string | null>(null);
  const [pendingReveal, setPendingReveal] = useState<string | null>(null);
  const [gearError, setGearError] = useState<string | null>(null);
  const [hpError, setHpError] = useState<string | null>(null);
  const [effectError, setEffectError] = useState<string | null>(null);
  const [addingAffliction, setAddingAffliction] = useState(false);
  const [failedSaveEffectId, setFailedSaveEffectId] = useState<string | null>(null);
  const [editedAbilityDamage, setEditedAbilityDamage] = useState<AbilityScore | null>(null);
  const [spellError, setSpellError] = useState<string | null>(null);
  // Lifted out of RealEffectsPanel (same reason skillsTab/inventoryTab are lifted here): a
  // global-search jump to a catalog entry that the panel's own filter is currently hiding
  // needs to reset that filter first, same as jumping to a skill needs to switch tabs first.
  const [effectsSearch, setEffectsSearch] = useState('');
  const [effectsTypeFilter, setEffectsTypeFilter] = useState<ConditionType | ''>('');
  // Lifted out of RealEffectsPanel so ActionsPanel can trigger the same modal for a spell/class
  // ability action card, not just the Effekte panel's own picker.
  const [picked, setPicked] = useState<AvailableEntry | null>(null);
  // Aktionen-panel card for a discrete once-a-day class ability with no duration to track
  // (`ActionOption.usesRemainingToday`, e.g. Erneuerte Lebenskraft) — separate from `picked` above
  // since it opens `UseAbilityModal`, not `ActivateEffectModal`.
  const [usingAbility, setUsingAbility] = useState<ActionOption | null>(null);
  // Confirmation popup for the "Zauber" cast bar — clicking a prepared spell opens this instead of
  // casting immediately, showing components/description before the player commits.
  const [pendingCastSpell, setPendingCastSpell] = useState<{ grade: number; spell: PreparedSpellRef } | null>(null);
  const [pendingRestoreSpell, setPendingRestoreSpell] = useState<{ grade: number; spell: PreparedSpellRef } | null>(null);

  // Closes any open gear popover when clicking outside it (mirrors the mock's global click listener).
  useEffect(() => {
    function handleDocClick(event: MouseEvent) {
      document.querySelectorAll<HTMLDetailsElement>('.gear-edit[open], .gear-add[open]').forEach((details) => {
        if (!details.contains(event.target as Node)) details.removeAttribute('open');
      });
    }
    document.addEventListener('click', handleDocClick);
    return () => document.removeEventListener('click', handleDocClick);
  }, []);

  useEffect(() => {
    function handleKeydown(event: KeyboardEvent) {
      if (event.key === 'Escape') setItemDetailId(null);
    }
    document.addEventListener('keydown', handleKeydown);
    return () => document.removeEventListener('keydown', handleKeydown);
  }, []);

  useEffect(() => {
    if (!pendingReveal) return;
    const id = pendingReveal;
    const frame = requestAnimationFrame(() => {
      const el = document.getElementById(id);
      if (!el) return;
      el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      el.classList.remove('search-hit');
      void el.offsetWidth;
      el.classList.add('search-hit');
      setTimeout(() => el.classList.remove('search-hit'), 1600);
    });
    setPendingReveal(null);
    return () => cancelAnimationFrame(frame);
  }, [pendingReveal]);

  if (!currentCharacterId) {
    return (
      <div className="app">
        <AppHeader character={null} effects={null} conditionsCatalog={null} onJump={() => {}} />
        <div className="main" style={{ justifyContent: 'center' }}>
          <Panel title="Kein Charakter">
            <p style={{ marginBottom: 16 }}>Diesem Nutzer sind noch keine Charaktere zugeordnet.</p>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
              <Link className="btn-levelup" to="/create">+ Neuer Charakter</Link>
              <Link className="btn-levelup" to="/admin">Verwaltung</Link>
              <Link className="btn-levelup" to="/sl">Spielleitung</Link>
            </div>
          </Panel>
        </div>
      </div>
    );
  }

  if (loading || catalogLoading || conditionsLoading || itemsLoading) {
    return (
      <div className="app">
        <p style={{ color: '#e2d3ab', padding: 24 }}>Lade Charakter …</p>
      </div>
    );
  }

  if (error || catalogError || conditionsError || itemsError || !character || !effectsCatalog || !conditionsCatalog || !itemsCatalog) {
    return (
      <div className="app">
        <p style={{ color: '#e2d3ab', padding: 24 }}>
          Charakter konnte nicht geladen werden: {error ?? catalogError ?? conditionsError ?? itemsError}
        </p>
      </div>
    );
  }

  // Only meaningful for fixture characters — a real character's `effectsActive` is always `[]`
  // (see sheet.py), so this would otherwise list every mock catalog def as "available" and make
  // it falsely searchable/jumpable for a page that never renders those seals (RealEffectsPanel
  // renders instead of EffectsPanel there).
  const effectsView: EffectsView = isRealCharacter
    ? { effectsActive: [], effectsAvailable: [] }
    : {
        effectsActive: character.effectsActive,
        effectsAvailable: effectsCatalog.filter((def) => !character.effectsActive.some((active) => active.id === def.id)),
      };

  function handleJump(entry: SearchEntry) {
    if (entry.tabGroup === 'skills' && entry.tabKey) setSkillsTab(entry.tabKey);
    if (entry.tabGroup === 'inventory' && entry.tabKey) setInventoryTab(entry.tabKey);
    // A condition-catalog/activatable-spell/-ability hit lives inside RealEffectsPanel's own
    // search+type filter — reset it first so the target seal is actually in the DOM to scroll to,
    // same reasoning as switching skills/inventory tabs above.
    if (entry.id.startsWith('condition-catalog-') || entry.id.startsWith('activatable-')) {
      setEffectsSearch('');
      setEffectsTypeFilter('');
    }
    setPendingReveal(entry.id);
  }

  async function handleApplyHp(signedAmount: number) {
    if (!isRealCharacter) {
      setCharacter((prev) => {
        if (!prev) return prev;
        // Mirrors the backend's clamp (routers/characters.py's adjust_hp):
        // healing past hp.max is wasted, and damage bottoms out at -KO score
        // (PF1e RAW death threshold), not 0. Damage drains temporary HP
        // first, only spilling into current HP once that pool is empty;
        // healing never refills temporary HP.
        const conScore = prev.abilities.find((ability) => ability.key === 'KO')?.score ?? 0;
        let temporary = prev.hp.temporary;
        let amount = signedAmount;
        if (amount < 0) {
          const absorbed = Math.min(temporary, -amount);
          temporary -= absorbed;
          amount += absorbed;
        }
        const current = Math.max(-conScore, Math.min(prev.hp.max, prev.hp.current + amount));
        return { ...prev, hp: { ...prev.hp, current, temporary } };
      });
      return;
    }
    setHpError(null);
    try {
      await apiPatch(`/api/characters/${currentCharacterId}/hp`, { delta: signedAmount });
      refetch();
    } catch {
      setHpError('Trefferpunkte konnten nicht aktualisiert werden.');
    }
  }

  async function handleSetTempHp(amount: number) {
    if (!isRealCharacter) {
      setCharacter((prev) => (prev ? { ...prev, hp: { ...prev.hp, temporary: amount } } : prev));
      return;
    }
    setHpError(null);
    try {
      await apiPatch(`/api/characters/${currentCharacterId}/hp`, { temporary_hit_points: amount });
      refetch();
    } catch {
      setHpError('Temporäre Trefferpunkte konnten nicht aktualisiert werden.');
    }
  }

  // A new companion is a new character id: reload the user's list first so the id counts as a
  // valid selection, then open it.
  function handleCompanionCreated(id: string) {
    reloadCharacters();
    setCurrentCharacterId(id);
  }

  async function handleChangeAlignment(alignment: string | null) {
    setHpError(null);
    try {
      await apiPatch(`/api/characters/${currentCharacterId}/alignment`, { alignment });
      refetch();
    } catch {
      setHpError('Diese Gesinnung ist für die Klassen des Charakters nicht erlaubt.');
    }
  }

  async function handleAddGear(itemId: string, qty: number) {
    if (!isRealCharacter) {
      const item = itemsCatalog?.find((i) => i.id === itemId);
      if (!item) return;
      setCharacter((prev) => (prev ? { ...prev, gear: [...prev.gear, { id: createId(), name: item.name, qty }] } : prev));
      return;
    }
    setGearError(null);
    try {
      await apiPost(`/api/characters/${currentCharacterId}/gear`, { item_id: itemId, quantity: qty });
      refetch();
    } catch {
      setGearError('Gegenstand konnte nicht hinzugefügt werden.');
    }
  }

  async function handleSaveGear(id: string, qty: number) {
    if (!isRealCharacter) {
      setCharacter((prev) =>
        prev ? { ...prev, gear: prev.gear.map((item) => (item.id === id ? { ...item, qty } : item)) } : prev,
      );
      return;
    }
    setGearError(null);
    try {
      await apiPatch(`/api/characters/${currentCharacterId}/gear/${id}`, { quantity: qty });
      refetch();
    } catch {
      setGearError('Gegenstand konnte nicht gespeichert werden.');
    }
  }

  async function handleRemoveGear(id: string) {
    if (!isRealCharacter) {
      setCharacter((prev) => (prev ? { ...prev, gear: prev.gear.filter((item) => item.id !== id) } : prev));
      return;
    }
    setGearError(null);
    try {
      await apiDelete(`/api/characters/${currentCharacterId}/gear/${id}`);
      refetch();
    } catch {
      setGearError('Gegenstand konnte nicht entfernt werden.');
    }
  }

  async function handleSaveCoins(coins: Coins) {
    if (!isRealCharacter) return;
    setGearError(null);
    try {
      await apiPatch(`/api/characters/${currentCharacterId}/coins`, coins);
      refetch();
    } catch {
      setGearError('Münzen konnten nicht gespeichert werden.');
    }
  }

  async function handleWandRequest(call: () => Promise<unknown>, errorMessage: string) {
    if (!isRealCharacter) return;
    setGearError(null);
    try {
      await call();
      refetch();
    } catch {
      setGearError(errorMessage);
    }
  }

  const handleAddWand = (spellId: string) =>
    handleWandRequest(
      () => apiPost(`/api/characters/${currentCharacterId}/wands`, { spell_id: spellId }),
      'Zauberstab konnte nicht hinzugefügt werden.',
    );
  const handleUseWand = (id: string) =>
    handleWandRequest(
      () => apiPatch(`/api/characters/${currentCharacterId}/wands/${id}/use`),
      'Ladung konnte nicht verbraucht werden.',
    );
  const handleRemoveWand = (id: string) =>
    handleWandRequest(
      () => apiDelete(`/api/characters/${currentCharacterId}/wands/${id}`),
      'Zauberstab konnte nicht entfernt werden.',
    );

  async function handleSlotChange(key: string, value: string) {
    if (!isRealCharacter) {
      setCharacter((prev) =>
        prev
          ? { ...prev, equipmentSlots: prev.equipmentSlots.map((slot) => (slot.key === key ? { ...slot, selected: value } : slot)) }
          : prev,
      );
      return;
    }
    setGearError(null);
    try {
      await apiPut(`/api/characters/${currentCharacterId}/slots/${key}`, { item_id: value || null });
      refetch();
    } catch {
      setGearError('Ausrüstungsplatz konnte nicht geändert werden.');
    }
  }

  function handleRequestCastSpell(grade: number, spell: PreparedSpellRef) {
    setPendingCastSpell({ grade, spell });
  }

  async function handleConfirmCastSpell() {
    const pending = pendingCastSpell;
    setPendingCastSpell(null);
    if (!pending) return;
    const { grade, spell } = pending;

    if (!isRealCharacter) {
      setCharacter((prev) => {
        if (!prev) return prev;
        const spellsKnown = prev.spellsKnown.map((g) =>
          g.grade !== grade
            ? g
            : {
                ...g,
                spells: g.spells.map((s) => (s.key === spell.key ? { ...s, usedCount: s.usedCount + 1 } : s)),
              },
        );
        return { ...prev, spellsKnown };
      });
      return;
    }
    setSpellError(null);
    try {
      await apiPost(`/api/characters/${currentCharacterId}/spells/${spell.key}/cast`, {
        base_class_id: spell.baseClassId,
        slot_grade: grade,
      });
      refetch();
    } catch {
      setSpellError('Zauber konnte nicht gewirkt werden.');
    }
  }

  function handleRequestRestoreSpell(grade: number, spell: PreparedSpellRef) {
    setPendingRestoreSpell({ grade, spell });
  }

  async function handleConfirmRestoreSpell() {
    const pending = pendingRestoreSpell;
    setPendingRestoreSpell(null);
    if (!pending) return;
    const { grade, spell } = pending;

    if (!isRealCharacter) {
      // Mock characters never carry a Perle der Macht (`pearlsTotal` stays unset), so this branch
      // is unreachable in practice — kept for symmetry with `handleConfirmCastSpell`'s split.
      setCharacter((prev) => {
        if (!prev) return prev;
        const spellsKnown = prev.spellsKnown.map((g) =>
          g.grade !== grade
            ? g
            : {
                ...g,
                spells: g.spells.map((s) => (s.key === spell.key ? { ...s, usedCount: s.usedCount - 1 } : s)),
              },
        );
        return { ...prev, spellsKnown };
      });
      return;
    }
    setSpellError(null);
    try {
      await apiPost(`/api/characters/${currentCharacterId}/spells/${spell.key}/restore`, {
        base_class_id: spell.baseClassId,
        slot_grade: grade,
      });
      refetch();
    } catch {
      setSpellError('Zauber konnte nicht zurückgerufen werden.');
    }
  }

  async function handlePrepareSpell(grade: number, spellKey: string, baseClassId: string) {
    if (!isRealCharacter) {
      setCharacter((prev) => {
        if (!prev) return prev;
        const spellbook = prev.spellbook.map((g) => {
          if (g.grade !== grade) return g;
          const preparedTotal = g.spells.reduce((sum, s) => sum + s.preparedCount, 0);
          if (g.perDay != null && preparedTotal >= g.perDay) return g;
          return {
            ...g,
            spells: g.spells.map((s) => (s.key === spellKey ? { ...s, preparedCount: s.preparedCount + 1 } : s)),
          };
        });
        return { ...prev, spellbook };
      });
      return;
    }
    setSpellError(null);
    try {
      await apiPost(`/api/characters/${currentCharacterId}/spells/${spellKey}/prepare`, {
        base_class_id: baseClassId,
        slot_grade: grade,
      });
      refetch();
    } catch {
      setSpellError('Zauber konnte nicht vorbereitet werden.');
    }
  }

  async function handleUnprepareSpell(grade: number, spellKey: string, baseClassId: string) {
    if (!isRealCharacter) {
      setCharacter((prev) => {
        if (!prev) return prev;
        const spellbook = prev.spellbook.map((g) => {
          if (g.grade !== grade) return g;
          const target = g.spells.find((s) => s.key === spellKey);
          if (!target || target.preparedCount <= target.usedCount) return g;
          return {
            ...g,
            spells: g.spells.map((s) => (s.key === spellKey ? { ...s, preparedCount: s.preparedCount - 1 } : s)),
          };
        });
        return { ...prev, spellbook };
      });
      return;
    }
    setSpellError(null);
    try {
      await apiDelete(
        `/api/characters/${currentCharacterId}/spells/${spellKey}/prepare?base_class_id=${baseClassId}&slot_grade=${grade}`,
      );
      refetch();
    } catch {
      setSpellError('Vorbereitung konnte nicht entfernt werden.');
    }
  }

  function handleAdvanceTime(unit: TimeUnit) {
    setCharacter((prev) => {
      if (!prev) return prev;
      const roundsElapsed = ROUNDS_PER_UNIT[unit];
      const stillActive: Effect[] = [];

      for (const effect of prev.effectsActive) {
        if (effect.durationRounds == null) {
          // "Bis Rast" effects only clear on an actual rest — a full day tick implies one,
          // shorter ticks don't.
          if (unit === 'day') continue;
          stillActive.push(effect);
          continue;
        }
        const remaining = effect.durationRounds - roundsElapsed;
        if (remaining <= 0) continue;
        stillActive.push({ ...effect, durationRounds: remaining, durationLabel: `${remaining} ${remaining === 1 ? 'Runde' : 'Runden'}` });
      }

      // "+1 Tag" clears all spell preparations outright, not just cast/used state — matches the
      // real backend's `reset_spell_preparations` (requirements_v2.md §2.2: prepared spells reset
      // along with consumed ones, so a new day means re-preparing from scratch).
      const spellbook =
        unit === 'day'
          ? prev.spellbook.map((g) => ({
              ...g,
              spells: g.spells.map((s) => ({ ...s, preparedCount: 0, usedCount: 0 })),
            }))
          : prev.spellbook;
      const spellsKnown = unit === 'day' ? prev.spellsKnown.map((g) => ({ ...g, spells: [] })) : prev.spellsKnown;

      return { ...prev, effectsActive: stillActive, spellbook, spellsKnown };
    });
  }

  /** Kurze Rast: clears spell preparations and "bis Rast" effects without advancing any round
   *  counters, unlike "+1 Tag" which also ticks timed effects down (Requirement: rest vs. day-tick
   *  need to be distinguishable — see todos.md). */
  function handleShortRest() {
    setCharacter((prev) => {
      if (!prev) return prev;
      const effectsActive = prev.effectsActive.filter((effect) => effect.durationRounds !== null);
      const spellbook = prev.spellbook.map((g) => ({
        ...g,
        spells: g.spells.map((s) => ({ ...s, preparedCount: 0, usedCount: 0 })),
      }));
      const spellsKnown = prev.spellsKnown.map((g) => ({ ...g, spells: [] }));
      return { ...prev, effectsActive, spellbook, spellsKnown };
    });
  }

  function handleActivateEffect(defId: string) {
    const def = effectsCatalog?.find((d) => d.id === defId);
    if (!def) return;
    setCharacter((prev) => {
      if (!prev) return prev;
      const effect: Effect = {
        id: createId(),
        icon: def.icon,
        amount: def.amount,
        name: def.name,
        detail: def.detail,
        variant: 'buff',
        active: true,
        durationRounds: null,
        durationLabel: 'bis Rast',
      };
      return { ...prev, effectsActive: [...prev.effectsActive, effect] };
    });
  }

  function handleRemoveActiveEffect(effectId: string) {
    setCharacter((prev) => (prev ? { ...prev, effectsActive: prev.effectsActive.filter((e) => e.id !== effectId) } : prev));
  }

  function handleAddCustomEffect(name: string, rounds: number | null) {
    setCharacter((prev) => {
      if (!prev) return prev;
      const effect: Effect = {
        id: createId(),
        icon: '✦',
        amount: '',
        name,
        detail: 'Eigener Zustand',
        variant: 'neutral',
        active: true,
        durationRounds: rounds,
        durationLabel: rounds != null ? `${rounds} ${rounds === 1 ? 'Runde' : 'Runden'}` : 'bis Rast',
      };
      return { ...prev, effectsActive: [...prev.effectsActive, effect] };
    });
  }

  // Real catalog spell now (picked via `Spellbook.tsx`'s dropdown, backed by `/api/spells-by-class`
  // — see `useSpellsByClassCatalog`), so a real character calls the real `POST .../spellbook`
  // endpoint; a mock character (no backing DB row, `FIXTURE_CHARACTER_IDS`) still only gets a
  // local-state preview row, same as this page's other spell handlers.
  async function handleAddSpellToBook(grade: number, baseClassId: string, spellId: string, name: string) {
    if (!isRealCharacter) {
      setCharacter((prev) => {
        if (!prev) return prev;
        const spellbook = prev.spellbook.map((g) =>
          g.grade !== grade
            ? g
            : {
                ...g,
                spells: [
                  ...g.spells,
                  {
                    key: spellId || createId(),
                    name,
                    baseClassId,
                    preparedCount: 0,
                    usedCount: 0,
                    description: '',
                    components: null,
                    range: null,
                    savingThrow: null,
                    school: null,
                    castingTime: null,
                    target: null,
                    duration: null,
                    spellResistance: null,
                  },
                ],
              },
        );
        return { ...prev, spellbook };
      });
      return;
    }
    setSpellError(null);
    try {
      await apiPost(`/api/characters/${currentCharacterId}/spellbook`, { base_class_id: baseClassId, spell_id: spellId });
      refetch();
    } catch {
      setSpellError('Zauber konnte nicht ins Zauberbuch aufgenommen werden.');
    }
  }

  async function handleRemoveSpellFromBook(grade: number, spellKey: string) {
    if (!isRealCharacter) {
      setCharacter((prev) => {
        if (!prev) return prev;
        const spellbook = prev.spellbook.map((g) =>
          g.grade !== grade ? g : { ...g, spells: g.spells.filter((s) => s.key !== spellKey) },
        );
        return { ...prev, spellbook };
      });
      return;
    }
    setSpellError(null);
    try {
      await apiDelete(`/api/characters/${currentCharacterId}/spellbook/${spellKey}`);
      refetch();
    } catch {
      setSpellError('Zauber konnte nicht aus dem Zauberbuch entfernt werden.');
    }
  }

  async function handleActivateRealEffect(input: ActivateEffectInput) {
    setEffectError(null);
    try {
      await apiPost(`/api/characters/${currentCharacterId}/effects`, {
        source_type: input.sourceType,
        source_id: input.sourceId,
        level: input.level,
        incubation_remaining: input.incubationRemaining,
        duration_remaining: input.durationRemaining,
        frequency_rounds: input.frequencyRounds,
        successes_required: input.successesRequired,
        target_item_id: input.targetItemId,
        option_ids: input.optionIds,
        form_spell_id: input.formSpellId,
        creature_id: input.creatureId,
      });
      refetch();
    } catch {
      setEffectError('Effekt konnte nicht aktiviert werden.');
    }
  }

  function handleActivateAndClose(input: ActivateEffectInput) {
    handleActivateRealEffect(input);
    setPicked(null);
  }

  // Aktionen-panel cards route to one of two existing flows: spell/class-ability/feat entries open
  // the same activation modal the Effekte panel's own picker uses; gear entries have no player-
  // supplied values to ask for, so they fire straight through to the use/toggle endpoint (backend
  // `sheet.py`'s `_build_actions` already decided which of the two per entry via `gearActionKind`).
  function handleActionClick(action: ActionOption) {
    if (!action.sourceType || !action.sourceId) return; // mock/fixture card, never wired
    if (action.sourceType === 'gear') {
      handleGearAction(action.sourceId, action.gearActionKind ?? 'use');
      return;
    }
    if (action.usesRemainingToday != null) {
      if (action.usesRemainingToday <= 0) return; // card should already be disabled, belt and suspenders
      setUsingAbility(action);
      return;
    }
    setPicked({
      domId: `action-${action.id}`,
      sourceType: action.sourceType,
      sourceId: action.sourceId,
      name: action.name,
      description: action.description,
      icon: action.icon,
      tag: ACTIVATABLE_ACTION_TAGS[action.sourceType],
      defaultDurationRounds: action.defaultDurationRounds,
      options: action.options,
      optionLimit: action.optionLimit,
      formChoices: action.formChoices,
    });
  }

  // "Bonus" row in the Zauber tab (`SheetTabs.tsx`) — a race-granted at-will spell-like ability
  // (e.g. Elf's Lichtbringer/Licht, backend `character.activatableSpells`), shown alongside the
  // character's real known/prepared spells instead of only in the Effekte panel's own picker, since
  // a player has no reason to expect a spell they have to live outside the spell list. Same
  // `AvailableEntry` shape and activation modal `RealEffectsPanel`'s own spell entries already use
  // (`POST .../effects`, no slot cost) — this is just a second entry point into that same flow.
  function handleActivateRacialSpell(spell: ActivatableRef) {
    setPicked({
      domId: `spell-bonus-${spell.key}`,
      sourceType: 'spell',
      sourceId: spell.key,
      name: spell.name,
      icon: SOURCE_TYPE_ICONS.spell,
      tag: 'Zauber',
      durationRoundsPerLevel: spell.durationRoundsPerLevel,
    });
  }

  async function handleGearAction(itemId: string, kind: 'use' | 'toggle') {
    if (!isRealCharacter) return;
    setEffectError(null);
    try {
      await apiPatch(`/api/characters/${currentCharacterId}/gear/${itemId}/${kind}`);
      refetch();
    } catch {
      setEffectError('Aktion konnte nicht ausgeführt werden.');
    }
  }

  async function handleConfirmUseAbility() {
    const action = usingAbility;
    setUsingAbility(null);
    if (!action?.sourceId || !isRealCharacter) return;
    setEffectError(null);
    try {
      await apiPatch(`/api/characters/${currentCharacterId}/class-abilities/${action.sourceId}/use`);
      refetch();
    } catch {
      setEffectError('Aktion konnte nicht ausgeführt werden.');
    }
  }

  async function handleRemoveRealEffect(effectId: string) {
    setEffectError(null);
    try {
      await apiDelete(`/api/characters/${currentCharacterId}/effects/${effectId}`);
      refetch();
    } catch {
      setEffectError('Effekt konnte nicht entfernt werden.');
    }
  }

  async function handleSaveResult(effectId: string, success: boolean, damageAmount?: number) {
    const effect = character?.activeEffects.find((entry) => entry.id === effectId);
    if (!success && damageAmount === undefined && effect && needsDamageRoll(effect)) {
      setFailedSaveEffectId(effectId);
      return;
    }
    setFailedSaveEffectId(null);
    setEffectError(null);
    try {
      await apiPost(`/api/characters/${currentCharacterId}/effects/${effectId}/save-result`, {
        success,
        damage_amount: damageAmount ?? null,
      });
      refetch();
    } catch {
      setEffectError('Rettungswurf-Ergebnis konnte nicht gespeichert werden.');
    }
  }

  async function handleAddCustomAffliction(input: CustomAfflictionInput) {
    setAddingAffliction(false);
    setEffectError(null);
    try {
      await apiPost(`/api/characters/${currentCharacterId}/afflictions`, input);
      refetch();
    } catch {
      setEffectError('Gift/Krankheit konnte nicht hinzugefügt werden.');
    }
  }

  async function handleSaveAbilityDamage(ability: AbilityScore, totals: AbilityDamageTotals) {
    setEditedAbilityDamage(null);
    setEffectError(null);
    try {
      for (const kind of ['damage', 'drain'] as const) {
        if (totals[kind] === (ability.damageByKind?.[kind] ?? 0)) continue;
        await apiPut(`/api/characters/${currentCharacterId}/ability-damage`, {
          ability: ability.key,
          kind,
          amount: totals[kind],
        });
      }
    } catch {
      setEffectError('Attributsschaden konnte nicht gespeichert werden.');
    }
    refetch();
  }

  async function handleAdvanceRealTime(unit: TimeUnit) {
    setEffectError(null);
    try {
      await apiPost(`/api/characters/${currentCharacterId}/advance-time`, { unit });
      refetch();
    } catch {
      setEffectError('Zeit konnte nicht vorangeschritten werden.');
    }
  }

  async function handleSaveItemDetail(
    id: string,
    enhancement: string,
    isMasterwork: boolean,
    properties: string[],
    materialId: string | null,
  ) {
    if (!isRealCharacter) {
      setCharacter((prev) =>
        prev
          ? { ...prev, gear: prev.gear.map((item) => (item.id === id ? { ...item, enhancement, isMasterwork, properties } : item)) }
          : prev,
      );
      return;
    }
    setGearError(null);
    try {
      await apiPatch(`/api/characters/${currentCharacterId}/gear/${id}`, {
        enhancement: parseInt(enhancement, 10) || 0,
        is_masterwork: isMasterwork,
        properties,
        material_id: materialId,
      });
      refetch();
    } catch {
      setGearError('Gegenstand konnte nicht gespeichert werden.');
    }
  }

  const failedSaveEffect = character.activeEffects?.find((entry) => entry.id === failedSaveEffectId);

  return (
    <div className="app">
      <RefreshStatus refreshing={refreshing} failed={refreshFailed} lastUpdated={lastUpdated} />
      <AppHeader character={character} effects={effectsView} conditionsCatalog={conditionsCatalog} onJump={handleJump} />

      <div className="main">
        <Panel title="Charakter" hint={`Stufe ${character.level} · ${character.className}${lastUpdated ? ` · Stand: ${formatClock(lastUpdated)}` : ''}`}>
          <CompanionSwitcher character={character} onOpen={setCurrentCharacterId} />
          <CharacterHeader
            character={character}
            onChangeAlignment={isRealCharacter && character.kind !== 'companion' ? handleChangeAlignment : undefined}
          />
          <CompanionBanner character={character} onChanged={refetch} />
          <VitalsBar character={character} onApplyHp={handleApplyHp} onSetTempHp={handleSetTempHp}>
            {isRealCharacter && character.kind !== 'companion' && (
              <LanguagesLine characterId={currentCharacterId} refreshKey={lastUpdated} />
            )}
          </VitalsBar>
          {hpError && <p style={{ color: '#e29a9a' }}>{hpError}</p>}

          <div className="section-label">Attribute</div>
          <AbilityScores
            abilities={character.abilities}
            onEditDamage={isRealCharacter ? setEditedAbilityDamage : undefined}
          />

          <SavesAndCombat saves={character.saves} combat={character.combat} weaponAttacks={character.weaponAttacks} />

          {character.role === 'monster' && <StatBlockSection key={character.id} characterId={character.id} onChanged={refetch} />}

          <SheetTabs
            character={character}
            activeTab={skillsTab}
            onTabChange={setSkillsTab}
            onCastSpell={handleRequestCastSpell}
            onRestoreSpell={handleRequestRestoreSpell}
            onActivateSpell={handleActivateRacialSpell}
            onOpenCharacter={setCurrentCharacterId}
            onCompanionCreated={handleCompanionCreated}
          />
          {spellError && <p style={{ color: '#e29a9a' }}>{spellError}</p>}

          {gearError && <p style={{ color: '#e29a9a' }}>{gearError}</p>}
          <InventoryTabs
            character={character}
            itemsCatalog={itemsCatalog}
            spellsByClass={spellsByClassCatalog}
            activeTab={inventoryTab}
            onTabChange={setInventoryTab}
            onAddGear={handleAddGear}
            onSaveCoins={handleSaveCoins}
            onSaveGear={handleSaveGear}
            onRemoveGear={handleRemoveGear}
            onOpenItemDetail={setItemDetailId}
            wandSpellCatalog={wandSpellCatalog}
            onAddWand={handleAddWand}
            onUseWand={handleUseWand}
            onRemoveWand={handleRemoveWand}
            onSlotChange={handleSlotChange}
            onPrepareSpell={handlePrepareSpell}
            onUnprepareSpell={handleUnprepareSpell}
            onAddSpellToBook={handleAddSpellToBook}
            onRemoveSpellFromBook={handleRemoveSpellFromBook}
          />
        </Panel>

        <div className="right-col">
          <ActionsPanel actions={character.actions} roundLabel={character.roundLabel} onActionClick={handleActionClick} />
          {effectError && <p style={{ color: '#e29a9a' }}>{effectError}</p>}
          {isRealCharacter ? (
            <RealEffectsPanel
              activeEffects={character.activeEffects}
              conditionsCatalog={conditionsCatalog}
              activatableSpells={character.activatableSpells}
              activatableClassAbilities={character.activatableClassAbilities}
              activatableFeats={character.activatableFeats}
              externalClassAbilities={character.externalClassAbilities}
              externalSpells={character.externalSpells}
              search={effectsSearch}
              onSearchChange={setEffectsSearch}
              typeFilter={effectsTypeFilter}
              onTypeFilterChange={setEffectsTypeFilter}
              onAdvanceTime={handleAdvanceRealTime}
              onPick={setPicked}
              onRemove={handleRemoveRealEffect}
              onSaveResult={handleSaveResult}
              onAddCustomAffliction={() => setAddingAffliction(true)}
            />
          ) : (
            <EffectsPanel
              effectsActive={effectsView.effectsActive}
              effectsAvailable={effectsView.effectsAvailable}
              onAdvanceTime={handleAdvanceTime}
              onShortRest={handleShortRest}
              onActivateEffect={handleActivateEffect}
              onRemoveEffect={handleRemoveActiveEffect}
              onAddCustomEffect={handleAddCustomEffect}
            />
          )}
        </div>
      </div>

      <ItemDetailModal
        item={character.gear.find((item) => item.id === itemDetailId) ?? null}
        onClose={() => setItemDetailId(null)}
        onSave={handleSaveItemDetail}
      />

      <ActivateEffectModal
        entry={picked}
        characterLevel={character.level}
        gear={character.gear}
        onCancel={() => setPicked(null)}
        onActivate={handleActivateAndClose}
      />

      {addingAffliction && (
        <CustomAfflictionModal
          abilities={character.abilities}
          onCancel={() => setAddingAffliction(false)}
          onAdd={handleAddCustomAffliction}
        />
      )}

      {failedSaveEffect && (
        <AfflictionDamageModal
          effect={failedSaveEffect}
          onCancel={() => setFailedSaveEffectId(null)}
          onConfirm={(amount) => handleSaveResult(failedSaveEffect.id, false, amount)}
        />
      )}

      {editedAbilityDamage && (
        <AbilityDamageModal
          ability={editedAbilityDamage}
          onCancel={() => setEditedAbilityDamage(null)}
          onSave={(totals) => handleSaveAbilityDamage(editedAbilityDamage, totals)}
        />
      )}

      <UseAbilityModal
        entry={
          usingAbility && usingAbility.sourceId
            ? {
                sourceId: usingAbility.sourceId,
                name: usingAbility.name,
                description: usingAbility.description,
                icon: usingAbility.icon,
                usesRemainingToday: usingAbility.usesRemainingToday ?? 0,
                usesPerDay: usingAbility.usesPerDay ?? 0,
                dc: usingAbility.dc,
              }
            : null
        }
        onCancel={() => setUsingAbility(null)}
        onConfirm={handleConfirmUseAbility}
      />

      <CastSpellModal
        entry={
          pendingCastSpell
            ? {
                name: pendingCastSpell.spell.name,
                description: pendingCastSpell.spell.description,
                components: pendingCastSpell.spell.components,
                school: pendingCastSpell.spell.school,
                castingTime: pendingCastSpell.spell.castingTime,
                range: pendingCastSpell.spell.range,
                target: pendingCastSpell.spell.target,
                duration: pendingCastSpell.spell.duration,
                savingThrow: pendingCastSpell.spell.savingThrow,
                spellResistance: pendingCastSpell.spell.spellResistance,
                dc: pendingCastSpell.spell.dc,
                remaining: pendingCastSpell.spell.preparedCount - pendingCastSpell.spell.usedCount,
                preparedCount: pendingCastSpell.spell.preparedCount,
              }
            : null
        }
        onCancel={() => setPendingCastSpell(null)}
        onConfirm={handleConfirmCastSpell}
      />

      <RestoreSpellModal
        entry={
          pendingRestoreSpell
            ? {
                name: pendingRestoreSpell.spell.name,
                pearlsAvailable:
                  character.spellsKnown.find((g) => g.grade === pendingRestoreSpell.grade)?.pearlsAvailable ?? 0,
                pearlsTotal:
                  character.spellsKnown.find((g) => g.grade === pendingRestoreSpell.grade)?.pearlsTotal ?? 0,
              }
            : null
        }
        onCancel={() => setPendingRestoreSpell(null)}
        onConfirm={handleConfirmRestoreSpell}
      />
    </div>
  );
}
