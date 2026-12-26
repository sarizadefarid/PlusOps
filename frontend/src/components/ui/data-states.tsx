import { useEffect, useRef, useState, type ReactNode } from "react";
import { ChevronDown, Lock, RefreshCw, Search, TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { normalizeApiError } from "@/services/api/errors";
import { cn } from "@/lib/utils";

// Shared page building blocks, extracted from the original page markup so
// every module keeps the same look for headers, tables and their states.

function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <h1 className="text-[22px] font-semibold tracking-tight sm:text-[25px]">{title}</h1>
        <p className="mt-1 text-[13px] text-muted-foreground">{description}</p>
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded bg-surface-hover", className)} />;
}

function TableSkeleton({ rows = 5 }: { rows?: number }) {
  return (
    <div className="divide-y divide-border" aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="flex items-center gap-4 px-4 py-4">
          <Skeleton className="h-3 w-1/3" />
          <Skeleton className="h-3 w-16" />
          <Skeleton className="ml-auto h-3 w-20" />
        </div>
      ))}
    </div>
  );
}

function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="px-6 py-10 text-center sm:p-12">
      <div className="mx-auto grid size-10 place-items-center rounded-lg bg-surface-hover">
        <Search size={17} className="text-muted-foreground" />
      </div>
      <h3 className="mt-3 text-sm font-medium">{title}</h3>
      <p className="mt-1 text-xs text-muted-foreground">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

/** Request failure. A 403 is shown as a permission notice rather than an error. */
function ErrorState({
  error,
  onRetry,
  compact = false,
}: {
  error: unknown;
  onRetry?: () => void;
  compact?: boolean;
}) {
  const apiError = normalizeApiError(error);
  const forbidden = apiError.status === 403;
  return (
    <div className={cn("text-center", compact ? "p-6" : "px-6 py-10 sm:p-12")} role="alert">
      <div className="mx-auto grid size-10 place-items-center rounded-lg bg-surface-hover">
        {forbidden ? (
          <Lock size={17} className="text-muted-foreground" />
        ) : (
          <TriangleAlert size={17} className="text-rose-300" />
        )}
      </div>
      <h3 className="mt-3 text-sm font-medium">
        {forbidden ? "You don’t have access to this" : "Couldn’t load this data"}
      </h3>
      <p className="mx-auto mt-1 max-w-md text-xs text-muted-foreground">
        {forbidden
          ? "Your role in this workspace doesn’t include this permission. Ask a workspace owner or admin for access."
          : apiError.message}
      </p>
      {onRetry && !forbidden && (
        <Button variant="secondary" size="sm" className="mt-4" onClick={onRetry}>
          <RefreshCw size={13} />
          Try again
        </Button>
      )}
    </div>
  );
}

function Pagination({
  page,
  pageSize,
  count,
  onChange,
  busy,
}: {
  page: number;
  pageSize: number;
  count: number;
  onChange: (page: number) => void;
  busy?: boolean;
}) {
  const pages = Math.max(1, Math.ceil(count / pageSize));
  return (
    <nav
      aria-label="Pagination"
      className="flex flex-wrap items-center justify-between gap-2 border-t border-border px-4 py-3 text-xs text-muted-foreground"
    >
      <span>
        Page {Math.min(page, pages)} of {pages}
        {busy && <span className="ml-2">· Updating…</span>}
      </span>
      <div className="flex gap-1">
        <Button
          variant="secondary"
          size="sm"
          disabled={page <= 1}
          onClick={() => onChange(page - 1)}
        >
          Previous
        </Button>
        <Button
          variant="secondary"
          size="sm"
          disabled={page >= pages}
          onClick={() => onChange(page + 1)}
        >
          Next
        </Button>
      </div>
    </nav>
  );
}

type Option = { value: string; label: string };

function Filter({
  label,
  value,
  options,
  onChange,
  disabled,
}: {
  label: string;
  value: string;
  options: Option[];
  onChange: (value: string) => void;
  disabled?: boolean;
}) {
  return (
    <label className="filter-chip flex h-9 items-center gap-1 rounded-md border border-border bg-surface px-2.5 text-xs text-muted-foreground">
      {label}
      <select
        aria-label={label}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
        // The native arrow is hidden: the chevron icon below is the only indicator.
        className="min-w-0 max-w-[180px] cursor-pointer appearance-none bg-transparent pr-0.5 text-foreground outline-none disabled:cursor-not-allowed"
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      <ChevronDown size={12} aria-hidden="true" />
    </label>
  );
}

/**
 * DRF answers 404 "Invalid page." for a page past the end, e.g. after deleting
 * the last row of the last page or from an old link. Step back to a page that
 * exists instead of leaving the list stuck on the error (where the pagination
 * controls are hidden). Far-out pages jump straight to the first page.
 */
function useOutOfRangePage(error: unknown, page: number, goTo: (page: number) => void) {
  const latestGoTo = useRef(goTo);
  latestGoTo.current = goTo;
  const status = error ? normalizeApiError(error).status : null;
  useEffect(() => {
    if (status === 404 && page > 1) latestGoTo.current(page > 20 ? 1 : page - 1);
  }, [status, page]);
}

function useDebouncedValue<T>(value: T, delay = 350): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delay);
    return () => window.clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}

/** Search box that reports its value after typing pauses. */
function SearchInput({
  value,
  onChange,
  placeholder,
  label,
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
  /** Accessible name; defaults to the placeholder without its ellipsis. */
  label?: string;
}) {
  const [text, setText] = useState(value);
  const debounced = useDebouncedValue(text);
  useEffect(() => setText(value), [value]);
  useEffect(() => {
    if (debounced !== value) onChange(debounced);
  }, [debounced]);
  return (
    <label className="flex h-9 w-full min-w-0 items-center gap-2 rounded-md border border-border bg-surface px-3 sm:w-auto sm:min-w-[220px] sm:flex-1 md:max-w-sm">
      <Search size={14} className="shrink-0 text-muted-foreground" aria-hidden="true" />
      <input
        type="search"
        aria-label={label ?? placeholder.replace(/…$/, "")}
        value={text}
        maxLength={200}
        onChange={(e) => setText(e.target.value)}
        placeholder={placeholder}
        className="min-w-0 flex-1 bg-transparent text-xs outline-none placeholder:text-muted-foreground"
      />
    </label>
  );
}

const toneClasses = {
  good: "border-emerald-500/20 bg-emerald-500/10 text-emerald-300",
  bad: "border-rose-500/20 bg-rose-500/10 text-rose-300",
  warn: "border-amber-500/20 bg-amber-500/10 text-amber-200",
  neutral: "border-border bg-surface-hover text-muted-foreground",
} as const;
const statusTone: Record<string, keyof typeof toneClasses> = {
  active: "good",
  resolved: "good",
  sent: "good",
  accepted: "good",
  unresolved: "bad",
  firing: "bad",
  failed: "bad",
  critical: "bad",
  disabled: "neutral",
  archived: "neutral",
  ignored: "neutral",
  revoked: "neutral",
  expired: "neutral",
  left: "neutral",
  removed: "neutral",
};

function Status({ value, label }: { value: string; label?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px]",
        toneClasses[statusTone[value] ?? "warn"],
      )}
    >
      <span className="size-1 rounded-full bg-current" />
      {label ?? value}
    </span>
  );
}

function Level({ value }: { value: string }) {
  return (
    <span
      className={cn(
        "text-[11px] font-medium uppercase",
        value === "error" || value === "fatal" || value === "critical" || value === "high"
          ? "text-rose-300"
          : value === "warning" || value === "normal"
            ? "text-amber-200"
            : "text-sky-300",
      )}
    >
      {value || "—"}
    </span>
  );
}

function StatCard({ label, value, hint }: { label: string; value: ReactNode; hint?: ReactNode }) {
  return (
    <div className="rounded-lg border border-border bg-surface p-4">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="mt-3 text-xl font-semibold">{value}</div>
      {hint && <div className="mt-1 text-xs text-muted-foreground">{hint}</div>}
    </div>
  );
}

/** Read-only JSON (event payload/context). Rendered as text, never as HTML. */
function JsonBlock({ value }: { value: unknown }) {
  const text =
    value === null || value === undefined ? "—" : JSON.stringify(value, null, 2);
  return (
    <pre className="max-h-80 overflow-auto rounded-md border border-border bg-background p-3 font-mono text-xs leading-5 text-muted-foreground">
      {text}
    </pre>
  );
}

function FieldError({ messages }: { messages?: string[] }) {
  if (!messages?.length) return null;
  // role="alert": announced when it appears, since it sits apart from the input.
  return (
    <p role="alert" className="mt-1 text-xs text-red-300">
      {messages.join(" ")}
    </p>
  );
}

export {
  EmptyState,
  ErrorState,
  FieldError,
  Filter,
  JsonBlock,
  Level,
  PageHeader,
  Pagination,
  SearchInput,
  Skeleton,
  StatCard,
  Status,
  TableSkeleton,
  useDebouncedValue,
  useOutOfRangePage,
};
export type { Option };
