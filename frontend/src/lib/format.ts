import { format, formatDistanceToNowStrict, isValid, parseISO } from "date-fns";

function toDate(value: string | null | undefined): Date | null {
  if (!value) return null;
  const date = parseISO(value);
  return isValid(date) ? date : null;
}

/** "Dec 24, 14:05" in the browser's time zone; "—" when empty. */
export function formatDateTime(value: string | null | undefined): string {
  const date = toDate(value);
  return date ? format(date, "MMM d, HH:mm") : "—";
}

export function formatDate(value: string | null | undefined): string {
  const date = toDate(value);
  return date ? format(date, "MMM d, yyyy") : "—";
}

/** "5 minutes ago"; "—" when empty. */
export function timeAgo(value: string | null | undefined): string {
  const date = toDate(value);
  return date ? `${formatDistanceToNowStrict(date)} ago` : "—";
}

export function formatNumber(value: number | null | undefined): string {
  return typeof value === "number" ? value.toLocaleString() : "—";
}

export function titleCase(value: string): string {
  return value.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}

export type RangeKey = "24h" | "7d" | "30d";
export const rangeOptions: { value: RangeKey; label: string }[] = [
  { value: "24h", label: "24 hours" },
  { value: "7d", label: "7 days" },
  { value: "30d", label: "30 days" },
];
const rangeMs: Record<RangeKey, number> = {
  "24h": 24 * 3_600_000,
  "7d": 7 * 86_400_000,
  "30d": 30 * 86_400_000,
};

/**
 * [start, end) ISO timestamps covering `now`. The end is rounded up to the
 * next minute so query keys stay stable between renders and events received
 * in the current minute are still included.
 */
export function rangeBounds(range: RangeKey, now: number): { start: string; end: string } {
  const end = Math.ceil((now + 1) / 60_000) * 60_000;
  return {
    start: new Date(end - rangeMs[range]).toISOString(),
    end: new Date(end).toISOString(),
  };
}
