import { useMemo, useState } from "react";
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import {
  ArrowDown,
  ArrowLeft,
  ArrowUpDown,
  Check,
  ChevronDown,
  Copy,
  Plus,
  Search,
  ShieldAlert,
  Trash2,
} from "lucide-react";
import {
  alerts as initialAlerts,
  events,
  issues as initialIssues,
  projects as initialProjects,
} from "@/services/adapters/mock-data";
import type { Alert, Issue, Project } from "@/types";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

type CollectionKind = "projects" | "issues" | "events" | "alerts";
const heading: Record<
  CollectionKind,
  { title: string; description: string; action: string }
> = {
  projects: {
    title: "Projects",
    description: "Monitor applications connected to your workspace.",
    action: "Create project",
  },
  issues: {
    title: "Issues",
    description: "Investigate errors and anomalies across your services.",
    action: "Export",
  },
  events: {
    title: "Events",
    description: "Search and inspect telemetry from your applications.",
    action: "Export",
  },
  alerts: {
    title: "Alerts",
    description: "Get notified when your applications need attention.",
    action: "Create alert",
  },
};

function CollectionPage({ kind }: { kind: CollectionKind }) {
  const [searchParams, setSearchParams] = useSearchParams();
  const [projectList, setProjectList] = useState(initialProjects);
  const [issueList, setIssueList] = useState(initialIssues);
  const [alertList, setAlertList] = useState(initialAlerts);
  const [dialog, setDialog] = useState(false);
  const [notice, setNotice] = useState("");
  const query = searchParams.get("q") ?? "";
  const status = searchParams.get("status") ?? "all";
  const page = Number(searchParams.get("page") ?? "1");
  const data = useMemo(() => {
    const lower = query.toLowerCase();
    if (kind === "projects")
      return projectList.filter((x) =>
        `${x.name} ${x.platform} ${x.environment}`
          .toLowerCase()
          .includes(lower),
      );
    if (kind === "issues")
      return issueList.filter(
        (x) =>
          `${x.title} ${x.project} ${x.type}`.toLowerCase().includes(lower) &&
          (status === "all" || x.status === status),
      );
    if (kind === "events")
      return events.filter(
        (x) =>
          `${x.message} ${x.project} ${x.environment}`
            .toLowerCase()
            .includes(lower) &&
          (status === "all" || x.level === status),
      );
    return alertList.filter((x) =>
      `${x.name} ${x.metric}`.toLowerCase().includes(lower),
    );
  }, [kind, projectList, issueList, alertList, query, status]);
  const meta = heading[kind];
  const pageSize = 5;
  const pages = Math.max(1, Math.ceil(data.length / pageSize));
  const visible = data.slice((page - 1) * pageSize, page * pageSize);
  const changeParam = (key: string, value: string) => {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.set("page", "1");
    setSearchParams(next);
  };

  function createProject(formData: FormData) {
    const name = String(formData.get("name") ?? "").trim();
    const platform = String(formData.get("platform") ?? "React");
    if (name.length < 2) {
      setNotice("Project name must be at least 2 characters.");
      return;
    }
    const newProject: Project = {
      id: `prj-${Date.now()}`,
      name,
      platform,
      status: "healthy",
      events24h: 0,
      errorRate: 0,
      environment: "production",
      dsn: `https://pk_demo_${Math.random().toString(36).slice(2, 8)}@ingest.plusops.dev/new`,
      createdAt: new Date().toISOString().slice(0, 10),
    };
    setProjectList((current) => [newProject, ...current]);
    setDialog(false);
    setNotice(`Created ${name} in local preview data.`);
  }
  function createAlert(formData: FormData) {
    const name = String(formData.get("name") ?? "").trim();
    if (name.length < 3) {
      setNotice("Alert name must be at least 3 characters.");
      return;
    }
    setAlertList((current) => [
      {
        id: `alrt-${Date.now()}`,
        name,
        metric: String(formData.get("threshold") ?? "Error rate > 1%"),
        condition: "for 5 minutes",
        channel: "Slack · #on-call",
        enabled: true,
        triggered: 0,
      },
      ...current,
    ]);
    setDialog(false);
    setNotice(`${name} created in local preview data.`);
  }

  function mutateAlert(id: string, update: Partial<Alert>) {
    setAlertList((list) =>
      list.map((item) => (item.id === id ? { ...item, ...update } : item)),
    );
  }
  function mutateIssue(id: string, update: Partial<Issue>) {
    setIssueList((list) =>
      list.map((item) => (item.id === id ? { ...item, ...update } : item)),
    );
  }

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[25px] font-semibold tracking-tight">
            {meta.title}
          </h1>
          <p className="mt-1 text-[13px] text-muted-foreground">
            {meta.description}
          </p>
        </div>
        <Button
          size="sm"
          onClick={() =>
            kind === "projects" || kind === "alerts"
              ? setDialog(true)
              : setNotice(
                  `${kind === "issues" ? "Issue" : "Event"} export prepared in preview.`,
                )
          }
        >
          <Plus size={14} />
          {meta.action}
        </Button>
      </div>
      <div className="mt-5 flex flex-wrap items-center gap-2">
        <label className="flex h-9 min-w-[220px] flex-1 items-center gap-2 rounded-md border border-border bg-surface px-3 md:max-w-sm">
          <Search size={14} className="text-muted-foreground" />
          <input
            value={query}
            onChange={(e) => changeParam("q", e.target.value)}
            placeholder={`Search ${kind}…`}
            className="min-w-0 flex-1 bg-transparent text-xs outline-none placeholder:text-muted-foreground"
          />
        </label>
        {kind === "issues" && (
          <Filter
            label="Status"
            value={status}
            values={["all", "unresolved", "resolved", "ignored"]}
            onChange={(v) => changeParam("status", v)}
          />
        )}
        {kind === "events" && (
          <Filter
            label="Level"
            value={status}
            values={["all", "error", "warning", "info"]}
            onChange={(v) => changeParam("status", v)}
          />
        )}
        {(kind === "issues" || kind === "events") && (
          <Filter
            label="Environment"
            value="production"
            values={["production", "staging", "development"]}
            onChange={() =>
              setNotice(
                "Environment filter applied to production preview data.",
              )
            }
          />
        )}
        <span className="ml-auto text-[11px] text-muted-foreground">
          {data.length} {kind}
        </span>
      </div>
      {notice && (
        <div
          role="status"
          className="mt-3 flex items-center justify-between rounded-md border border-primary/20 bg-primary/5 px-3 py-2 text-xs text-primary"
        >
          {notice}
          <button
            onClick={() => setNotice("")}
            aria-label="Dismiss"
            className="text-muted-foreground"
          >
            ×
          </button>
        </div>
      )}
      <div className="mt-4 overflow-hidden rounded-lg border border-border bg-surface">
        <div className="overflow-x-auto">
          {kind === "projects" && (
            <table className="data-table">
              <thead>
                <tr>
                  <th>
                    Project{" "}
                    <button
                      aria-label="Sort projects"
                      onClick={() => setProjectList([...projectList].reverse())}
                    >
                      <ArrowUpDown size={12} />
                    </button>
                  </th>
                  <th>Platform</th>
                  <th>Status</th>
                  <th>Events · 24h</th>
                  <th>Error rate</th>
                  <th>Environment</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {(visible as Project[]).map((p) => (
                  <tr key={p.id}>
                    <td>
                      <Link
                        to={`/projects/${p.id}`}
                        className="font-medium text-foreground hover:text-primary"
                      >
                        {p.name}
                      </Link>
                      <div className="mt-1 text-[10px] text-muted-foreground">
                        {p.id}
                      </div>
                    </td>
                    <td>{p.platform}</td>
                    <td>
                      <Status value={p.status} />
                    </td>
                    <td>{p.events24h.toLocaleString()}</td>
                    <td>{p.errorRate}%</td>
                    <td>{p.environment}</td>
                    <td>
                      <button
                        aria-label={`Delete ${p.name}`}
                        className="text-muted-foreground hover:text-rose-300"
                        onClick={() => {
                          if (
                            window.confirm(
                              `Delete ${p.name} from local preview?`,
                            )
                          ) {
                            setProjectList(
                              projectList.filter((x) => x.id !== p.id),
                            );
                            setNotice(`${p.name} removed from local preview.`);
                          }
                        }}
                      >
                        <Trash2 size={14} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {kind === "issues" && (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Issue</th>
                  <th>Level</th>
                  <th>Status</th>
                  <th>Project</th>
                  <th>Events</th>
                  <th>Last seen</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {(visible as Issue[]).map((i) => (
                  <tr key={i.id}>
                    <td>
                      <Link
                        to={`/issues/${i.id}`}
                        className="font-medium text-foreground hover:text-primary"
                      >
                        {i.title}
                      </Link>
                      <div className="mt-1 text-[10px] text-muted-foreground">
                        {i.type} · {i.users} affected users
                      </div>
                    </td>
                    <td>
                      <Level value={i.level} />
                    </td>
                    <td>
                      <Status value={i.status} />
                    </td>
                    <td>{i.project}</td>
                    <td>{i.events.toLocaleString()}</td>
                    <td>{i.lastSeen}</td>
                    <td>
                      <button
                        onClick={() =>
                          mutateIssue(i.id, {
                            status:
                              i.status === "resolved"
                                ? "unresolved"
                                : "resolved",
                          })
                        }
                        className="text-[11px] text-muted-foreground hover:text-primary"
                      >
                        {i.status === "resolved" ? "Reopen" : "Resolve"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {kind === "events" && (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Level</th>
                  <th>Message</th>
                  <th>Project</th>
                  <th>Environment</th>
                  <th>Event ID</th>
                </tr>
              </thead>
              <tbody>
                {visible.map((raw) => {
                  const e = raw as (typeof events)[number];
                  return (
                    <tr key={e.id}>
                      <td className="font-mono text-[10px]">{e.timestamp}</td>
                      <td>
                        <Level value={e.level} />
                      </td>
                      <td className="font-medium text-foreground">
                        {e.message}
                      </td>
                      <td>{e.project}</td>
                      <td>{e.environment}</td>
                      <td className="font-mono text-[10px]">{e.id}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
          {kind === "alerts" && (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Rule</th>
                  <th>Condition</th>
                  <th>Notifications</th>
                  <th>Triggered · 7d</th>
                  <th>Enabled</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {(visible as Alert[]).map((a) => (
                  <tr key={a.id}>
                    <td className="font-medium text-foreground">
                      {a.name}
                      <div className="mt-1 text-[10px] text-muted-foreground">
                        {a.metric}
                      </div>
                    </td>
                    <td>{a.condition}</td>
                    <td>{a.channel}</td>
                    <td>{a.triggered}</td>
                    <td>
                      <button
                        onClick={() =>
                          mutateAlert(a.id, { enabled: !a.enabled })
                        }
                        className={cn(
                          "relative h-5 w-9 rounded-full transition-colors",
                          a.enabled ? "bg-primary" : "bg-border",
                        )}
                        role="switch"
                        aria-checked={a.enabled}
                        aria-label={`Toggle ${a.name}`}
                      >
                        <span
                          className={cn(
                            "absolute top-0.5 size-4 rounded-full bg-white transition-all",
                            a.enabled ? "left-[18px]" : "left-0.5",
                          )}
                        />
                      </button>
                    </td>
                    <td>
                      <button
                        aria-label="Delete alert"
                        onClick={() => {
                          if (window.confirm(`Delete alert “${a.name}”?`))
                            setAlertList(
                              alertList.filter((x) => x.id !== a.id),
                            );
                        }}
                        className="text-muted-foreground hover:text-rose-300"
                      >
                        <Trash2 size={14} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {!visible.length && (
            <div className="p-12 text-center">
              <div className="mx-auto grid size-10 place-items-center rounded-lg bg-surface-hover">
                <Search size={17} className="text-muted-foreground" />
              </div>
              <h3 className="mt-3 text-sm font-medium">No {kind} found</h3>
              <p className="mt-1 text-xs text-muted-foreground">
                Try changing the search or filters.
              </p>
            </div>
          )}
        </div>
        <div className="flex items-center justify-between border-t border-border px-4 py-3 text-[11px] text-muted-foreground">
          <span>
            Page {Math.min(page, pages)} of {pages}
          </span>
          <div className="flex gap-1">
            <Button
              variant="secondary"
              size="sm"
              disabled={page <= 1}
              onClick={() => changeParam("page", String(page - 1))}
            >
              Previous
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={page >= pages}
              onClick={() => changeParam("page", String(page + 1))}
            >
              Next
            </Button>
          </div>
        </div>
      </div>
      {dialog && (
        <div
          className="fixed inset-0 z-50 grid place-items-center bg-black/65 p-4"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) setDialog(false);
          }}
        >
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const form = new FormData(e.currentTarget);
              if (kind === "projects") createProject(form);
              else createAlert(form);
            }}
            className="w-full max-w-md rounded-lg border border-border bg-surface p-5 shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-base font-semibold">
                  {kind === "projects"
                    ? "Create a project"
                    : "Create alert rule"}
                </h2>
                <p className="mt-1 text-xs text-muted-foreground">
                  This will add local preview data only.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setDialog(false)}
                className="text-muted-foreground"
              >
                ×
              </button>
            </div>
            {kind === "projects" ? (
              <>
                <label className="mt-5 block text-xs font-medium">
                  Project name
                  <input
                    required
                    minLength={2}
                    name="name"
                    placeholder="e.g. customer-api"
                    className="form-input mt-1.5"
                  />
                </label>
                <label className="mt-4 block text-xs font-medium">
                  Platform
                  <select name="platform" className="form-input mt-1.5">
                    {[
                      "React",
                      "Django",
                      "Python",
                      "Node.js",
                      "Go",
                      "Other",
                    ].map((x) => (
                      <option key={x}>{x}</option>
                    ))}
                  </select>
                </label>
              </>
            ) : (
              <>
                <label className="mt-5 block text-xs font-medium">
                  Rule name
                  <input
                    required
                    minLength={3}
                    name="name"
                    placeholder="High error rate"
                    className="form-input mt-1.5"
                  />
                </label>
                <label className="mt-4 block text-xs font-medium">
                  Threshold
                  <select name="threshold" className="form-input mt-1.5">
                    <option>Error rate above 1%</option>
                    <option>p95 latency above 800ms</option>
                    <option>New critical issue</option>
                  </select>
                </label>
              </>
            )}
            <div className="mt-6 flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setDialog(false)}>
                Cancel
              </Button>
              <Button type="submit">
                {kind === "projects" ? "Create project" : "Create rule"}
              </Button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}

function DetailPage({ kind }: { kind: "project" | "issue" }) {
  const { projectId, issueId } = useParams();
  const navigate = useNavigate();
  const [copied, setCopied] = useState(false);
  const project =
    initialProjects.find((p) => p.id === projectId) ?? initialProjects[0];
  const issue = initialIssues.find((i) => i.id === issueId) ?? initialIssues[0];
  async function copy(value: string) {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  }
  if (kind === "project")
    return (
      <div>
        <button
          onClick={() => navigate("/projects")}
          className="mb-5 flex items-center gap-2 text-xs text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft size={14} />
          Projects
        </button>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="size-2 rounded-full bg-emerald-400" />
              <h1 className="text-[25px] font-semibold tracking-tight">
                {project.name}
              </h1>
              <Status value={project.status} />
            </div>
            <p className="mt-1 text-xs text-muted-foreground">
              {project.platform} · Created {project.createdAt}
            </p>
          </div>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setCopied(!copied)}
          >
            {copied ? <Check size={14} /> : <ArrowDown size={14} />}Project
            actions
          </Button>
        </div>
        <div className="mt-6 grid gap-3 sm:grid-cols-3">
          {[
            ["Events · 24h", project.events24h.toLocaleString()],
            ["Error rate", `${project.errorRate}%`],
            ["Environment", project.environment],
          ].map(([k, v]) => (
            <div
              key={k}
              className="rounded-lg border border-border bg-surface p-4"
            >
              <div className="text-xs text-muted-foreground">{k}</div>
              <div className="mt-3 text-xl font-semibold">{v}</div>
            </div>
          ))}
        </div>
        <section className="mt-4 rounded-lg border border-border bg-surface p-5">
          <h2 className="text-sm font-medium">Project DSN</h2>
          <p className="mt-1 text-xs text-muted-foreground">
            Use this key to send events to this project. Preview key only.
          </p>
          <div className="mt-4 flex gap-2">
            <code className="flex-1 break-all rounded-md border border-border bg-background px-3 py-2.5 text-xs text-muted-foreground">
              {project.dsn}
            </code>
            <Button
              variant="secondary"
              size="icon"
              onClick={() => void copy(project.dsn)}
              aria-label="Copy DSN"
            >
              {copied ? <Check size={15} /> : <Copy size={15} />}
            </Button>
          </div>
          {copied && (
            <p className="mt-2 text-xs text-emerald-300">Copied to clipboard</p>
          )}
        </section>
        <section className="mt-4 rounded-lg border border-border bg-surface p-5">
          <h2 className="text-sm font-medium">Getting started</h2>
          <p className="mt-2 text-xs text-muted-foreground">
            Install the PlusOps SDK for {project.platform}, then initialize it
            with this project DSN. SDK instructions will be available when the
            ingestion API is connected.
          </p>
        </section>
      </div>
    );
  return (
    <div>
      <button
        onClick={() => navigate("/issues")}
        className="mb-5 flex items-center gap-2 text-xs text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft size={14} />
        Issues
      </button>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Level value={issue.level} />
            <h1 className="text-[23px] font-semibold tracking-tight">
              {issue.title}
            </h1>
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            {issue.type} · {issue.project} · {issue.environment}
          </p>
        </div>
        <div className="flex gap-2">
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setCopied(!copied)}
          >
            <ShieldAlert size={14} />
            {issue.status === "resolved" ? "Reopen" : "Ignore"}
          </Button>
          <Button size="sm" onClick={() => setCopied(!copied)}>
            <Check size={14} />
            Resolve
          </Button>
        </div>
      </div>
      <div className="mt-6 grid gap-3 sm:grid-cols-4">
        {[
          ["Events", issue.events.toLocaleString()],
          ["Affected users", issue.users.toLocaleString()],
          ["First seen", issue.firstSeen],
          ["Last seen", issue.lastSeen],
        ].map(([k, v]) => (
          <div
            key={k}
            className="rounded-lg border border-border bg-surface p-4"
          >
            <div className="text-xs text-muted-foreground">{k}</div>
            <div className="mt-3 text-base font-semibold">{v}</div>
          </div>
        ))}
      </div>
      <section className="mt-4 rounded-lg border border-border bg-surface">
        <div className="border-b border-border px-5 py-4">
          <h2 className="text-sm font-medium">Stack trace</h2>
          <p className="mt-1 text-xs text-muted-foreground">
            Latest occurrence · {issue.release}
          </p>
        </div>
        <pre className="overflow-x-auto p-5 font-mono text-xs leading-7 text-muted-foreground">
          {issue.stack.map((line, index) => (
            <div key={index} className={index === 0 ? "text-rose-300" : ""}>
              {String(index + 1).padStart(2, "0")} {line}
            </div>
          ))}
        </pre>
      </section>
      <section className="mt-4 rounded-lg border border-border bg-surface p-5">
        <h2 className="text-sm font-medium">Event history</h2>
        <div className="mt-4 space-y-3">
          {[issue.lastSeen, "18 minutes ago", "Yesterday, 16:42"].map(
            (time, index) => (
              <div key={time} className="flex items-center gap-3 text-xs">
                <span
                  className={cn(
                    "size-1.5 rounded-full",
                    index === 0 ? "bg-rose-400" : "bg-border",
                  )}
                />
                <span className="text-muted-foreground">{time}</span>
                <span>
                  {issue.type} occurred in {issue.environment}
                </span>
              </div>
            ),
          )}
        </div>
      </section>
    </div>
  );
}

function SettingsPage({ section }: { section: string }) {
  const [saved, setSaved] = useState(false);
  const title =
    section === "api-keys"
      ? "API keys"
      : section === "notifications"
        ? "Notifications"
        : section === "account"
          ? "Account"
          : "Workspace";
  return (
    <div>
      <h1 className="text-[25px] font-semibold tracking-tight">Settings</h1>
      <p className="mt-1 text-[13px] text-muted-foreground">
        Manage your workspace and personal preferences.
      </p>
      <div className="mt-6 grid gap-6 md:grid-cols-[190px_1fr]">
        <nav className="flex gap-1 overflow-x-auto md:flex-col">
          {[
            ["workspace", "General"],
            ["account", "Account"],
            ["notifications", "Notifications"],
            ["api-keys", "API keys"],
          ].map(([to, label]) => (
            <Link
              key={to}
              to={to === "workspace" ? "/settings" : `/settings/${to}`}
              className={cn(
                "whitespace-nowrap rounded-md px-3 py-2 text-xs",
                section === to
                  ? "bg-sidebar-active text-foreground"
                  : "text-muted-foreground hover:bg-surface-hover",
              )}
            >
              {label}
            </Link>
          ))}
        </nav>
        <section className="rounded-lg border border-border bg-surface p-5">
          <h2 className="text-sm font-medium">{title}</h2>
          <p className="mt-1 text-xs text-muted-foreground">
            Changes are saved to this browser preview.
          </p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              setSaved(true);
              window.setTimeout(() => setSaved(false), 2500);
            }}
            className="mt-5 max-w-lg space-y-4"
          >
            {section === "api-keys" ? (
              <>
                <FieldRow
                  label="Publishable key"
                  value="pk_demo_plusops_••••••••••••"
                  readOnly
                />
                <p className="text-[11px] text-amber-200">
                  Preview keys are placeholders and cannot authenticate API
                  requests.
                </p>
              </>
            ) : section === "notifications" ? (
              <>
                <ToggleRow
                  label="Issue alerts"
                  description="Notify me when a new issue is detected."
                />
                <ToggleRow
                  label="Weekly digest"
                  description="A summary of application health each Monday."
                />
                <ToggleRow
                  label="Deployment updates"
                  description="Notify me when a project deploys."
                />
              </>
            ) : (
              <>
                <FieldRow
                  label={section === "account" ? "Full name" : "Workspace name"}
                  value={section === "account" ? "Farid Sarizade" : "Acme Inc."}
                />
                <FieldRow
                  label={
                    section === "account" ? "Email address" : "Workspace slug"
                  }
                  value={
                    section === "account" ? "farid@example.com" : "acme-inc"
                  }
                />
              </>
            )}
            <div className="flex gap-2 pt-2">
              <Button type="submit" size="sm">
                Save changes
              </Button>
              {saved && (
                <span className="flex items-center gap-1 text-xs text-emerald-300">
                  <Check size={13} />
                  Saved
                </span>
              )}
            </div>
          </form>
        </section>
      </div>
    </div>
  );
}
function FieldRow({
  label,
  value,
  readOnly = false,
}: {
  label: string;
  value: string;
  readOnly?: boolean;
}) {
  return (
    <label className="block text-xs font-medium">
      {label}
      <input
        readOnly={readOnly}
        defaultValue={value}
        className="form-input mt-1.5"
      />
    </label>
  );
}
function ToggleRow({
  label,
  description,
}: {
  label: string;
  description: string;
}) {
  const [on, setOn] = useState(true);
  return (
    <div className="flex items-center justify-between gap-4">
      <div>
        <div className="text-xs font-medium">{label}</div>
        <div className="mt-1 text-[11px] text-muted-foreground">
          {description}
        </div>
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={on}
        aria-label={label}
        onClick={() => setOn(!on)}
        className={cn(
          "relative h-5 w-9 shrink-0 rounded-full",
          on ? "bg-primary" : "bg-border",
        )}
      >
        <span
          className={cn(
            "absolute top-0.5 size-4 rounded-full bg-white transition-all",
            on ? "left-[18px]" : "left-0.5",
          )}
        />
      </button>
    </div>
  );
}
function Filter({
  label,
  value,
  values,
  onChange,
}: {
  label: string;
  value: string;
  values: string[];
  onChange: (value: string) => void;
}) {
  return (
    <label className="flex h-9 items-center gap-1 rounded-md border border-border bg-surface px-2.5 text-[11px] text-muted-foreground">
      {label}
      <select
        aria-label={label}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="bg-transparent text-foreground outline-none"
      >
        {values.map((x) => (
          <option key={x} value={x}>
            {x === "all" ? "All" : x}
          </option>
        ))}
      </select>
      <ChevronDown size={12} />
    </label>
  );
}
function Status({ value }: { value: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[10px]",
        value === "healthy" || value === "resolved"
          ? "border-emerald-500/20 bg-emerald-500/10 text-emerald-300"
          : value === "critical" || value === "unresolved"
            ? "border-rose-500/20 bg-rose-500/10 text-rose-300"
            : "border-amber-500/20 bg-amber-500/10 text-amber-200",
      )}
    >
      <span className="size-1 rounded-full bg-current" />
      {value}
    </span>
  );
}
function Level({ value }: { value: string }) {
  return (
    <span
      className={cn(
        "text-[10px] font-medium uppercase",
        value === "error"
          ? "text-rose-300"
          : value === "warning"
            ? "text-amber-200"
            : "text-sky-300",
      )}
    >
      {value}
    </span>
  );
}
type WorkspaceRoute =
  | CollectionKind
  | "project-detail"
  | "issue-detail"
  | "settings-workspace"
  | "settings-account"
  | "settings-notifications"
  | "settings-api-keys";
function WorkspacePages({ kind }: { kind: WorkspaceRoute }) {
  if (kind === "project-detail") return <DetailPage kind="project" />;
  if (kind === "issue-detail") return <DetailPage kind="issue" />;
  if (kind.startsWith("settings-"))
    return <SettingsPage section={kind.slice("settings-".length)} />;
  return <CollectionPage kind={kind as CollectionKind} />;
}
export { CollectionPage, DetailPage, SettingsPage, WorkspacePages };
