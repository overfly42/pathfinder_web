function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

/** `next`, but with every part that equals its counterpart in `prev` replaced by the `prev`
 *  object itself (JSON data only). Lets a background refresh hand unchanged objects to
 *  components as the same reference, so forms that re-seed from a prop (`ItemDetailModal`,
 *  `CoinPurse`) keep what the player is typing. Array entries are matched by `id` if they have
 *  one, otherwise by position. */
export function reuseUnchanged<T>(prev: unknown, next: T): T {
  if (Object.is(prev, next)) return next;

  if (Array.isArray(prev) && Array.isArray(next)) {
    const prevById = new Map(prev.filter((entry) => isRecord(entry) && 'id' in entry).map((entry) => [entry.id, entry]));
    const merged = next.map((entry, index) =>
      reuseUnchanged(isRecord(entry) && 'id' in entry ? prevById.get(entry.id) : prev[index], entry),
    );
    const same = merged.length === prev.length && merged.every((entry, index) => Object.is(entry, prev[index]));
    return (same ? prev : merged) as T;
  }

  if (isRecord(prev) && isRecord(next)) {
    const keys = Object.keys(next);
    const merged: Record<string, unknown> = {};
    for (const key of keys) merged[key] = reuseUnchanged(prev[key], next[key]);
    const same =
      keys.length === Object.keys(prev).length && keys.every((key) => key in prev && Object.is(merged[key], prev[key]));
    return (same ? prev : merged) as T;
  }

  return next;
}
