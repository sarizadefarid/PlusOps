import { useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { format, parseISO } from "date-fns";
import {
  ArrowDownRight,
  ArrowRight,
  Clock3,
  Ellipsis,
  RefreshCw,
  ShieldAlert,
  Zap,
} from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useAuth } from "@/app/providers/auth-provider";
import { useWorkspace, useWorkspaceAccess } from "@/app/providers/workspace-provider";
import { useProject } from "@/hooks/use-projects";
import { ProjectName, ProjectPicker } from "@/components/project-picker";
import { analyticsApi, type AnalyticsScope } from "@/services/api/analytics";
import { qk } from "@/services/api/query-keys";
import { ErrorState, Skeleton } from "@/components/ui/data-states";
import { Button } from "@/components/ui/button";
import {
  formatNumber,
  rangeBounds,
  rangeOptions,
  timeAgo,
  type RangeKey,
} from "@/lib/format";
import { cn } from "@/lib/utils";
import { oneOf, uuidParam } from "@/lib/url-state";
import { ApiError } from "@/services/api/errors";
import type { AnalyticsInterval } from "@/types";

const levelColors: Record<string, string> = {
  fatal: "#f43f5e",
  error: "#fb7185",
  warning: "#fbbf24",
  info: "#60a5fa",
  debug: "#a78bfa",
  "": "#858d99",
};
const intervalFor: Record<RangeKey, AnalyticsInterval> = {
  "24h": "hour",
  "7d": "hour",
  "30d": "day",
};
const tooltipStyle = {
  background: "#171b21",
  border: "1px solid #303640",
  borderRadius: 6,
  fontSize: 11,
};

function greeting(date: Date) {
  const hour = date.getHours();
  return hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
}

const RANGES = ["24h", "7d", "30d"] as const;

function DashboardPage() {
  const { user } = useAuth();
  const w = useWorkspace().id;
  const { can, isLoading: accessLoading } = useWorkspaceAccess();
  // Filters live in the URL: shareable, kept on reload and on Back/Forward.
  const [params, setParams] = useSearchParams();
  const range = oneOf<RangeKey>(params.get("range"), RANGES, "24h");
  const projectId = uuidParam(params.get("project"));
  const environmentId = projectId ? uuidParam(params.get("environment")) : "";
  const setFilters = (changes: Record<string, string>) => {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    setParams(next, { replace: true });
  };
  const [now, setNow] = useState(() => Date.now());
  const selectedProject = useProject(projectId || null).data;
  const bounds = useMemo(() => rangeBounds(range, now), [range, now]);
  const scope: AnalyticsScope = {
    project_id: projectId || undefined,
    environment_id: environmentId || undefined,
  };
  const ranged = { ...scope, ...bounds };
  const allowed = can("analytics.read");
  const base = qk.analytics(w);

  const overview = useQuery({
    queryKey: [...base, "overview", ranged],
    queryFn: () => analyticsApi.overview(w, ranged),
    enabled: allowed,
  });
  const series = useQuery({
    queryKey: [...base, "timeseries", ranged, intervalFor[range]],
    queryFn: () => analyticsApi.timeseries(w, { ...ranged, interval: intervalFor[range] }),
    enabled: allowed,
  });
  const breakdown = useQuery({
    queryKey: [...base, "events", ranged],
    queryFn: () => analyticsApi.events(w, ranged),
    enabled: allowed,
  });
  const issueStats = useQuery({
    queryKey: [...base, "issues", scope],
    queryFn: () => analyticsApi.issues(w, scope),
    enabled: allowed,
  });
  const comparison = useQuery({
    queryKey: [...base, "projects", { project_id: scope.project_id, ...bounds }],
    queryFn: () => analyticsApi.projects(w, { project_id: scope.project_id, ...bounds }),
    enabled: allowed,
  });

  const trend = useMemo(
    () =>
      (series.data ?? []).map((point) => ({
        time: format(parseISO(point.bucket), intervalFor[range] === "hour" && range === "24h" ? "HH:mm" : "MMM d"),
        events: point.events,
        errors: point.errors,
      })),
    [series.data, range],
  );
  const distribution = useMemo(() => {
    const levels = breakdown.data?.levels ?? [];
    const total = levels.reduce((sum, row) => sum + row.count, 0);
    return levels.map((row) => ({
      name: row.level || "unspecified",
      value: row.count,
      percent: total ? Math.round((row.count * 1000) / total) / 10 : 0,
      color: levelColors[row.level] ?? "#858d99",
    }));
  }, [breakdown.data]);
  const rangeLabel = rangeOptions.find((r) => r.value === range)?.label ?? range;
  const updatedAt = overview.dataUpdatedAt ? new Date(overview.dataUpdatedAt) : null;
  const refreshing =
    overview.isFetching ||
    series.isFetching ||
    breakdown.isFetching ||
    comparison.isFetching ||
    issueStats.isFetching;

  return (
    <div>
      <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="mb-1 flex items-center gap-2 text-xs text-muted-foreground">
            <span className={cn("size-1.5 rounded-full", refreshing ? "bg-amber-300" : "bg-emerald-400")} />
            {refreshing ? "Updating…" : updatedAt ? `Updated ${format(updatedAt, "HH:mm")}` : "Live data"}
          </div>
          <h1 className="text-[25px] font-semibold tracking-tight">
            {greeting(new Date())}
            {user?.firstName ? `, ${user.firstName}` : ""}
          </h1>
          <p className="mt-1 text-[13px] text-muted-foreground">
            A clear view of application health across your workspace.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <ProjectPicker
            value={projectId}
            onChange={(id) => setFilters({ project: id, environment: "" })}
          />
          <select
            aria-label="Environment filter"
            value={environmentId}
            onChange={(e) => setFilters({ environment: e.target.value })}
            disabled={!selectedProject}
            title={selectedProject ? undefined : "Select a project to filter by environment"}
            className="control-select disabled:opacity-50"
          >
            <option value="">All environments</option>
            {(selectedProject?.environments ?? []).map((env) => (
              <option key={env.id} value={env.id}>
                {env.name}
              </option>
            ))}
          </select>
          <select
            aria-label="Time range"
            value={range}
            onChange={(e) => setFilters({ range: e.target.value === "24h" ? "" : e.target.value })}
            className="control-select"
          >
            {rangeOptions.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
          <Button
            variant="secondary"
            size="sm"
            className="h-[34px]"
            onClick={() => {
              // New bounds refetch the ranged queries; the all-time issue lists
              // have no bounds in their key, so refetch them explicitly.
              setNow(Date.now());
              void issueStats.refetch();
            }}
            aria-label="Refresh"
          >
            <RefreshCw size={13} className={refreshing ? "animate-spin" : ""} />
          </Button>
        </div>
      </div>
      {!allowed && !accessLoading ? (
        <div className="rounded-lg border border-border bg-surface">
          <ErrorState error={new ApiError("Your role can’t view workspace analytics.", 403)} />
        </div>
      ) : overview.isError ? (
        <div className="rounded-lg border border-border bg-surface">
          <ErrorState error={overview.error} onRetry={() => void overview.refetch()} />
        </div>
      ) : (
        <>
          <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {[
              {
                label: "Total events",
                value: formatNumber(overview.data?.events.total),
                detail: overview.data
                  ? `${formatNumber(overview.data.events.errors)} errors · ${formatNumber(overview.data.events.warnings)} warnings`
                  : "",
                icon: Zap,
              },
              {
                label: "Unresolved issues",
                value: formatNumber(overview.data?.issues.unresolved),
                detail: overview.data
                  ? `${formatNumber(overview.data.issues.total)} new in range`
                  : "",
                icon: Ellipsis,
              },
              {
                label: "Error rate",
                value: overview.data ? `${overview.data.events.error_rate}%` : "—",
                detail: "Error and fatal events",
                icon: ArrowDownRight,
              },
              {
                label: "Critical issues",
                value: formatNumber(overview.data?.issues.critical),
                detail: overview.data
                  ? `${overview.data.scope.project_count} projects · ${overview.data.scope.environment_count} environments`
                  : "",
                icon: ShieldAlert,
              },
            ].map((item) => (
              <article key={item.label} className="rounded-lg border border-border bg-surface p-4">
                <div className="flex items-center justify-between text-xs text-muted-foreground">
                  <span>{item.label}</span>
                  <item.icon size={15} />
                </div>
                <div className="mt-4 flex items-baseline gap-2">
                  {overview.isPending ? (
                    <Skeleton className="h-7 w-20" />
                  ) : (
                    <strong className="text-[25px] font-semibold tracking-tight">{item.value}</strong>
                  )}
                </div>
                <p className="mt-1 text-xs text-muted-foreground">
                  {item.detail || `Last ${rangeLabel}`}
                </p>
              </article>
            ))}
          </section>
          <p className="mt-2 text-[11px] text-muted-foreground">
            Issue counts use each issue’s first-seen time; unresolved and critical counts are issues first seen in the last {rangeLabel}.
          </p>
          <section className="mt-4 grid gap-4 xl:grid-cols-[minmax(0,1.65fr)_minmax(290px,1fr)]">
            <article className="rounded-lg border border-border bg-surface p-4 md:p-5">
              <div>
                <h2 className="text-sm font-medium">Event volume</h2>
                <p className="mt-1 text-xs text-muted-foreground">
                  Events and errors · {selectedProject?.name ?? "All projects"} · last {rangeLabel}
                </p>
              </div>
              <div className="mt-5 h-[230px] w-full">
                {series.isPending ? (
                  <Skeleton className="h-full w-full" />
                ) : series.isError ? (
                  <ErrorState error={series.error} onRetry={() => void series.refetch()} compact />
                ) : trend.every((p) => p.events === 0) ? (
                  <ChartEmpty text="No events in this range." />
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={trend} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                      <defs>
                        <linearGradient id="eventFill" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stopColor="#a3e635" stopOpacity={0.18} />
                          <stop offset="95%" stopColor="#a3e635" stopOpacity={0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid stroke="#232830" strokeDasharray="3 4" vertical={false} />
                      <XAxis
                        dataKey="time"
                        tickLine={false}
                        axisLine={false}
                        tick={{ fill: "#858d99", fontSize: 10 }}
                        tickMargin={10}
                        minTickGap={24}
                      />
                      <YAxis
                        tickLine={false}
                        axisLine={false}
                        allowDecimals={false}
                        tick={{ fill: "#858d99", fontSize: 10 }}
                      />
                      <Tooltip contentStyle={tooltipStyle} labelStyle={{ color: "#aeb5bf" }} />
                      <Area
                        type="monotone"
                        dataKey="events"
                        name="Events"
                        stroke="#a3e635"
                        strokeWidth={2}
                        fill="url(#eventFill)"
                        activeDot={{ r: 4, fill: "#a3e635", stroke: "#101318", strokeWidth: 2 }}
                      />
                      <Area
                        type="monotone"
                        dataKey="errors"
                        name="Errors"
                        stroke="#fb7185"
                        strokeWidth={1.5}
                        fill="transparent"
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                )}
              </div>
            </article>
            <article className="rounded-lg border border-border bg-surface p-4 md:p-5">
              <div>
                <h2 className="text-sm font-medium">Event distribution</h2>
                <p className="mt-1 text-xs text-muted-foreground">By event level</p>
              </div>
              {breakdown.isPending ? (
                <Skeleton className="mt-4 h-[168px] w-full" />
              ) : breakdown.isError ? (
                <ErrorState error={breakdown.error} onRetry={() => void breakdown.refetch()} compact />
              ) : !distribution.length ? (
                <div className="h-[168px]">
                  <ChartEmpty text="No events in this range." />
                </div>
              ) : (
                <>
                  <div className="relative mt-1 h-[168px]">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={distribution}
                          dataKey="value"
                          nameKey="name"
                          innerRadius={52}
                          outerRadius={72}
                          paddingAngle={3}
                          stroke="none"
                        >
                          {distribution.map((entry) => (
                            <Cell key={entry.name} fill={entry.color} />
                          ))}
                        </Pie>
                        <Tooltip contentStyle={tooltipStyle} />
                      </PieChart>
                    </ResponsiveContainer>
                    <div className="pointer-events-none absolute inset-0 grid place-items-center text-center">
                      <div>
                        <div className="text-2xl font-semibold">
                          {formatNumber(overview.data?.events.total)}
                        </div>
                        <div className="text-[11px] text-muted-foreground">total events</div>
                      </div>
                    </div>
                  </div>
                  <div className="mt-1 space-y-2">
                    {distribution.map((x) => (
                      <div key={x.name} className="flex items-center justify-between text-xs">
                        <span className="flex items-center gap-2 capitalize text-muted-foreground">
                          <span className="size-2 rounded-full" style={{ backgroundColor: x.color }} />
                          {x.name}
                        </span>
                        <span>
                          {x.percent}% <span className="text-muted-foreground">({formatNumber(x.value)})</span>
                        </span>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </article>
          </section>
          <section className="mt-4 grid gap-4 xl:grid-cols-[minmax(0,1.4fr)_minmax(330px,1fr)]">
            <article className="overflow-hidden rounded-lg border border-border bg-surface">
              <div className="flex items-center justify-between border-b border-border px-4 py-4 md:px-5">
                <div>
                  <h2 className="text-sm font-medium">Top issues</h2>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Most frequent issues (all time)
                  </p>
                </div>
                <Link
                  to="/issues"
                  className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
                >
                  All issues <ArrowRight size={13} />
                </Link>
              </div>
              {issueStats.isPending ? (
                <ListSkeleton />
              ) : issueStats.isError ? (
                <ErrorState error={issueStats.error} onRetry={() => void issueStats.refetch()} compact />
              ) : !issueStats.data.top.length ? (
                <ChartEmpty text="No issues yet. Issues are grouped from error events." padded />
              ) : (
                <div className="divide-y divide-border">
                  {issueStats.data.top.slice(0, 5).map((issue) => (
                    <Link
                      to={`/projects/${issue.project_id}/issues/${issue.id}`}
                      key={issue.id}
                      className="grid grid-cols-[1fr_auto] items-center gap-3 px-4 py-3.5 hover:bg-surface-hover/60 md:grid-cols-[1fr_105px_90px]"
                    >
                      <div className="flex min-w-0 items-start gap-2.5">
                        <span
                          className={cn(
                            "mt-1.5 size-1.5 shrink-0 rounded-full",
                            issue.status === "resolved"
                              ? "bg-emerald-400"
                              : issue.priority === "critical" || issue.priority === "high"
                                ? "bg-rose-400"
                                : "bg-amber-300",
                          )}
                        />
                        <div className="min-w-0">
                          <div className="truncate text-xs font-medium">{issue.title}</div>
                          <div className="mt-1 truncate text-[11px] text-muted-foreground">
                            <ProjectName projectId={issue.project_id} /> · {issue.status} · {issue.priority}
                          </div>
                        </div>
                      </div>
                      <span className="hidden text-right text-xs text-muted-foreground md:block">
                        {formatNumber(issue.occurrence_count)} events
                      </span>
                      <span className="text-right text-[11px] text-muted-foreground">
                        {timeAgo(issue.last_seen)}
                      </span>
                    </Link>
                  ))}
                </div>
              )}
            </article>
            <article className="overflow-hidden rounded-lg border border-border bg-surface">
              <div className="flex items-center justify-between border-b border-border px-4 py-4">
                <div>
                  <h2 className="text-sm font-medium">Project health</h2>
                  <p className="mt-1 text-xs text-muted-foreground">Errors in the last {rangeLabel}</p>
                </div>
                <Link to="/projects" className="text-xs text-muted-foreground hover:text-foreground">
                  View projects
                </Link>
              </div>
              {comparison.isPending ? (
                <ListSkeleton />
              ) : comparison.isError ? (
                <ErrorState error={comparison.error} onRetry={() => void comparison.refetch()} compact />
              ) : !comparison.data.length ? (
                <ChartEmpty text="No active projects yet." padded />
              ) : (
                <div className="divide-y divide-border">
                  {comparison.data.slice(0, 6).map((p) => {
                    const tone = p.critical_issues > 0 || p.error_rate >= 5 ? "bad" : p.errors > 0 ? "warn" : "good";
                    return (
                      <Link
                        to={`/projects/${p.project_id}`}
                        key={p.project_id}
                        className="flex items-center justify-between px-4 py-3.5 hover:bg-surface-hover/60"
                      >
                        <div className="flex min-w-0 items-center gap-2.5">
                          <span
                            className={cn(
                              "size-1.5 shrink-0 rounded-full",
                              tone === "good" ? "bg-emerald-400" : tone === "warn" ? "bg-amber-300" : "bg-rose-400",
                            )}
                          />
                          <div className="min-w-0">
                            <div className="truncate text-xs font-medium">{p.project_name}</div>
                            <div className="mt-1 text-[11px] text-muted-foreground">
                              {formatNumber(p.events)} events · {formatNumber(p.unresolved_issues)} unresolved
                            </div>
                          </div>
                        </div>
                        <span
                          className={cn(
                            "text-[11px]",
                            tone === "good" ? "text-emerald-300" : tone === "warn" ? "text-amber-300" : "text-rose-300",
                          )}
                        >
                          {p.error_rate}% errors
                        </span>
                      </Link>
                    );
                  })}
                </div>
              )}
            </article>
          </section>
          <section className="mt-4 overflow-hidden rounded-lg border border-border bg-surface">
            <div className="flex items-center justify-between border-b border-border px-4 py-4">
              <div>
                <h2 className="text-sm font-medium">Recently resolved</h2>
                <p className="mt-1 text-xs text-muted-foreground">Issues your team closed most recently</p>
              </div>
              <Link
                to="/issues?status=resolved"
                className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
              >
                All resolved <ArrowRight size={13} />
              </Link>
            </div>
            {issueStats.isPending ? (
              <ListSkeleton />
            ) : issueStats.isError ? null : !issueStats.data.recently_resolved.length ? (
              <ChartEmpty text="No resolved issues yet." padded />
            ) : (
              <div className="divide-y divide-border">
                {issueStats.data.recently_resolved.slice(0, 5).map((issue) => (
                  <Link
                    key={issue.id}
                    to={`/projects/${issue.project_id}/issues/${issue.id}`}
                    className="grid grid-cols-[1fr_auto] items-center gap-3 px-4 py-3 hover:bg-surface-hover/60 md:grid-cols-[1fr_160px_110px]"
                  >
                    <span className="flex min-w-0 items-center gap-2 truncate text-xs">
                      <span className="size-1.5 shrink-0 rounded-full bg-emerald-400" />
                      {issue.title}
                    </span>
                    <span className="hidden text-xs text-muted-foreground md:block">
                      <ProjectName projectId={issue.project_id} />
                    </span>
                    <span className="justify-self-end text-[11px] text-muted-foreground">
                      {timeAgo(issue.resolved_at)}
                    </span>
                  </Link>
                ))}
              </div>
            )}
          </section>
        </>
      )}
      <footer className="mt-7 flex items-center justify-between border-t border-border pt-4 text-[11px] text-muted-foreground">
        <span className="flex items-center gap-1.5">
          <Clock3 size={12} />
          Times shown in your browser’s time zone · buckets in UTC
        </span>
        <span>Live workspace analytics</span>
      </footer>
    </div>
  );
}

function ChartEmpty({ text, padded = false }: { text: string; padded?: boolean }) {
  return (
    <div
      className={cn(
        "grid h-full place-items-center text-center text-xs text-muted-foreground",
        padded && "p-10",
      )}
    >
      {text}
    </div>
  );
}

function ListSkeleton() {
  return (
    <div className="space-y-3 p-4">
      {[0, 1, 2].map((i) => (
        <Skeleton key={i} className="h-8 w-full" />
      ))}
    </div>
  );
}

export { DashboardPage };
