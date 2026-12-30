import { useEffect, useRef, useState } from 'react';
import { apiGet, hasPendingWrites } from '../api/client';
import { reuseUnchanged } from '../lib/reuseUnchanged';
import type { Character } from '../types/character';

const AUTO_REFRESH_MS = 10_000;
// A background request without an answer by then counts as failed, e.g. after the Wi-Fi dropped.
const BACKGROUND_TIMEOUT_MS = 20_000;

interface UseCharacterOptions {
  /** Reload every 10 seconds while the page is visible, so changes made on another device show up. */
  autoRefresh?: boolean;
}

interface UseCharacterResult {
  character: Character | null;
  setCharacter: React.Dispatch<React.SetStateAction<Character | null>>;
  loading: boolean;
  error: string | null;
  /** Re-fetches the character from the backend — for real (database-backed)
   *  characters, call this after a gear/slot mutation to pull the freshly
   *  computed sheet (armorClass, equipmentSlots, ...) instead of hand-patching
   *  local state. */
  refetch: () => void;
  /** The character already shown is being reloaded in the background. */
  refreshing: boolean;
  /** The last background reload failed; `character` is still the state of `lastUpdated`. */
  refreshFailed: boolean;
  lastUpdated: Date | null;
}

export function useCharacter(id: string, { autoRefresh = false }: UseCharacterOptions = {}): UseCharacterResult {
  const [character, setCharacter] = useState<Character | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshFailed, setRefreshFailed] = useState(false);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const requestRunningRef = useRef(false);
  // The id whose data `character` currently holds — tells a background refetch apart from a
  // first load / character switch.
  const loadedIdRef = useRef<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    requestRunningRef.current = false;

    if (!id) {
      // No character owned/selected (e.g. a freshly created user) — nothing to fetch.
      loadedIdRef.current = null;
      setCharacter(null);
      setLoading(false);
      setError(null);
      setRefreshing(false);
      setRefreshFailed(false);
      setLastUpdated(null);
      return;
    }

    // Only a first load (or a switch to another character) blanks the sheet behind the loading
    // screen. A refetch of the character already shown — after a mutation, or on window focus —
    // runs in the background: the current sheet stays mounted (scroll position, open panels and
    // dialogs survive) and is swapped for the fresh data once it arrives.
    const isBackgroundRefetch = loadedIdRef.current === id;
    if (!isBackgroundRefetch) {
      setLoading(true);
      setError(null);
      setRefreshFailed(false);
      setLastUpdated(null);
    }
    setRefreshing(isBackgroundRefetch);
    requestRunningRef.current = true;

    const controller = new AbortController();
    const timeout = isBackgroundRefetch ? setTimeout(() => controller.abort(), BACKGROUND_TIMEOUT_MS) : undefined;

    apiGet<Character>(`/api/characters/${id}`, controller.signal)
      .then((data) => {
        if (cancelled) return;
        loadedIdRef.current = id;
        // Unchanged parts keep their identity, so open forms aren't reset by a refresh.
        setCharacter((prev) => (isBackgroundRefetch ? reuseUnchanged(prev, data) : data));
        setError(null);
        setRefreshFailed(false);
        setLastUpdated(new Date());
      })
      .catch((err: Error) => {
        // A failed background refetch keeps showing the last good sheet rather than replacing
        // it with an error page (`refreshFailed` tells); only a failed first load surfaces the error.
        if (cancelled) return;
        if (isBackgroundRefetch) setRefreshFailed(true);
        else setError(err.message);
      })
      .finally(() => {
        clearTimeout(timeout);
        if (cancelled) return;
        requestRunningRef.current = false;
        setLoading(false);
        setRefreshing(false);
      });

    return () => {
      cancelled = true;
    };
  }, [id, reloadKey]);

  // Other tabs/devices can change this character (a companion's level follows its master's
  // changes server-side), so refetch whenever the page becomes visible or focused again.
  useEffect(() => {
    if (!id) return;
    function onVisible() {
      if (document.visibilityState === 'visible') setReloadKey((key) => key + 1);
    }
    window.addEventListener('focus', onVisible);
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      window.removeEventListener('focus', onVisible);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [id]);

  useEffect(() => {
    if (!id || !autoRefresh) return;
    const timer = setInterval(() => {
      if (document.visibilityState !== 'visible' || requestRunningRef.current || hasPendingWrites()) return;
      setReloadKey((key) => key + 1);
    }, AUTO_REFRESH_MS);
    return () => clearInterval(timer);
  }, [id, autoRefresh]);

  function refetch() {
    setReloadKey((key) => key + 1);
  }

  return { character, setCharacter, loading, error, refetch, refreshing, refreshFailed, lastUpdated };
}
