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
import type { Membership, Workspace } from "@/types";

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
  /** The signed-in user's membership in the active workspace. */
  membership: Membership | null;
  /** Effective permission codenames (owners hold all), from GET …/access/. */
  permissions: string[];
  /** False until the permissions have loaded (or when they could not be read). */
  known: boolean;
  isLoading: boolean;
  /**
   * UX hint only. The backend remains the authority for every action.
   * Fails closed: while permissions are unknown, every permission is denied,
   * so controls never show as available to a role that lacks them.
   */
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

  const { isPending: firstPending, error: firstError, refetch: refetchFirst } = first;
  const value = useMemo<WorkspaceContextValue>(
    () => ({
      workspace,
      isLoading: firstPending || resolving,
      error: firstError ? (firstError as ApiError) : null,
      select,
      refetch: () => void refetchFirst(),
    }),
    [workspace, firstPending, firstError, refetchFirst, resolving, select],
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
  const workspace = useWorkspace();
  const w = workspace.id;
  const access = useQuery({
    queryKey: qk.access(w),
    queryFn: () => workspacesApi.access(w),
    staleTime: 60_000,
  });
  return useMemo(() => {
    const membership = access.data?.membership ?? null;
    const granted = new Set(access.data?.permissions ?? []);
    const known = access.isSuccess;
    const suspended = workspace.status === "suspended";
    const can = (permission: string) => {
      if (!known) return false;
      // Mirrors require_membership(): suspended workspaces refuse writes.
      if (
        suspended &&
        !permission.endsWith(".read") &&
        permission !== "workspace.suspend"
      )
        return false;
      return granted.has(permission);
    };
    return {
      membership,
      permissions: [...granted],
      known,
      isLoading: access.isPending,
      can,
    };
  }, [access.data, access.isSuccess, access.isPending, workspace.status]);
}

export { WorkspaceProvider, useWorkspace, useWorkspaceAccess, useWorkspaces };
