import { useEffect, useRef, useState } from 'react';
import { apiGet } from '../api/client';
import type { Character } from '../types/character';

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
}

export function useCharacter(id: string): UseCharacterResult {
  const [character, setCharacter] = useState<Character | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  // The id whose data `character` currently holds — tells a background refetch apart from a
  // first load / character switch.
  const loadedIdRef = useRef<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    if (!id) {
      // No character owned/selected (e.g. a freshly created user) — nothing to fetch.
      loadedIdRef.current = null;
      setCharacter(null);
      setLoading(false);
      setError(null);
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
    }

    apiGet<Character>(`/api/characters/${id}`)
      .then((data) => {
        if (cancelled) return;
        loadedIdRef.current = id;
        setCharacter(data);
        setError(null);
      })
      .catch((err: Error) => {
        // A failed background refetch keeps showing the last good sheet rather than replacing
        // it with an error page; only a failed first load surfaces the error.
        if (!cancelled && !isBackgroundRefetch) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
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

  function refetch() {
    setReloadKey((key) => key + 1);
  }

  return { character, setCharacter, loading, error, refetch };
}
