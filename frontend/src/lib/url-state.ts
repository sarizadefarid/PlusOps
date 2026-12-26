import { useState } from "react";
import { rangeBounds, type RangeKey } from "@/lib/format";

/**
 * A URL parameter restricted to known values: anything else (a typo, an old
 * link, a hand-edited URL) falls back to `fallback` instead of reaching the
 * backend as an invalid filter.
 */
export function oneOf<T extends string>(
  value: string | null,
  allowed: readonly T[],
  fallback: T,
): T {
  return value !== null && (allowed as readonly string[]).includes(value) ? (value as T) : fallback;
}

const RANGE_KEYS: readonly RangeKey[] = ["24h", "7d", "30d"];

/** A `period` URL parameter: a known range key, or "" (any time) for anything else. */
export function parsePeriod(value: string | null): RangeKey | "" {
  return oneOf<RangeKey | "">(value, RANGE_KEYS, "");
}

/**
 * Absolute bounds for a relative period taken from the URL. They are fixed
 * when the period changes (so the query key stays stable while the page is
 * open) and follow the URL however it changes: a filter, Back/Forward, a
 * sidebar link or a link from search.
 */
export function usePeriodBounds(period: RangeKey | "") {
  const [state, setState] = useState(() => ({
    period,
    bounds: period ? rangeBounds(period, Date.now()) : null,
  }));
  if (state.period !== period) {
    // Adjusting state while rendering: React re-renders before committing.
    const next = { period, bounds: period ? rangeBounds(period, Date.now()) : null };
    setState(next);
    return next.bounds;
  }
  return state.bounds;
}

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** A UUID URL parameter (object ids), or "" when missing or malformed. */
export function uuidParam(value: string | null): string {
  return value && UUID_RE.test(value) ? value : "";
}
