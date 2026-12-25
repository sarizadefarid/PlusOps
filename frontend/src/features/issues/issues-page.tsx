import { useMemo } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/app/providers/auth-provider";
import { useWorkspace, useWorkspaceAccess } from "@/app/providers/workspace-provider";
import { useProject, useProjectName, useProjectOptions } from "@/hooks/use-projects";
import { ProjectPicker } from "@/components/project-picker";
import {
  EmptyState,
  ErrorState,
  Filter,
  Level,
  PageHeader,
  Pagination,
  SearchInput,
  Status,
  TableSkeleton,
  useOutOfRangePage,
} from "@/components/ui/data-states";
import { useToast } from "@/components/ui/toast";
import { formatNumber, timeAgo } from "@/lib/format";
import { oneOf, parsePeriod, usePeriodBounds } from "@/lib/url-state";
import { describeError } from "@/services/api/errors";
import { issuesApi, type IssueAction, type WorkspaceIssueFilters } from "@/services/api/issues";
import { keepWithinScope, qk } from "@/services/api/query-keys";
import { workspacesApi } from "@/services/api/workspaces";
import type { Issue, IssuePriority, IssueStatus } from "@/types";

const PAGE_SIZE = 20;
const MEMBERS_PAGE_SIZE = 100; // backend max_page_size; shared with the issue detail page
const statusOptions = [
  { value: "all", label: "All" },
  { value: "unresolved", label: "Unresolved" },
  { value: "resolved", label: "Resolved" },
  { value: "ignored", label: "Ignored" },
];
const priorityOptions = [
  { value: "", label: "All" },
  { value: "critical", label: "Critical" },
  { value: "high", label: "High" },
  { value: "normal", label: "Normal" },
  { value: "low", label: "Low" },
];
const sortOptions = [
  { value: "-last_seen", label: "Last seen" },
  { value: "-first_seen", label: "First seen" },
  { value: "-occurrence_count", label: "Most events" },
  { value: "-priority", label: "Priority" },
];
const periodOptions = [
  { value: "", label: "Any time" },
  { value: "24h", label: "Last 24 hours" },
  { value: "7d", label: "Last 7 days" },
  { value: "30d", label: "Last 30 days" },
];
const STATUSES = statusOptions.map((o) => o.value);
const PRIORITIES = priorityOptions.map((o) => o.value);
const ORDERINGS = sortOptions.map((o) => o.value);

/**
 * Issues across the whole workspace (GET /workspaces/{w}/issues/). The project
 * filter is optional; the environment filter needs a project because
 * environment ids belong to one project.
 */
function IssuesPage() {
  const w = useWorkspace().id;
  const { user } = useAuth();
  const { can } = useWorkspaceAccess();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [params, setParams] = useSearchParams();
  const projectId = params.get("project") ?? "";
  const page = Math.max(1, Number(params.get("page")) || 1);
  const status = oneOf(params.get("status"), STATUSES, "unresolved");
  const priority = oneOf(params.get("priority"), PRIORITIES, "");
  const environmentId = params.get("environment") ?? "";
  const assignee = params.get("assignee") ?? "";
  const search = params.get("q") ?? "";
  const ordering = oneOf(params.get("sort"), ORDERINGS, "-last_seen");
  const period = parsePeriod(params.get("period"));
  const since = usePeriodBounds(period)?.start;

  const setParam = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.delete("page");
    if (key === "project") next.delete("environment");
    setParams(next, { replace: key === "q" });
  };

  const project = useProject(projectId || null);
  const options = useProjectOptions();
  const members = useQuery({
    queryKey: [...qk.members(w), { page_size: MEMBERS_PAGE_SIZE }],
    queryFn: () => workspacesApi.members(w, { page_size: MEMBERS_PAGE_SIZE }),
    enabled: can("member.read"),
    staleTime: 60_000,
  });

  const environment = project.data?.environments.find((env) => env.id === environmentId);
  const assigneeId = /^\d+$/.test(assignee) ? Number(assignee) : undefined;
  const filters: WorkspaceIssueFilters = {
    page,
    page_size: PAGE_SIZE,
    project_id: projectId || undefined,
    status: status === "all" ? undefined : (status as IssueStatus),
    priority: (priority || undefined) as IssuePriority | undefined,
    environment_id: environment?.id,
    assigned_to_id: assigneeId,
    unassigned: assignee === "none" || undefined,
    search: search.trim() || undefined,
    ordering,
    first_seen: since,
  };
  const listKey = [...qk.issues(w), "workspace-list", filters];
  const list = useQuery({
    queryKey: listKey,
    queryFn: () => issuesApi.listWorkspace(w, filters),
    placeholderData: keepWithinScope(listKey, 3),
  });
  useOutOfRangePage(list.error, page, (p) => setParam("page", String(p)));
  // Environment names for the rows: every listed project's environments.
  const envNames = useMemo(() => {
    const map = new Map<string, string>();
    for (const p of options.data ?? []) for (const env of p.environments) map.set(env.id, env.name);
    for (const env of project.data?.environments ?? []) map.set(env.id, env.name);
    return map;
  }, [options.data, project.data]);
  const assigneeOptions = useMemo(() => {
    const rows = [
      { value: "", label: "Anyone" },
      { value: "none", label: "Unassigned" },
    ];
    if (user) rows.push({ value: String(user.id), label: "Me" });
    for (const m of members.data?.results ?? []) {
      if (m.status === "active" && m.user_id !== user?.id) rows.push({ value: String(m.user_id), label: m.email });
    }
    // Keep a selection from the URL visible even if that member is not listed.
    if (assigneeId !== undefined && !rows.some((r) => r.value === assignee)) {
      rows.push({ value: assignee, label: `User #${assignee}` });
    }
    return rows;
  }, [members.data, user, assignee, assigneeId]);
  const memberEmails = useMemo(
    () => new Map((members.data?.results ?? []).map((m) => [m.user_id, m.email])),
    [members.data],
  );

  const act = useMutation({
    mutationFn: ({ issue, action }: { issue: Issue; action: IssueAction }) =>
      issuesApi.act(w, issue.project, issue.id, action),
    onSuccess: (issue, { action }) => {
      toast.success(`Issue ${action === "resolve" ? "resolved" : action === "reopen" ? "reopened" : action + "d"}.`);
      void queryClient.invalidateQueries({ queryKey: qk.issues(w) });
      void queryClient.invalidateQueries({ queryKey: qk.analytics(w) });
      queryClient.setQueryData([...qk.issues(w), issue.project, "detail", issue.id], issue);
    },
    onError: (error) => toast.error(describeError(error)),
  });
  const canManage = can("issue.manage");
  const filtered = !!(search || priority || environmentId || period || assignee || projectId || status !== "unresolved");
  const noProjects = options.isSuccess && options.data.length === 0 && !projectId;

  return (
    <div>
      <PageHeader
        title="Issues"
        description="Investigate errors and anomalies across your services."
      />
      <div className="mt-5 flex flex-wrap items-center gap-2">
        <SearchInput value={search} onChange={(v) => setParam("q", v)} placeholder="Search issues…" />
        <ProjectPicker value={projectId} onChange={(v) => setParam("project", v)} />
        <Filter label="Status" value={status} options={statusOptions} onChange={(v) => setParam("status", v)} />
        <Filter label="Priority" value={priority} options={priorityOptions} onChange={(v) => setParam("priority", v)} />
        <Filter label="Assignee" value={assignee} options={assigneeOptions} onChange={(v) => setParam("assignee", v)} />
        <Filter
          label="Environment"
          value={environment?.id ?? ""}
          disabled={!project.data}
          options={[
            { value: "", label: project.data ? "All" : "Pick a project" },
            ...(project.data?.environments ?? []).map((env) => ({ value: env.id, label: env.name })),
          ]}
          onChange={(v) => setParam("environment", v)}
        />
        <Filter label="First seen" value={period} options={periodOptions} onChange={(v) => setParam("period", v)} />
        <Filter label="Sort" value={ordering} options={sortOptions} onChange={(v) => setParam("sort", v)} />
        <span className="ml-auto text-xs text-muted-foreground">
          {list.isSuccess ? `${formatNumber(list.data.count)} issues` : ""}
        </span>
      </div>
      <div className="mt-4 overflow-hidden rounded-lg border border-border bg-surface">
        <div className="overflow-x-auto">
          {list.isPending ? (
            <TableSkeleton />
          ) : list.isError ? (
            <ErrorState
              error={list.error}
              onRetry={projectId && project.isError ? () => setParam("project", "") : () => void list.refetch()}
            />
          ) : !list.data.results.length ? (
            noProjects ? (
              <EmptyState
                title="No projects yet"
                description="Issues are grouped from the error events a project sends."
                action={<Link to="/projects" className="text-xs text-primary">Go to projects →</Link>}
              />
            ) : (
              <EmptyState
                title="No issues found"
                description={filtered ? "Try changing the search or filters." : "This workspace has no unresolved issues."}
              />
            )
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Issue</th>
                  {!projectId && <th>Project</th>}
                  <th>Priority</th>
                  <th>Status</th>
                  <th>Environment</th>
                  <th>Assignee</th>
                  <th>Events</th>
                  <th>Users</th>
                  <th>Last seen</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {list.data.results.map((issue) => (
                  <tr key={issue.id}>
                    <td>
                      <Link
                        to={`/projects/${issue.project}/issues/${issue.id}`}
                        className="block max-w-[420px] truncate font-medium text-foreground hover:text-primary"
                      >
                        {issue.title}
                      </Link>
                      <div className="mt-1 max-w-[420px] truncate text-[11px] text-muted-foreground">
                        {[issue.exception_type, issue.culprit].filter(Boolean).join(" · ") || "—"}
                      </div>
                    </td>
                    {!projectId && (
                      <td>
                        <ProjectName projectId={issue.project} />
                      </td>
                    )}
                    <td>
                      <Level value={issue.priority} />
                    </td>
                    <td>
                      <Status value={issue.status} />
                    </td>
                    <td className="capitalize">{envNames.get(issue.environment) ?? "—"}</td>
                    <td className="max-w-[160px] truncate">
                      {issue.assigned_to == null
                        ? "—"
                        : issue.assigned_to === user?.id
                          ? "Me"
                          : (memberEmails.get(issue.assigned_to) ?? `User #${issue.assigned_to}`)}
                    </td>
                    <td>{formatNumber(issue.occurrence_count)}</td>
                    <td>{formatNumber(issue.affected_user_count)}</td>
                    <td title={issue.last_seen}>{timeAgo(issue.last_seen)}</td>
                    <td>
                      <button
                        disabled={!canManage || act.isPending}
                        title={canManage ? undefined : "Your role can’t change issues"}
                        onClick={() =>
                          act.mutate({
                            issue,
                            action: issue.status === "unresolved" ? "resolve" : issue.status === "resolved" ? "reopen" : "unignore",
                          })
                        }
                        className="text-xs text-muted-foreground hover:text-primary disabled:opacity-40"
                      >
                        {issue.status === "unresolved" ? "Resolve" : issue.status === "resolved" ? "Reopen" : "Unignore"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        {list.isSuccess && list.data.count > PAGE_SIZE && (
          <Pagination
            page={page}
            pageSize={PAGE_SIZE}
            count={list.data.count}
            busy={list.isPlaceholderData}
            onChange={(next) => setParam("page", String(next))}
          />
        )}
      </div>
    </div>
  );
}

function ProjectName({ projectId }: { projectId: string }) {
  const name = useProjectName(projectId);
  return (
    <Link to={`/projects/${projectId}`} className="block max-w-[160px] truncate hover:text-primary">
      {name}
    </Link>
  );
}

export { IssuesPage };
