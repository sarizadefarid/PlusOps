import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, ArchiveRestore, Plus, Trash2 } from "lucide-react";
import { useWorkspace, useWorkspaceAccess } from "@/app/providers/workspace-provider";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Modal } from "@/components/ui/modal";
import {
  EmptyState,
  ErrorState,
  Filter,
  PageHeader,
  Pagination,
  SearchInput,
  Status,
  TableSkeleton,
  useOutOfRangePage,
} from "@/components/ui/data-states";
import { useToast } from "@/components/ui/toast";
import { formatDate, formatNumber } from "@/lib/format";
import { analyticsApi } from "@/services/api/analytics";
import { describeError } from "@/services/api/errors";
import { projectsApi } from "@/services/api/projects";
import { keepWithinScope, qk } from "@/services/api/query-keys";
import { rangeBounds } from "@/lib/format";
import type { Project, ProjectCreated } from "@/types";
import { ProjectForm, SecretKeysDialog } from "./project-components";

const PAGE_SIZE = 20;
type PendingAction = { kind: "archive" | "restore" | "delete" | "restore-deleted"; project: Project };
type Show = "active" | "archived" | "deleted";

function ProjectsPage() {
  const w = useWorkspace().id;
  const { can } = useWorkspaceAccess();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [params, setParams] = useSearchParams();
  const page = Math.max(1, Number(params.get("page")) || 1);
  const requestedShow = params.get("show");
  const query = params.get("q") ?? "";
  // ?new=1 (e.g. from the dashboard getting-started card) opens the form.
  const [creating, setCreating] = useState(() => params.get("new") === "1");
  const [created, setCreated] = useState<ProjectCreated | null>(null);
  const [pending, setPending] = useState<PendingAction | null>(null);
  const [now] = useState(() => Date.now());

  const setParam = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.delete("page");
    setParams(next, { replace: key === "q" });
  };

  const canCreate = can("project.create");
  useEffect(() => {
    if (!params.has("new")) return;
    const next = new URLSearchParams(params);
    next.delete("new");
    setParams(next, { replace: true });
  }, [params, setParams]);
  const canManage = can("workspace.update");
  // Deleted projects are listed only for workspace.update (the backend rule).
  const show: Show =
    requestedShow === "deleted" && canManage
      ? "deleted"
      : requestedShow === "archived"
        ? "archived"
        : "active";
  const term = query.trim();
  // Search, filters and paging all run on the backend.
  const listKey = [...qk.projects(w), "list", { page, show, search: term }];
  const list = useQuery({
    queryKey: listKey,
    queryFn: () =>
      show === "deleted"
        ? projectsApi.listDeleted(w, { page, page_size: PAGE_SIZE, search: term || undefined })
        : projectsApi.list(w, {
            page,
            page_size: PAGE_SIZE,
            include_archived: show === "archived" || undefined,
            search: term || undefined,
          }),
    placeholderData: keepWithinScope(listKey, 3),
  });
  useOutOfRangePage(list.error, page, (p) => setParam("page", String(p)));
  const bounds = useMemo(() => rangeBounds("24h", now), [now]);
  const stats = useQuery({
    queryKey: [...qk.analytics(w), "projects", bounds],
    queryFn: () => analyticsApi.projects(w, bounds),
    enabled: can("analytics.read"),
  });
  const statsById = useMemo(
    () => new Map((stats.data ?? []).map((row) => [row.project_id, row])),
    [stats.data],
  );

  const searching = term !== "";
  const rows: Project[] = list.data?.results ?? [];
  const total = list.data?.count ?? 0;

  // Archiving, deleting or restoring a project changes which events, issues and
  // alert rules the workspace-wide lists include, not only the project lists.
  const invalidate = () => {
    for (const key of [qk.projects(w), qk.analytics(w), qk.events(w), qk.issues(w), qk.alertRules(w)])
      void queryClient.invalidateQueries({ queryKey: key });
  };
  const create = useMutation({
    mutationFn: (input: Parameters<typeof projectsApi.create>[1]) => projectsApi.create(w, input),
  });

  return (
    <div>
      <PageHeader
        title="Projects"
        description="Monitor applications connected to your workspace."
        actions={
          <Button
            size="sm"
            onClick={() => setCreating(true)}
            disabled={!canCreate}
            title={canCreate ? undefined : "Your role can’t create projects"}
          >
            <Plus size={14} />
            Create project
          </Button>
        }
      />
      <div className="mt-5 flex flex-wrap items-center gap-2">
        <SearchInput value={query} onChange={(v) => setParam("q", v)} placeholder="Search projects…" />
        <Filter
          label="Show"
          value={show === "active" ? "" : show}
          options={[
            { value: "", label: "Active" },
            { value: "archived", label: "Active and archived" },
            ...(canManage ? [{ value: "deleted", label: "Deleted" }] : []),
          ]}
          onChange={(v) => setParam("show", v)}
        />
        <span className="ml-auto text-xs text-muted-foreground">
          {list.isSuccess ? `${formatNumber(total)} ${show === "deleted" ? "deleted " : ""}projects` : ""}
        </span>
      </div>
      {show === "deleted" && (
        <p className="mt-2 text-xs text-muted-foreground">
          Deleted projects keep their events and issues. Restoring one makes it active again; it counts toward the workspace project limit.
        </p>
      )}
      <div className="mt-4 overflow-hidden rounded-lg border border-border bg-surface">
        <div className="overflow-x-auto">
          {list.isPending ? (
            <TableSkeleton />
          ) : list.isError ? (
            <ErrorState error={list.error} onRetry={() => void list.refetch()} />
          ) : !rows.length ? (
            <EmptyState
              title={
                searching
                  ? "No projects match your search"
                  : show === "deleted"
                    ? "No deleted projects"
                    : "No projects yet"
              }
              description={
                searching
                  ? "Try a different name or platform."
                  : show === "deleted"
                    ? "Projects you delete appear here and can be restored."
                    : "Create a project to get an ingestion key and start sending events."
              }
              action={
                !searching && show !== "deleted" && canCreate ? (
                  <Button size="sm" onClick={() => setCreating(true)}>
                    <Plus size={14} />
                    Create project
                  </Button>
                ) : undefined
              }
            />
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Project</th>
                  <th>Platform</th>
                  <th>Status</th>
                  <th>Events · 24h</th>
                  <th>Error rate</th>
                  <th>Environments</th>
                  <th>{show === "deleted" ? "Deleted" : "Created"}</th>
                  <th><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {rows.map((p) => {
                  const row = statsById.get(p.id);
                  return (
                    <tr key={p.id}>
                      <td>
                        {p.deleted_at ? (
                          <span className="font-medium text-foreground">{p.name}</span>
                        ) : (
                          <Link
                            to={`/projects/${p.id}`}
                            className="font-medium text-foreground hover:text-primary"
                          >
                            {p.name}
                          </Link>
                        )}
                        <div className="mt-1 max-w-[260px] truncate text-[11px] text-muted-foreground">
                          {p.description || p.website_url || "—"}
                        </div>
                      </td>
                      <td>{p.platform}</td>
                      <td>
                        <Status value={p.deleted_at ? "deleted" : p.status} />
                      </td>
                      <td>{row ? formatNumber(row.events) : "—"}</td>
                      <td>{row ? `${row.error_rate}%` : "—"}</td>
                      <td className="capitalize">
                        {p.environments.map((env) => env.name).join(", ") || "—"}
                      </td>
                      <td>{formatDate(p.deleted_at ?? p.created_at)}</td>
                      <td>
                        {p.deleted_at ? (
                          <div className="flex justify-end">
                            <button
                              aria-label={`Restore deleted ${p.name}`}
                              title="Restore"
                              disabled={!canManage}
                              className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground disabled:opacity-40"
                              onClick={() => setPending({ kind: "restore-deleted", project: p })}
                            >
                              <ArchiveRestore size={14} />
                              Restore
                            </button>
                          </div>
                        ) : (
                        <div className="flex justify-end gap-2">
                          {p.status === "active" ? (
                            <button
                              aria-label={`Archive ${p.name}`}
                              title={canManage ? "Archive" : "Requires the “Update workspace” permission"}
                              disabled={!canManage}
                              className="text-muted-foreground hover:text-foreground disabled:opacity-40"
                              onClick={() => setPending({ kind: "archive", project: p })}
                            >
                              <Archive size={14} />
                            </button>
                          ) : (
                            <button
                              aria-label={`Restore ${p.name}`}
                              title="Restore"
                              disabled={!canManage}
                              className="text-muted-foreground hover:text-foreground disabled:opacity-40"
                              onClick={() => setPending({ kind: "restore", project: p })}
                            >
                              <ArchiveRestore size={14} />
                            </button>
                          )}
                          <button
                            aria-label={`Delete ${p.name}`}
                            title={canManage ? "Delete" : "Requires the “Update workspace” permission"}
                            disabled={!canManage}
                            className="text-muted-foreground hover:text-rose-300 disabled:opacity-40"
                            onClick={() => setPending({ kind: "delete", project: p })}
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>
                        )}
                      </td>
                    </tr>
                  );
                })}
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
      {creating && (
        <Modal
          title="Create a project"
          description="Development, staging and production environments are created with an ingestion key each."
          onClose={() => setCreating(false)}
        >
          <ProjectForm
            submitLabel="Create project"
            onCancel={() => setCreating(false)}
            onSubmit={async (input) => {
              const result = await create.mutateAsync(input);
              setCreating(false);
              setCreated(result);
              toast.success(`Created ${result.project.name}.`);
              invalidate();
            }}
          />
        </Modal>
      )}
      {created && (
        <SecretKeysDialog
          title={`${created.project.name} ingestion keys`}
          keys={created.api_keys.map((k) => ({ label: k.environment, key: k.key }))}
          onClose={() => setCreated(null)}
        />
      )}
      {pending && (
        <ConfirmDialog
          title={dialogCopy[pending.kind].title(pending.project.name)}
          message={dialogCopy[pending.kind].message}
          confirmLabel={dialogCopy[pending.kind].label}
          requireText={pending.kind === "delete" ? pending.project.name : undefined}
          onClose={() => setPending(null)}
          onConfirm={async () => {
            const { kind, project } = pending;
            try {
              if (kind === "archive") await projectsApi.archive(w, project.id);
              else if (kind === "restore") await projectsApi.restore(w, project.id);
              else if (kind === "restore-deleted") await projectsApi.restoreDeleted(w, project.id);
              else await projectsApi.remove(w, project.id);
              toast.success(`${project.name} ${dialogCopy[kind].done}.`);
              invalidate();
            } catch (error) {
              toast.error(describeError(error));
              throw error;
            }
          }}
        />
      )}
    </div>
  );
}

const dialogCopy: Record<
  PendingAction["kind"],
  { title: (name: string) => string; message: string; label: string; done: string }
> = {
  archive: {
    title: (name) => `Archive ${name}?`,
    message: "Archived projects are hidden from lists and their keys can’t be managed until restored.",
    label: "Archive",
    done: "archived",
  },
  restore: {
    title: (name) => `Restore ${name}?`,
    message: "The project becomes active again.",
    label: "Restore",
    done: "restored",
  },
  delete: {
    title: (name) => `Delete ${name}?`,
    message:
      "The project is removed from the workspace and its ingestion keys stop working. Its events and issues are kept, and it can be restored from Show → Deleted.",
    label: "Delete project",
    done: "deleted",
  },
  "restore-deleted": {
    title: (name) => `Restore ${name}?`,
    message:
      "The project becomes active again with its events and issues. Its previous ingestion keys stay revoked; create new ones from the project page.",
    label: "Restore project",
    done: "restored",
  },
};

export { ProjectsPage };
