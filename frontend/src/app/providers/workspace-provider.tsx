import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useQuery } from "@tanstack/react-query";
import { useAuth } from "@/app/providers/auth-provider";
import { workspacesApi } from "@/services/api/workspaces";
import { qk } from "@/services/api/query-keys";
import { ApiError } from "@/services/api/errors";
import type { Membership, Role, Workspace } from "@/types";

/**
 * The workspace the UI is scoped to. The choice is remembered per user in
 * localStorage and resolved by id (GET /v1/workspaces/{id}/), so it works
 * however many workspaces the user has; without a valid choice the first
 * workspace of GET /v1/workspaces/ is used. It only selects which URLs the
 * client calls: the backend checks membership and permissions on every request.
 *
 * The switcher lists workspaces itself, page by page with server-side search
 * (see WorkspaceSwitcher), and archived ones come from GET /v1/workspaces/archived/.
 */

const LIST_PAGE_SIZE = 100; // backend max_page_size, for the members and roles lookups
const FIRST_PAGE_SIZE = 20;
const storageKey = (userId: number) => `plusops.workspace.${userId}`;

function readStored(userId: number | undefined): string | null {
  if (userId === undefined) return null;
  try {
    return localStorage.getItem(storageKey(userId));
  } catch {
    return null;
  }
}

export type WorkspaceAccess = {
  /** The signed-in user's membership, when the members list is readable. */
  membership: Membership | null;
  role: Role | null;
  /**
   * False when the role's permissions could not be read (the role lacks
   * `role.read`): `can()` then allows the action and the backend decides.
   */
  known: boolean;
  isLoading: boolean;
  /** UX hint only. The backend remains the authority for every action. */
  can: (permission: string) => boolean;
};

type WorkspaceContextValue = {
  workspace: Workspace | null;
  isLoading: boolean;
  error: ApiError | null;
  select: (workspaceId: string) => void;
  refetch: () => void;
};

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

function WorkspaceProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const [selected, setSelected] = useState<string | null>(() => readStored(user?.id));
  // First page only: enough to know whether the user has a workspace and to
  // pick a default. Shares the qk.workspaces() prefix, so invalidating it
  // after create/archive/restore/leave refreshes this too.
  const first = useQuery({
    queryKey: [...qk.workspaces(), "first", { page_size: FIRST_PAGE_SIZE }],
    queryFn: () => workspacesApi.list({ page_size: FIRST_PAGE_SIZE }),
    enabled: !!user,
  });
  const firstResults = first.data?.results;
  const inFirst = selected ? firstResults?.find((item) => item.id === selected) : undefined;
  // The selection may be beyond the first page: resolve it by id. Archived,
  // deleted or inaccessible workspaces fail (404/403) and fall back below.
  const chosen = useQuery({
    queryKey: [...qk.workspaces(), "selected", selected],
    queryFn: () => workspacesApi.get(selected!),
    enabled: !!user && !!selected && first.isSuccess && !inFirst,
    retry: false,
  });
  const workspace =
    inFirst ?? (chosen.isSuccess ? chosen.data : null) ?? firstResults?.[0] ?? null;
  const resolving = !!selected && first.isSuccess && !inFirst && chosen.isPending && chosen.fetchStatus !== "idle";

  const select = useCallback(
    (workspaceId: string) => {
      setSelected(workspaceId);
      if (!user) return;
      try {
        localStorage.setItem(storageKey(user.id), workspaceId);
      } catch {
        // Storage unavailable: the choice lasts for this page only.
      }
    },
    [user],
  );

  const value = useMemo<WorkspaceContextValue>(
    () => ({
      workspace,
      isLoading: first.isPending || resolving,
      error: first.error ? (first.error as ApiError) : null,
      select,
      refetch: () => void first.refetch(),
    }),
    [workspace, first, resolving, select],
  );
  return (
    <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>
  );
}

function useWorkspaces() {
  const value = useContext(WorkspaceContext);
  if (!value) throw new Error("useWorkspaces must be used within WorkspaceProvider");
  return value;
}

/** The active workspace. Only call below AppLayout, which renders pages once one exists. */
function useWorkspace(): Workspace {
  const { workspace } = useWorkspaces();
  if (!workspace) throw new Error("No active workspace");
  return workspace;
}

/** The current user's membership and permissions in the active workspace. */
function useWorkspaceAccess(): WorkspaceAccess {
  const { user } = useAuth();
  const workspace = useWorkspace();
  const w = workspace.id;
  const members = useQuery({
    queryKey: [...qk.members(w), { page_size: LIST_PAGE_SIZE }],
    queryFn: () => workspacesApi.members(w, { page_size: LIST_PAGE_SIZE }),
    staleTime: 60_000,
  });
  const roles = useQuery({
    queryKey: [...qk.roles(w), { page_size: LIST_PAGE_SIZE }],
    queryFn: () => workspacesApi.roles(w, { page_size: LIST_PAGE_SIZE }),
    staleTime: 60_000,
  });
  return useMemo(() => {
    const membership =
      members.data?.results.find((m) => m.user_id === user?.id) ?? null;
    const role = membership
      ? (roles.data?.results.find((r) => r.id === membership.role_id) ?? null)
      : null;
    const isOwner = membership?.is_owner ?? false;
    const known = isOwner || role !== null;
    const suspended = workspace.status === "suspended";
    const loading = members.isPending || roles.isPending;
    const can = (permission: string) => {
      // Controls stay disabled until permissions are known, so they never
      // flash enabled for a role that lacks them.
      if (loading) return false;
      // Mirrors require_membership(): suspended workspaces refuse writes.
      if (
        suspended &&
        !permission.endsWith(".read") &&
        permission !== "workspace.suspend"
      )
        return false;
      if (isOwner) return true;
      if (role) return role.permissions.includes(permission);
      return true;
    };
    return {
      membership,
      role,
      known,
      isLoading: loading,
      can,
    };
  }, [members.data, members.isPending, roles.data, roles.isPending, user, workspace.status]);
}

export { WorkspaceProvider, useWorkspace, useWorkspaceAccess, useWorkspaces };
