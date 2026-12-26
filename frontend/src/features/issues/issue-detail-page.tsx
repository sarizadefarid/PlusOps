import { useMemo, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Check, EyeOff, RotateCcw } from "lucide-react";
import { useWorkspace, useWorkspaceAccess } from "@/app/providers/workspace-provider";
import { Button } from "@/components/ui/button";
import {
  ErrorState,
  JsonBlock,
  Level,
  Pagination,
  Skeleton,
  StatCard,
  Status,
  useOutOfRangePage,
} from "@/components/ui/data-states";
import { useToast } from "@/components/ui/toast";
import { formatDateTime, formatNumber, timeAgo, titleCase } from "@/lib/format";
import { describeError } from "@/services/api/errors";
import { issuesApi, type IssueAction } from "@/services/api/issues";
import { projectsApi } from "@/services/api/projects";
import { workspacesApi } from "@/services/api/workspaces";
import { keepWithinScope, qk } from "@/services/api/query-keys";
import { cn } from "@/lib/utils";
import type { AppEvent, Issue, IssuePriority } from "@/types";

const PAGE_SIZE = 20;
const priorities: IssuePriority[] = ["low", "normal", "high", "critical"];

function IssueDetailPage() {
  const { projectId = "", issueId = "" } = useParams();
  const w = useWorkspace().id;
  const { can } = useWorkspaceAccess();
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [eventsPage, setEventsPage] = useState(1);
  const [activityPage, setActivityPage] = useState(1);
  const [selectedEvent, setSelectedEvent] = useState<AppEvent | null>(null);

  const detailKey = [...qk.issues(w), projectId, "detail", issueId];
  const issue = useQuery({
    queryKey: detailKey,
    queryFn: () => issuesApi.get(w, projectId, issueId),
  });
  const project = useQuery({
    queryKey: qk.projects(w).concat(["detail", projectId]),
    queryFn: () => projectsApi.get(w, projectId),
  });
  const eventsKey = [...qk.issues(w), projectId, "events", issueId, eventsPage];
  const events = useQuery({
    queryKey: eventsKey,
    queryFn: () => issuesApi.events(w, projectId, issueId, eventsPage),
    enabled: issue.isSuccess,
    placeholderData: keepWithinScope(eventsKey, 5),
  });
  useOutOfRangePage(events.error, eventsPage, setEventsPage);
  const activityKey = [...qk.issues(w), projectId, "activity", issueId, activityPage];
  const activity = useQuery({
    queryKey: activityKey,
    queryFn: () => issuesApi.activity(w, projectId, issueId, activityPage),
    enabled: issue.isSuccess,
    placeholderData: keepWithinScope(activityKey, 5),
  });
  useOutOfRangePage(activity.error, activityPage, setActivityPage);
  const members = useQuery({
    queryKey: [...qk.members(w), { page_size: 100 }],
    queryFn: () => workspacesApi.members(w, { page_size: 100 }),
    enabled: can("member.read"),
    staleTime: 60_000,
  });
  const emails = useMemo(
    () => new Map((members.data?.results ?? []).map((m) => [m.user_id, m.email])),
    [members.data],
  );

  const onUpdated = (updated: Issue, message: string) => {
    queryClient.setQueryData(detailKey, updated);
    void queryClient.invalidateQueries({ queryKey: qk.issues(w) });
    void queryClient.invalidateQueries({ queryKey: qk.analytics(w) });
    toast.success(message);
  };
  const act = useMutation({
    mutationFn: (action: IssueAction) => issuesApi.act(w, projectId, issueId, action),
    onSuccess: (updated, action) =>
      onUpdated(updated, `Issue ${action === "resolve" ? "resolved" : action === "reopen" ? "reopened" : `${action}d`}.`),
    onError: (error) => toast.error(describeError(error)),
  });
  const priority = useMutation({
    mutationFn: (value: IssuePriority) => issuesApi.setPriority(w, projectId, issueId, value),
    onSuccess: (updated) => onUpdated(updated, `Priority set to ${updated.priority}.`),
    onError: (error) => toast.error(describeError(error)),
  });
  const assign = useMutation({
    mutationFn: (userId: number | null) => issuesApi.assign(w, projectId, issueId, userId),
    onSuccess: (updated) =>
      onUpdated(
        updated,
        updated.assigned_to === null
          ? "Issue unassigned."
          : `Assigned to ${emails.get(updated.assigned_to) ?? "member"}.`,
      ),
    onError: (error) => toast.error(describeError(error)),
  });

  const back = (
    <button
      type="button"
      // Back to the list the user came from (with its filters); a direct link
      // has no history entry in the app, so it opens this project's issues.
      onClick={() =>
        location.key !== "default" ? navigate(-1) : navigate(`/issues?project=${projectId}`)
      }
      className="mb-5 flex items-center gap-2 text-xs text-muted-foreground hover:text-foreground"
    >
      <ArrowLeft size={14} />
      Issues
    </button>
  );
  if (issue.isPending)
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-96" />
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  if (issue.isError)
    return (
      <div>
        {back}
        <div className="rounded-lg border border-border bg-surface">
          <ErrorState error={issue.error} onRetry={() => void issue.refetch()} />
        </div>
      </div>
    );

  const data = issue.data;
  const canManage = can("issue.manage");
  const busy = act.isPending || priority.isPending || assign.isPending;
  const environment = project.data?.environments.find((env) => env.id === data.environment);
  const latest = selectedEvent ?? events.data?.results[0] ?? null;

  return (
    <div>
      {back}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <Level value={data.priority} />
            <h1 className="break-words text-[23px] font-semibold tracking-tight">{data.title}</h1>
            <Status value={data.status} />
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            {[data.exception_type, project.data?.name, environment?.name].filter(Boolean).join(" · ")}
          </p>
          {data.culprit && <p className="mt-1 font-mono text-xs text-muted-foreground">{data.culprit}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex h-8 items-center gap-1 rounded-md border border-border bg-surface px-2.5 text-xs text-muted-foreground">
            Priority
            <select
              aria-label="Priority"
              value={data.priority}
              disabled={!canManage || busy}
              onChange={(e) => priority.mutate(e.target.value as IssuePriority)}
              className="bg-transparent text-foreground outline-none"
            >
              {priorities.map((p) => (
                <option key={p} value={p}>
                  {titleCase(p)}
                </option>
              ))}
            </select>
          </label>
          {data.status === "unresolved" && (
            <>
              <Button variant="secondary" size="sm" disabled={!canManage || busy} onClick={() => act.mutate("ignore")}>
                <EyeOff size={14} />
                Ignore
              </Button>
              <Button size="sm" disabled={!canManage || busy} onClick={() => act.mutate("resolve")}>
                <Check size={14} />
                Resolve
              </Button>
            </>
          )}
          {data.status === "resolved" && (
            <Button variant="secondary" size="sm" disabled={!canManage || busy} onClick={() => act.mutate("reopen")}>
              <RotateCcw size={14} />
              Reopen
            </Button>
          )}
          {data.status === "ignored" && (
            <Button variant="secondary" size="sm" disabled={!canManage || busy} onClick={() => act.mutate("unignore")}>
              <RotateCcw size={14} />
              Unignore
            </Button>
          )}
        </div>
      </div>
      {!canManage && (
        <p className="mt-2 text-xs text-muted-foreground">
          Your role can view this issue but not change it.
        </p>
      )}
      <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <StatCard label="Events" value={formatNumber(data.occurrence_count)} />
        <StatCard label="Affected users" value={formatNumber(data.affected_user_count)} />
        <StatCard label="First seen" value={<span className="text-base">{formatDateTime(data.first_seen)}</span>} hint={timeAgo(data.first_seen)} />
        <StatCard label="Last seen" value={<span className="text-base">{formatDateTime(data.last_seen)}</span>} hint={timeAgo(data.last_seen)} />
        <StatCard
          label="Assignee"
          value={
            canManage && members.isSuccess ? (
              <select
                aria-label="Assignee"
                value={data.assigned_to ?? ""}
                disabled={busy}
                onChange={(e) => assign.mutate(e.target.value ? Number(e.target.value) : null)}
                className="control-select w-full max-w-full"
              >
                <option value="">Unassigned</option>
                {data.assigned_to !== null && !emails.has(data.assigned_to) && (
                  <option value={data.assigned_to}>Former member</option>
                )}
                {members.data.results.map((m) => (
                  <option key={m.user_id} value={m.user_id}>
                    {m.email}
                  </option>
                ))}
              </select>
            ) : (
              <span className="text-base">
                {data.assigned_to === null ? "Unassigned" : (emails.get(data.assigned_to) ?? "Former member")}
              </span>
            )
          }
          hint={members.isSuccess && members.data.count > 100 ? "First 100 members listed" : undefined}
        />
      </div>

      <section className="mt-4 grid gap-4 xl:grid-cols-[minmax(0,1.3fr)_minmax(300px,1fr)]">
        <article className="rounded-lg border border-border bg-surface">
          <div className="border-b border-border px-5 py-4">
            <h2 className="text-sm font-medium">{selectedEvent ? "Selected event" : "Latest event"}</h2>
            <p className="mt-1 text-xs text-muted-foreground">
              {latest
                ? `${formatDateTime(latest.received_at)} · ${latest.environment_name}${latest.release ? ` · ${latest.release}` : ""}`
                : "Payload and context as received"}
            </p>
          </div>
          <div className="space-y-3 p-5">
            {events.isPending ? (
              <Skeleton className="h-40 w-full" />
            ) : events.isError ? (
              <ErrorState error={events.error} onRetry={() => void events.refetch()} compact />
            ) : !latest ? (
              <p className="text-xs text-muted-foreground">No events are linked to this issue.</p>
            ) : (
              <>
                {latest.message && <p className="break-words text-xs text-rose-300">{latest.message}</p>}
                <div className="text-xs font-medium text-muted-foreground">Payload</div>
                <JsonBlock value={latest.payload} />
                <div className="text-xs font-medium text-muted-foreground">Context</div>
                <JsonBlock value={latest.context} />
              </>
            )}
          </div>
        </article>
        <article className="rounded-lg border border-border bg-surface">
          <div className="border-b border-border px-5 py-4">
            <h2 className="text-sm font-medium">Activity</h2>
          </div>
          {activity.isPending ? (
            <div className="p-5"><Skeleton className="h-24 w-full" /></div>
          ) : activity.isError ? (
            <ErrorState error={activity.error} onRetry={() => void activity.refetch()} compact />
          ) : !activity.data.results.length ? (
            <p className="p-5 text-xs text-muted-foreground">No activity yet.</p>
          ) : (
            <>
              <div className="space-y-3 p-5">
                {activity.data.results.map((item, index) => (
                  <div key={item.id} className="flex items-start gap-3 text-xs">
                    <span className={cn("mt-1.5 size-1.5 shrink-0 rounded-full", index === 0 ? "bg-primary" : "bg-border")} />
                    <div className="min-w-0">
                      <div>
                        <span className="font-medium">{titleCase(item.action)}</span>
                        {(item.previous_value || item.new_value) && (
                          <span className="text-muted-foreground">
                            {" "}
                            {item.previous_value || "—"} → {item.new_value || "—"}
                          </span>
                        )}
                      </div>
                      <div className="mt-0.5 text-[11px] text-muted-foreground">
                        {item.actor_email ?? "System"} · {formatDateTime(item.created_at)}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
              {activity.data.count > PAGE_SIZE && (
                <Pagination page={activityPage} pageSize={PAGE_SIZE} count={activity.data.count} onChange={setActivityPage} busy={activity.isPlaceholderData} />
              )}
            </>
          )}
        </article>
      </section>

      <section className="mt-4 overflow-hidden rounded-lg border border-border bg-surface">
        <div className="border-b border-border px-5 py-4">
          <h2 className="text-sm font-medium">Event history</h2>
          <p className="mt-1 text-xs text-muted-foreground">Select an event to inspect its payload.</p>
        </div>
        {events.isSuccess && events.data.results.length > 0 && (
          <>
            <div className="overflow-x-auto">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Received</th>
                    <th>Level</th>
                    <th>Message</th>
                    <th>Environment</th>
                    <th>Release</th>
                  </tr>
                </thead>
                <tbody>
                  {events.data.results.map((event) => (
                    <tr
                      key={event.id}
                      onClick={() => setSelectedEvent(event)}
                      className={cn("cursor-pointer", latest?.id === event.id && "bg-surface-hover/60")}
                    >
                      <td className="font-mono text-[11px]">
                        {/* The row is clickable with a mouse; this button makes it keyboard-reachable. */}
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedEvent(event);
                          }}
                          className="rounded text-left hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                          aria-label={`Open event received ${formatDateTime(event.received_at)}`}
                        >
                          {formatDateTime(event.received_at)}
                        </button>
                      </td>
                      <td><Level value={event.level} /></td>
                      <td className="max-w-[420px] truncate text-foreground">{event.message || event.event_type}</td>
                      <td className="capitalize">{event.environment_name}</td>
                      <td>{event.release || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {events.data.count > PAGE_SIZE && (
              <Pagination page={eventsPage} pageSize={PAGE_SIZE} count={events.data.count} onChange={setEventsPage} busy={events.isPlaceholderData} />
            )}
          </>
        )}
      </section>
    </div>
  );
}

export { IssueDetailPage };
