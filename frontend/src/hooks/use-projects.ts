import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useWorkspace } from "@/app/providers/workspace-provider";
import { projectsApi } from "@/services/api/projects";
import { nextPageParam, qk } from "@/services/api/query-keys";

/** Page size for pickers that load more on demand (backend default and below its max of 100). */
export const PICKER_PAGE_SIZE = 20;

/**
 * The first page of the active workspace's projects, for lightweight lookups
 * (sidebar shortcuts, name and environment maps). Pickers that must reach
 * every project use useProjectPages instead; names of projects outside this
 * page are resolved one by one with useProjectName.
 */
export function useProjectOptions({ includeArchived = false } = {}) {
  const w = useWorkspace().id;
  return useQuery({
    queryKey: [...qk.projects(w), "options", { includeArchived }],
    queryFn: () =>
      projectsApi.list(w, {
        page_size: 100,
        include_archived: includeArchived || undefined,
      }),
    select: (data) => data.results,
  });
}

/**
 * Server-side searched, page-by-page project list for pickers. Each search
 * term has its own cache entry, so typing never mixes results; the key is
 * workspace-scoped, so switching workspaces starts from page one.
 */
export function useProjectPages({
  search = "",
  includeArchived = false,
  pageSize = PICKER_PAGE_SIZE,
  enabled = true,
}: {
  search?: string;
  includeArchived?: boolean;
  pageSize?: number;
  enabled?: boolean;
} = {}) {
  const w = useWorkspace().id;
  const term = search.trim();
  return useInfiniteQuery({
    queryKey: [...qk.projects(w), "pages", { search: term, includeArchived, pageSize }],
    queryFn: ({ pageParam }) =>
      projectsApi.list(w, {
        page: pageParam,
        page_size: pageSize,
        search: term || undefined,
        include_archived: includeArchived || undefined,
      }),
    initialPageParam: 1,
    getNextPageParam: nextPageParam,
    enabled,
  });
}

/**
 * One project by id (archived included; deleted ones are 404). Shares the
 * cache entry of the project detail page.
 */
export function useProject(projectId: string | null | undefined) {
  const w = useWorkspace().id;
  return useQuery({
    queryKey: qk.projects(w).concat(["detail", projectId ?? ""]),
    queryFn: () => projectsApi.get(w, projectId!),
    enabled: !!projectId,
    retry: false,
    staleTime: 60_000,
  });
}

/**
 * A project's display name: taken from the first page when it is there,
 * otherwise fetched by id. Deleted or inaccessible projects get a neutral label.
 */
export function useProjectName(projectId: string | null | undefined) {
  const options = useProjectOptions({ includeArchived: true });
  const listed = options.data?.find((p) => p.id === projectId);
  const detail = useProject(options.isSuccess && !listed ? projectId : null);
  if (!projectId) return null;
  if (listed) return listed.name;
  if (detail.data) return detail.data.name;
  if (detail.isError) return "Unavailable project";
  return "…";
}
