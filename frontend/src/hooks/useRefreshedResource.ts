import { useEffect, useRef, useState } from 'react';
import { apiGet, hasPendingWrites } from '../api/client';
import { reuseUnchanged } from '../lib/reuseUnchanged';

const AUTO_REFRESH_MS = 10_000;
// A background request without an answer by then counts as failed, e.g. after the Wi-Fi dropped.
const BACKGROUND_TIMEOUT_MS = 20_000;

interface RefreshedResourceOptions {
  /** Reload every 10 seconds while the page is visible, so changes made on another device show up. */
  autoRefresh?: boolean;
}

interface RefreshedResource<T> {
  data: T | null;
  setData: React.Dispatch<React.SetStateAction<T | null>>;
  loading: boolean;
  error: string | null;
  /** Loads the resource again, in the background. */
  refetch: () => void;
  /** The data already shown is being reloaded in the background. */
  refreshing: boolean;
  /** The last background reload failed; `data` is still the state of `lastUpdated`. */
  refreshFailed: boolean;
  lastUpdated: Date | null;
}

/** Loads `path` (`null` = nothing to load) and keeps it up to date: on window focus and, with
 *  `autoRefresh`, every 10 seconds. */
export function useRefreshedResource<T>(
  path: string | null,
  { autoRefresh = false }: RefreshedResourceOptions = {},
): RefreshedResource<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshFailed, setRefreshFailed] = useState(false);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const requestRunningRef = useRef(false);
  // The path `data` was loaded from — tells a background refetch apart from a first load or a
  // switch to another path.
  const loadedPathRef = useRef<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    requestRunningRef.current = false;

    if (!path) {
      // Nothing to load, e.g. no character selected yet.
      loadedPathRef.current = null;
      setData(null);
      setLoading(false);
      setError(null);
      setRefreshing(false);
      setRefreshFailed(false);
      setLastUpdated(null);
      return;
    }

    // Only a first load (or a switch to another path) counts as `loading`. A refetch of what is
    // already shown — after a mutation, or on window focus — runs in the background: the page
    // stays mounted (scroll position, open panels and dialogs survive) and gets the fresh data
    // once it arrives.
    const isBackgroundRefetch = loadedPathRef.current === path;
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

    apiGet<T>(path, controller.signal)
      .then((fresh) => {
        if (cancelled) return;
        loadedPathRef.current = path;
        // Unchanged parts keep their identity, so open forms aren't reset by a refresh.
        setData((prev) => (isBackgroundRefetch ? reuseUnchanged(prev, fresh) : fresh));
        setError(null);
        setRefreshFailed(false);
        setLastUpdated(new Date());
      })
      .catch((err: Error) => {
        // A failed background refetch keeps showing the last good data rather than replacing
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
  }, [path, reloadKey]);

  // Other tabs/devices can change the data (a companion's level follows its master's changes
  // server-side), so refetch whenever the page becomes visible or focused again.
  useEffect(() => {
    if (!path) return;
    function onVisible() {
      if (document.visibilityState === 'visible') setReloadKey((key) => key + 1);
    }
    window.addEventListener('focus', onVisible);
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      window.removeEventListener('focus', onVisible);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [path]);

  useEffect(() => {
    if (!path || !autoRefresh) return;
    const timer = setInterval(() => {
      if (document.visibilityState !== 'visible' || requestRunningRef.current || hasPendingWrites()) return;
      setReloadKey((key) => key + 1);
    }, AUTO_REFRESH_MS);
    return () => clearInterval(timer);
  }, [path, autoRefresh]);

  function refetch() {
    setReloadKey((key) => key + 1);
  }

  return { data, setData, loading, error, refetch, refreshing, refreshFailed, lastUpdated };
}
