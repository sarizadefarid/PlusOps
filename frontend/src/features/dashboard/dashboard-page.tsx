import { useState } from "react";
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
import {
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  Clock3,
  Ellipsis,
  Users,
  Zap,
} from "lucide-react";
import { Link } from "react-router-dom";
import {
  metrics,
  issues,
  events,
  projects,
} from "@/services/adapters/mock-data";
import { cn } from "@/lib/utils";

const trend = [
  { time: "00:00", events: 420 },
  { time: "02:00", events: 360 },
  { time: "04:00", events: 310 },
  { time: "06:00", events: 390 },
  { time: "08:00", events: 620 },
  { time: "10:00", events: 840 },
  { time: "12:00", events: 760 },
  { time: "14:00", events: 1050 },
  { time: "16:00", events: 910 },
  { time: "18:00", events: 1120 },
  { time: "20:00", events: 980 },
  { time: "22:00", events: 870 },
];
const distribution = [
  { name: "Errors", value: 12, color: "#fb7185" },
  { name: "Warnings", value: 28, color: "#fbbf24" },
  { name: "Info", value: 60, color: "#60a5fa" },
];

function DashboardPage() {
  const [range, setRange] = useState("24 hours");
  const [environment, setEnvironment] = useState("production");
  const [project, setProject] = useState("All projects");
  const [menu, setMenu] = useState(false);
  return (
    <div>
      <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="mb-1 flex items-center gap-2 text-xs text-muted-foreground">
            <span className="size-1.5 rounded-full bg-emerald-400" />
            All systems operational<span className="text-border">·</span>Updated
            just now
          </div>
          <h1 className="text-[25px] font-semibold tracking-tight">
            Good afternoon, Farid
          </h1>
          <p className="mt-1 text-[13px] text-muted-foreground">
            A clear view of application health across your workspace.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <select
            aria-label="Project filter"
            value={project}
            onChange={(e) => setProject(e.target.value)}
            className="control-select"
          >
            {["All projects", ...projects.map((p) => p.name)].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
          <select
            aria-label="Environment filter"
            value={environment}
            onChange={(e) => setEnvironment(e.target.value)}
            className="control-select"
          >
            {["production", "staging", "development"].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
          <select
            aria-label="Time range"
            value={range}
            onChange={(e) => setRange(e.target.value)}
            className="control-select"
          >
            {["24 hours", "7 days", "30 days"].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        </div>
      </div>
      <div className="mb-3 flex items-center gap-1.5 text-[10px] text-muted-foreground">
        <span className="rounded bg-amber-400/10 px-1.5 py-0.5 text-amber-200">
          DEMO DATA
        </span>{" "}
        These metrics are illustrative preview data.
      </div>
      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {[
          {
            label: "Total events",
            value: metrics.totalEvents.toLocaleString(),
            delta: "+8.2%",
            up: true,
            icon: Zap,
          },
          {
            label: "Unresolved issues",
            value: String(metrics.unresolvedIssues),
            delta: "−3 this week",
            up: false,
            icon: Ellipsis,
          },
          {
            label: "Error rate",
            value: `${metrics.errorRate}%`,
            delta: "−0.03%",
            up: false,
            icon: ArrowDownRight,
          },
          {
            label: "Affected users",
            value: metrics.affectedUsers.toLocaleString(),
            delta: "+2.1%",
            up: true,
            icon: Users,
          },
        ].map((item, i) => (
          <article
            key={item.label}
            className="rounded-lg border border-border bg-surface p-4"
          >
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>{item.label}</span>
              <item.icon size={15} />
            </div>
            <div className="mt-4 flex items-baseline gap-2">
              <strong className="text-[25px] font-semibold tracking-tight">
                {item.value}
              </strong>
              <span
                className={cn(
                  "text-[11px]",
                  item.up ? "text-sky-300" : "text-emerald-300",
                )}
              >
                {item.delta}
              </span>
            </div>
            <p className="mt-1 text-[11px] text-muted-foreground">
              vs. previous {range}
              {i === 1 ? " · across all projects" : ""}
            </p>
          </article>
        ))}
      </section>
      <section className="mt-4 grid gap-4 xl:grid-cols-[minmax(0,1.65fr)_minmax(290px,1fr)]">
        <article className="rounded-lg border border-border bg-surface p-4 md:p-5">
          <div className="flex items-start justify-between">
            <div>
              <h2 className="text-sm font-medium">Event volume</h2>
              <p className="mt-1 text-xs text-muted-foreground">
                Incoming events · {project} · {environment}
              </p>
            </div>
            <button
              className="text-muted-foreground hover:text-foreground"
              onClick={() => setMenu(!menu)}
              aria-label="Chart options"
            >
              <Ellipsis size={18} />
            </button>
          </div>
          <div className="mt-5 h-[230px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart
                data={trend}
                margin={{ top: 8, right: 8, left: -18, bottom: 0 }}
              >
                <defs>
                  <linearGradient id="eventFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#a3e635" stopOpacity={0.18} />
                    <stop offset="95%" stopColor="#a3e635" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid
                  stroke="#232830"
                  strokeDasharray="3 4"
                  vertical={false}
                />
                <XAxis
                  dataKey="time"
                  tickLine={false}
                  axisLine={false}
                  tick={{ fill: "#858d99", fontSize: 10 }}
                  tickMargin={10}
                />
                <YAxis
                  tickLine={false}
                  axisLine={false}
                  tick={{ fill: "#858d99", fontSize: 10 }}
                />
                <Tooltip
                  contentStyle={{
                    background: "#171b21",
                    border: "1px solid #303640",
                    borderRadius: 6,
                    fontSize: 11,
                  }}
                  labelStyle={{ color: "#aeb5bf" }}
                />
                <Area
                  type="monotone"
                  dataKey="events"
                  stroke="#a3e635"
                  strokeWidth={2}
                  fill="url(#eventFill)"
                  activeDot={{
                    r: 4,
                    fill: "#a3e635",
                    stroke: "#101318",
                    strokeWidth: 2,
                  }}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </article>
        <article className="rounded-lg border border-border bg-surface p-4 md:p-5">
          <div>
            <h2 className="text-sm font-medium">Event distribution</h2>
            <p className="mt-1 text-xs text-muted-foreground">
              By event severity
            </p>
          </div>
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
                <Tooltip
                  contentStyle={{
                    background: "#171b21",
                    border: "1px solid #303640",
                    borderRadius: 6,
                    fontSize: 11,
                  }}
                />
              </PieChart>
            </ResponsiveContainer>
            <div className="pointer-events-none absolute inset-0 grid place-items-center text-center">
              <div>
                <div className="text-2xl font-semibold">
                  {metrics.totalEvents.toLocaleString()}
                </div>
                <div className="text-[10px] text-muted-foreground">
                  total events
                </div>
              </div>
            </div>
          </div>
          <div className="mt-1 space-y-2">
            {distribution.map((x) => (
              <div
                key={x.name}
                className="flex items-center justify-between text-xs"
              >
                <span className="flex items-center gap-2 text-muted-foreground">
                  <span
                    className="size-2 rounded-full"
                    style={{ backgroundColor: x.color }}
                  />
                  {x.name}
                </span>
                <span>{x.value}%</span>
              </div>
            ))}
          </div>
        </article>
      </section>
      <section className="mt-4 grid gap-4 xl:grid-cols-[minmax(0,1.4fr)_minmax(330px,1fr)]">
        <article className="overflow-hidden rounded-lg border border-border bg-surface">
          <div className="flex items-center justify-between border-b border-border px-4 py-4 md:px-5">
            <div>
              <h2 className="text-sm font-medium">Recent issues</h2>
              <p className="mt-1 text-xs text-muted-foreground">
                Issues needing attention
              </p>
            </div>
            <Link
              to="/issues"
              className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
            >
              All issues <ArrowRight size={13} />
            </Link>
          </div>
          <div className="divide-y divide-border">
            {issues.slice(0, 3).map((issue) => (
              <Link
                to={`/issues/${issue.id}`}
                key={issue.id}
                className="grid grid-cols-[1fr_auto] items-center gap-3 px-4 py-3.5 hover:bg-surface-hover/60 md:grid-cols-[1fr_105px_72px]"
              >
                <div className="flex min-w-0 items-start gap-2.5">
                  <span
                    className={cn(
                      "mt-1.5 size-1.5 shrink-0 rounded-full",
                      issue.level === "error" ? "bg-rose-400" : "bg-amber-300",
                    )}
                  />
                  <div className="min-w-0">
                    <div className="truncate text-xs font-medium">
                      {issue.title}
                    </div>
                    <div className="mt-1 truncate text-[10px] text-muted-foreground">
                      {issue.project} · {issue.type}
                    </div>
                  </div>
                </div>
                <span className="hidden text-right text-xs text-muted-foreground md:block">
                  {issue.events.toLocaleString()} events
                </span>
                <span className="text-right text-[10px] text-muted-foreground">
                  {issue.lastSeen}
                </span>
              </Link>
            ))}
          </div>
        </article>
        <article className="overflow-hidden rounded-lg border border-border bg-surface">
          <div className="flex items-center justify-between border-b border-border px-4 py-4">
            <div>
              <h2 className="text-sm font-medium">Project health</h2>
              <p className="mt-1 text-xs text-muted-foreground">
                Services in {environment}
              </p>
            </div>
            <Link
              to="/projects"
              className="text-xs text-muted-foreground hover:text-foreground"
            >
              View projects
            </Link>
          </div>
          <div className="divide-y divide-border">
            {projects.map((p) => (
              <Link
                to={`/projects/${p.id}`}
                key={p.id}
                className="flex items-center justify-between px-4 py-3.5 hover:bg-surface-hover/60"
              >
                <div className="flex items-center gap-2.5">
                  <span
                    className={cn(
                      "size-1.5 rounded-full",
                      p.status === "healthy"
                        ? "bg-emerald-400"
                        : "bg-amber-300",
                    )}
                  />
                  <div>
                    <div className="text-xs font-medium">{p.name}</div>
                    <div className="mt-1 text-[10px] text-muted-foreground">
                      {p.platform} · {p.events24h.toLocaleString()} events
                    </div>
                  </div>
                </div>
                <span
                  className={cn(
                    "text-[10px]",
                    p.status === "healthy"
                      ? "text-emerald-300"
                      : "text-amber-300",
                  )}
                >
                  {p.errorRate}% errors
                </span>
              </Link>
            ))}
          </div>
        </article>
      </section>
      <section className="mt-4 overflow-hidden rounded-lg border border-border bg-surface">
        <div className="flex items-center justify-between border-b border-border px-4 py-4">
          <div>
            <h2 className="text-sm font-medium">Recent events</h2>
            <p className="mt-1 text-xs text-muted-foreground">
              Latest activity across your applications
            </p>
          </div>
          <Link
            to="/events"
            className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
          >
            Explore events <ArrowRight size={13} />
          </Link>
        </div>
        <div className="divide-y divide-border">
          {events.map((event) => (
            <div
              key={event.id}
              className="grid grid-cols-[65px_1fr_auto] items-center gap-3 px-4 py-3 md:grid-cols-[75px_1fr_130px_90px]"
            >
              <span className="font-mono text-[10px] text-muted-foreground">
                {event.timestamp}
              </span>
              <span className="flex min-w-0 items-center gap-2 truncate text-xs">
                <span
                  className={cn(
                    "size-1.5 shrink-0 rounded-full",
                    event.level === "error"
                      ? "bg-rose-400"
                      : event.level === "warning"
                        ? "bg-amber-300"
                        : "bg-sky-400",
                  )}
                />
                {event.message}
              </span>
              <span className="hidden text-xs text-muted-foreground md:block">
                {event.project}
              </span>
              <span className="hidden justify-self-end font-mono text-[10px] text-muted-foreground md:block">
                {event.id}
              </span>
            </div>
          ))}
        </div>
      </section>
      <footer className="mt-7 flex items-center justify-between border-t border-border pt-4 text-[10px] text-muted-foreground">
        <span className="flex items-center gap-1.5">
          <Clock3 size={12} />
          Demo data · Region us-east-1
        </span>
        <span>
          Preview data · not live telemetry{" "}
          <ArrowUpRight size={11} className="inline" />
        </span>
      </footer>
    </div>
  );
}

export { DashboardPage };
