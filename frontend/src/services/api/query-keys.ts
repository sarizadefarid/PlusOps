import type { Query, QueryKey } from "@tanstack/react-query";

// Every workspace-scoped key starts with ["ws", workspaceId] so caches of
// different workspaces never mix, and one prefix invalidates a whole module:
// e.g. invalidateQueries({ queryKey: qk.projects(w) }).
export const qk = {
  workspaces: () => ["workspaces"] as const,
  ws: (w: string) => ["ws", w] as const,
  workspace: (w: string) => ["ws", w, "detail"] as const,
  access: (w: string) => ["ws", w, "access"] as const,
  members: (w: string) => ["ws", w, "members"] as const,
  invitations: (w: string) => ["ws", w, "invitations"] as const,
  roles: (w: string) => ["ws", w, "roles"] as const,
  auditLogs: (w: string) => ["ws", w, "audit-logs"] as const,
  projects: (w: string) => ["ws", w, "projects"] as const,
  events: (w: string) => ["ws", w, "events"] as const,
  issues: (w: string) => ["ws", w, "issues"] as const,
  analytics: (w: string) => ["ws", w, "analytics"] as const,
  alertRules: (w: string) => ["ws", w, "alert-rules"] as const,
  alertInstances: (w: string) => ["ws", w, "alert-instances"] as const,
  channels: (w: string) => ["ws", w, "channels"] as const,
};

/**
 * placeholderData for paginated/filtered lists: keep showing the previous
 * result while the next page or filter loads, but only when the first `scope`
 * key segments are equal (same workspace, module and project), so data from
 * another workspace or project is never shown in its place.
 */
export function keepWithinScope<T>(key: QueryKey, scope: number) {
  return (
    previous: T | undefined,
    previousQuery: Query<T, Error, T, QueryKey> | undefined,
  ): T | undefined => {
    if (!previous || !previousQuery) return undefined;
    const before = previousQuery.queryKey;
    for (let i = 0; i < scope; i += 1) {
      if (JSON.stringify(before[i]) !== JSON.stringify(key[i])) return undefined;
    }
    return previous;
  };
}

/** getNextPageParam for DRF page-number pagination: a next page exists while `next` is set. */
export function nextPageParam<T>(last: { next: string | null }, pages: T[]): number | undefined {
  return last.next ? pages.length + 1 : undefined;
}
