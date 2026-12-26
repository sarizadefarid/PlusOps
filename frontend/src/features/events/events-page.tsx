import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useWorkspace } from "@/app/providers/workspace-provider";
import { useProject, useProjectName, useProjectOptions } from "@/hooks/use-projects";
import { ProjectPicker } from "@/components/project-picker";
import { Modal } from "@/components/ui/modal";
import {
  EmptyState,
  ErrorState,
  Filter,
  JsonBlock,
  Level,
  PageHeader,
  Pagination,
  SearchInput,
  Skeleton,
  TableSkeleton,
  useOutOfRangePage,
} from "@/components/ui/data-states";
import { formatDateTime, formatNumber } from "@/lib/format";
import { oneOf, parsePeriod, usePeriodBounds } from "@/lib/url-state";
import { eventsApi, type EventFilters, type WorkspaceEventFilters } from "@/services/api/events";
import { keepWithinScope, qk } from "@/services/api/query-keys";
import type { EventCategory, EventLevel } from "@/types";

const PAGE_SIZE = 20;
const levelOptions = [
  { value: "", label: "All" },
  { value: "fatal", label: "Fatal" },
  { value: "error", label: "Error" },
  { value: "warning", label: "Warning" },
  { value: "info", label: "Info" },
  { value: "debug", label: "Debug" },
];
const categoryOptions = [
  { value: "", label: "All" },
  { value: "technical", label: "Technical" },
  { value: "custom", label: "Custom" },
];
const periodOptions = [
  { value: "", label: "Any time" },
  { value: "24h", label: "Last 24 hours" },
  { value: "7d", label: "Last 7 days" },
  { value: "30d", label: "Last 30 days" },
];
const sortOptions = [
  { value: "-received_at", label: "Newest received" },
  { value: "received_at", label: "Oldest received" },
  { value: "-occurred_at", label: "Newest occurred" },
  { value: "occurred_at", label: "Oldest occurred" },
];
const LEVELS = ["", "fatal", "error", "warning", "info", "debug"] as const satisfies readonly ("" | EventLevel)[];
const CATEGORIES = ["", "technical", "custom"] as const satisfies readonly ("" | EventCategory)[];
const ORDERINGS = sortOptions.map((o) => o.value) as NonNullable<EventFilters["ordering"]>[];

/**
 * Events across the whole workspace (GET /workspaces/{w}/events/). The project
 * filter is optional; the environment filter and the all-time category totals
 * need a project because they are per project.
 */
function EventsPage() {
  const w = useWorkspace().id;
  const [params, setParams] = useSearchParams();
  const projectId = params.get("project") ?? "";
  const project = useProject(projectId || null);
  const options = useProjectOptions();
  const page = Math.max(1, Number(params.get("page")) || 1);
  const level = oneOf(params.get("level"), LEVELS, "");
  const category = oneOf(params.get("category"), CATEGORIES, "");
  const environmentId = params.get("environment") ?? "";
  const search = params.get("q") ?? "";
  const period = parsePeriod(params.get("period"));
  const ordering = oneOf(params.get("sort"), ORDERINGS, "-received_at");
  const bounds = usePeriodBounds(period);
  const [openEvent, setOpenEvent] = useState<{ projectId: string; eventId: string } | null>(null);

  const setParam = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.delete("page");
    if (key === "project") next.delete("environment");
    setParams(next, { replace: key === "q" });
  };

  const environment = project.data?.environments.find((env) => env.id === environmentId);
  const filters: WorkspaceEventFilters = {
    page,
    page_size: PAGE_SIZE,
    project_id: projectId || undefined,
    level: (level || undefined) as EventLevel | undefined,
    category: (category || undefined) as EventCategory | undefined,
    environment_id: environment?.id,
    search: search.trim() || undefined,
    ordering,
    from_date: bounds?.start,
    to_date: bounds?.end,
  };
  const listKey = [...qk.events(w), "workspace-list", filters];
  const list = useQuery({
    queryKey: listKey,
    queryFn: () => eventsApi.listWorkspace(w, filters),
    placeholderData: keepWithinScope(listKey, 3),
  });
  useOutOfRangePage(list.error, page, (p) => setParam("page", String(p)));
  const stats = useQuery({
    queryKey: [...qk.events(w), projectId, "stats"],
    queryFn: () => eventsApi.stats(w, projectId),
    enabled: !!project.data,
  });
  const filtered = !!(search || level || category || environmentId || period || projectId);
  const noProjects = options.isSuccess && options.data.length === 0 && !projectId;


  return (
    <div>
      <PageHeader title="Events" description="Search and inspect telemetry from your applications." />
      <div className="mt-5 flex flex-wrap items-center gap-2">
        <SearchInput value={search} onChange={(v) => setParam("q", v)} placeholder="Search message or event type…" />
        <ProjectPicker value={projectId} onChange={(v) => setParam("project", v)} />
        <Filter label="Level" value={level} options={levelOptions} onChange={(v) => setParam("level", v)} />
        <Filter label="Category" value={category} options={categoryOptions} onChange={(v) => setParam("category", v)} />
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
        <Filter label="Received" value={period} options={periodOptions} onChange={(v) => setParam("period", v)} />
        <Filter label="Sort" value={ordering} options={sortOptions} onChange={(v) => setParam("sort", v)} />
        <span className="ml-auto text-xs text-muted-foreground">
          {list.isSuccess ? `${formatNumber(list.data.count)} events` : ""}
        </span>
      </div>
      {stats.isSuccess && stats.data.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2 text-xs text-muted-foreground">
          <span>All time:</span>
          {stats.data.map((row) => (
            <span key={row.category} className="rounded border border-border bg-surface px-1.5 py-0.5 capitalize">
              {row.category} {formatNumber(row.count)}
            </span>
          ))}
        </div>
      )}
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
                description="Create a project and send events with its ingestion key."
                action={<Link to="/projects" className="text-xs text-primary">Go to projects →</Link>}
              />
            ) : (
              <EmptyState
                title="No events found"
                description={filtered ? "Try changing the search or filters." : "This workspace hasn’t received any events yet."}
              />
            )
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Received</th>
                  {!projectId && <th>Project</th>}
                  <th>Level</th>
                  <th>Message</th>
                  <th>Type</th>
                  <th>Environment</th>
                  <th>Release</th>
                </tr>
              </thead>
              <tbody>
                {list.data.results.map((event) => (
                  <tr
                    key={event.id}
                    onClick={() => setOpenEvent({ projectId: event.project, eventId: event.id })}
                    className="cursor-pointer"
                  >
                    <td className="font-mono text-[11px]">{formatDateTime(event.received_at)}</td>
                    {!projectId && (
                      <td className="max-w-[160px] truncate">
                        <ProjectName projectId={event.project} />
                      </td>
                    )}
                    <td>
                      <Level value={event.level} />
                    </td>
                    <td className="max-w-[440px] truncate font-medium text-foreground">
                      <button className="max-w-full truncate text-left hover:text-primary">
                        {event.message || "(no message)"}
                      </button>
                    </td>
                    <td>{event.event_type}</td>
                    <td className="capitalize">{event.environment_name}</td>
                    <td>{event.release || "—"}</td>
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
      {openEvent && (
        <EventDetail
          projectId={openEvent.projectId}
          eventId={openEvent.eventId}
          onClose={() => setOpenEvent(null)}
        />
      )}
    </div>
  );
}

function ProjectName({ projectId }: { projectId: string }) {
  return <>{useProjectName(projectId)}</>;
}

function EventDetail({
  projectId,
  eventId,
  onClose,
}: {
  projectId: string;
  eventId: string;
  onClose: () => void;
}) {
  const w = useWorkspace().id;
  const event = useQuery({
    queryKey: [...qk.events(w), projectId, "detail", eventId],
    queryFn: () => eventsApi.get(w, projectId, eventId),
  });
  return (
    <Modal title="Event details" onClose={onClose} wide>
      {event.isPending ? (
        <Skeleton className="mt-4 h-60 w-full" />
      ) : event.isError ? (
        <ErrorState error={event.error} onRetry={() => void event.refetch()} compact />
      ) : (
        <div className="mt-4 space-y-3 text-xs">
          <dl className="grid grid-cols-[120px_1fr] gap-x-3 gap-y-1.5">
            {(
              [
                ["Event ID", event.data.id],
                ["Type", event.data.event_type],
                ["Category", event.data.category],
                ["Level", event.data.level || "—"],
                ["Environment", event.data.environment_name],
                ["Occurred", formatDateTime(event.data.occurred_at)],
                ["Received", formatDateTime(event.data.received_at)],
                ["Release", event.data.release || "—"],
                ["SDK", [event.data.sdk_name, event.data.sdk_version].filter(Boolean).join(" ") || "—"],
                ["External ID", event.data.external_id || "—"],
              ] as const
            ).map(([label, value]) => (
              <div key={label} className="contents">
                <dt className="text-muted-foreground">{label}</dt>
                <dd className="break-all font-mono text-xs">{value}</dd>
              </div>
            ))}
          </dl>
          {event.data.message && <p className="break-words text-foreground">{event.data.message}</p>}
          <div className="text-xs font-medium text-muted-foreground">Payload</div>
          <JsonBlock value={event.data.payload} />
          <div className="text-xs font-medium text-muted-foreground">Context</div>
          <JsonBlock value={event.data.context} />
        </div>
      )}
    </Modal>
  );
}

export { EventsPage };
