import { useState } from "react";
import { useInfiniteQuery } from "@tanstack/react-query";
import { Check, Search } from "lucide-react";
import { useDebouncedValue } from "@/components/ui/data-states";
import { nextPageParam, qk } from "@/services/api/query-keys";
import { workspacesApi } from "@/services/api/workspaces";
import type { Workspace } from "@/types";

const PAGE_SIZE = 20;
const ARCHIVED_PAGE_SIZE = 5;

const itemClass =
  "flex w-full items-center gap-2 rounded px-2 py-2 text-left text-xs text-muted-foreground hover:bg-surface-hover hover:text-foreground";

/**
 * Workspace list for the sidebar menu: searched by the backend (name or slug,
 * debounced) and loaded page by page, so every workspace is reachable. Below
 * it, the archived workspaces the user may restore (GET /workspaces/archived/),
 * filtered by the same search.
 */
function WorkspaceSwitcherList({
  currentId,
  onSelect,
  onRestore,
  restoring,
}: {
  currentId: string | undefined;
  onSelect: (workspaceId: string) => void;
  onRestore: (workspace: Workspace) => void;
  restoring: string | null;
}) {
  const [text, setText] = useState("");
  const search = useDebouncedValue(text.trim(), 300);
  const active = useInfiniteQuery({
    queryKey: [...qk.workspaces(), "switcher", { search }],
    queryFn: ({ pageParam }) =>
      workspacesApi.list({ page: pageParam, page_size: PAGE_SIZE, search: search || undefined }),
    initialPageParam: 1,
    getNextPageParam: nextPageParam,
  });
  const archived = useInfiniteQuery({
    queryKey: [...qk.workspaces(), "archived", { search }],
    queryFn: ({ pageParam }) =>
      workspacesApi.archived({ page: pageParam, page_size: ARCHIVED_PAGE_SIZE, search: search || undefined }),
    initialPageParam: 1,
    getNextPageParam: nextPageParam,
  });
  const rows = active.data?.pages.flatMap((page) => page.results) ?? [];
  const total = active.data?.pages[0]?.count ?? 0;
  const archivedRows = archived.data?.pages.flatMap((page) => page.results) ?? [];
  const archivedTotal = archived.data?.pages[0]?.count ?? 0;

  return (
    <>
      <label className="flex items-center gap-2 border-b border-border px-2 pb-2 pt-1">
        <Search size={13} className="text-muted-foreground" />
        <input
          autoFocus
          value={text}
          maxLength={150}
          onChange={(e) => setText(e.target.value)}
          placeholder="Find a workspace…"
          aria-label="Find a workspace"
          className="min-w-0 flex-1 bg-transparent text-xs outline-none placeholder:text-muted-foreground"
        />
      </label>
      <div className="mt-1 max-h-64 overflow-y-auto">
        {active.isPending ? (
          <div className="px-2 py-2 text-[11px] text-muted-foreground">Loading…</div>
        ) : active.isError ? (
          <div className="px-2 py-2 text-[11px] text-rose-300">
            Couldn’t load workspaces.{" "}
            <button className="underline" onClick={() => void active.refetch()}>
              Retry
            </button>
          </div>
        ) : !rows.length ? (
          <div className="px-2 py-2 text-[11px] text-muted-foreground">
            {search ? "No workspaces match." : "No workspaces yet."}
          </div>
        ) : (
          rows.map((item) => (
            <button key={item.id} role="menuitem" onClick={() => onSelect(item.id)} className={itemClass}>
              <span className="truncate">{item.name}</span>
              {item.status === "suspended" && (
                <span className="shrink-0 rounded bg-amber-400/10 px-1 text-[9px] text-amber-200">suspended</span>
              )}
              {item.id === currentId && <Check size={13} className="ml-auto shrink-0 text-primary" />}
            </button>
          ))
        )}
        {active.hasNextPage && (
          <button
            role="menuitem"
            disabled={active.isFetchingNextPage}
            onClick={() => void active.fetchNextPage()}
            className="w-full rounded px-2 py-2 text-left text-[11px] text-primary hover:bg-surface-hover disabled:opacity-60"
          >
            {active.isFetchingNextPage ? "Loading…" : `Load more (${rows.length} of ${total})`}
          </button>
        )}
      </div>
      {archivedRows.length > 0 && (
        <div className="mt-1 border-t border-border pt-1">
          <div className="px-2 py-1 text-[10px] uppercase tracking-[.12em] text-muted-foreground">
            Archived
          </div>
          <div className="max-h-40 overflow-y-auto">
            {archivedRows.map((item) => (
              <button
                key={item.id}
                role="menuitem"
                disabled={restoring !== null}
                onClick={() => onRestore(item)}
                className={itemClass}
              >
                <span className="truncate">{item.name}</span>
                <span className="ml-auto shrink-0 text-[10px] text-primary">
                  {restoring === item.id ? "Restoring…" : "Restore"}
                </span>
              </button>
            ))}
            {archived.hasNextPage && (
              <button
                role="menuitem"
                disabled={archived.isFetchingNextPage}
                onClick={() => void archived.fetchNextPage()}
                className="w-full rounded px-2 py-2 text-left text-[11px] text-primary hover:bg-surface-hover disabled:opacity-60"
              >
                {archived.isFetchingNextPage
                  ? "Loading…"
                  : `Load more (${archivedRows.length} of ${archivedTotal})`}
              </button>
            )}
          </div>
        </div>
      )}
    </>
  );
}

export { WorkspaceSwitcherList };
