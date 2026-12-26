import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, ArchiveRestore, ArrowLeft, Pencil, Trash2 } from "lucide-react";
import { useWorkspace, useWorkspaceAccess } from "@/app/providers/workspace-provider";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Modal } from "@/components/ui/modal";
import { ErrorState, Skeleton, StatCard, Status } from "@/components/ui/data-states";
import { useToast } from "@/components/ui/toast";
import { formatDate, formatNumber, rangeBounds } from "@/lib/format";
import { analyticsApi } from "@/services/api/analytics";
import { describeError } from "@/services/api/errors";
import { eventsApi } from "@/services/api/events";
import { projectsApi } from "@/services/api/projects";
import { qk } from "@/services/api/query-keys";
import { EnvironmentKeys, ProjectForm } from "./project-components";

function ProjectDetailPage() {
  const { projectId = "" } = useParams();
  const w = useWorkspace().id;
  const { can } = useWorkspaceAccess();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [editing, setEditing] = useState(false);
  const [pending, setPending] = useState<"archive" | "delete" | null>(null);
  const [restoring, setRestoring] = useState(false);
  const [now] = useState(() => Date.now());
  const bounds = useMemo(() => rangeBounds("24h", now), [now]);

  const project = useQuery({
    queryKey: qk.projects(w).concat(["detail", projectId]),
    queryFn: () => projectsApi.get(w, projectId),
  });
  const overview = useQuery({
    queryKey: [...qk.analytics(w), "overview", { project_id: projectId, ...bounds }],
    queryFn: () => analyticsApi.overview(w, { project_id: projectId, ...bounds }),
    enabled: project.data?.status === "active" && can("analytics.read"),
  });
  const categories = useQuery({
    queryKey: [...qk.events(w), projectId, "stats"],
    queryFn: () => eventsApi.stats(w, projectId),
    enabled: project.data?.status === "active",
  });

  // Archiving, deleting or restoring a project changes which events, issues and
  // alert rules the workspace-wide lists include, not only the project lists.
  const invalidate = () => {
    for (const key of [qk.projects(w), qk.analytics(w), qk.events(w), qk.issues(w), qk.alertRules(w)])
      void queryClient.invalidateQueries({ queryKey: key });
  };
  const canManage = can("workspace.update");

  if (project.isPending)
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-40 w-full" />
      </div>
    );
  if (project.isError)
    return (
      <div>
        <BackLink />
        <div className="rounded-lg border border-border bg-surface">
          <ErrorState error={project.error} onRetry={() => void project.refetch()} />
        </div>
      </div>
    );

  const p = project.data;
  const archived = p.status === "archived";
  return (
    <div>
      <BackLink />
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <span className={archived ? "size-2 rounded-full bg-border" : "size-2 rounded-full bg-emerald-400"} />
            <h1 className="text-[25px] font-semibold tracking-tight">{p.name}</h1>
            <Status value={p.status} />
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            {p.platform} · Created {formatDate(p.created_at)}
            {p.website_url && (
              <>
                {" · "}
                <a href={p.website_url} target="_blank" rel="noreferrer noopener" className="hover:text-foreground">
                  {p.website_url}
                </a>
              </>
            )}
          </p>
          {p.description && <p className="mt-2 max-w-2xl text-xs text-muted-foreground">{p.description}</p>}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" size="sm" disabled={!canManage} onClick={() => setEditing(true)}>
            <Pencil size={14} />
            Edit
          </Button>
          {archived ? (
            <Button
              variant="secondary"
              size="sm"
              disabled={!canManage || restoring}
              onClick={async () => {
                setRestoring(true);
                try {
                  await projectsApi.restore(w, p.id);
                  toast.success(`${p.name} restored.`);
                  invalidate();
                } catch (error) {
                  toast.error(describeError(error));
                } finally {
                  setRestoring(false);
                }
              }}
            >
              <ArchiveRestore size={14} />
              {restoring ? "Restoring…" : "Restore"}
            </Button>
          ) : (
            <Button variant="secondary" size="sm" disabled={!canManage} onClick={() => setPending("archive")}>
              <Archive size={14} />
              Archive
            </Button>
          )}
          <Button variant="secondary" size="sm" disabled={!canManage} onClick={() => setPending("delete")}>
            <Trash2 size={14} />
            Delete
          </Button>
        </div>
      </div>
      {!canManage && (
        <p className="mt-2 text-xs text-muted-foreground">
          Editing, archiving and key management require the “Update workspace” permission.
        </p>
      )}

      {archived ? (
        <div className="mt-6 rounded-lg border border-border bg-surface p-5 text-xs text-muted-foreground">
          This project is archived. Restore it to view its events and issues and to manage keys.
        </div>
      ) : (
        <>
          <div className="mt-6 grid gap-3 sm:grid-cols-4">
            <StatCard
              label="Events · 24h"
              value={overview.isPending && can("analytics.read") ? "…" : formatNumber(overview.data?.events.total)}
            />
            <StatCard
              label="Error rate · 24h"
              value={overview.data ? `${overview.data.events.error_rate}%` : "—"}
            />
            <StatCard
              label="New issues · 24h"
              value={formatNumber(overview.data?.issues.total)}
              hint={overview.data ? `${overview.data.issues.unresolved} unresolved` : undefined}
            />
            <StatCard
              label="All-time events"
              value={
                categories.data
                  ? formatNumber(categories.data.reduce((sum, row) => sum + row.count, 0))
                  : "—"
              }
              hint={
                categories.data?.length
                  ? categories.data.map((row) => `${row.category}: ${formatNumber(row.count)}`).join(" · ")
                  : undefined
              }
            />
          </div>
          {overview.isError && (
            <div className="mt-3 rounded-lg border border-border bg-surface">
              <ErrorState error={overview.error} onRetry={() => void overview.refetch()} compact />
            </div>
          )}
          <div className="mt-4 flex flex-wrap gap-2">
            <Link to={`/issues?project=${p.id}`} className="text-xs text-primary hover:underline">
              View issues →
            </Link>
            <Link to={`/events?project=${p.id}`} className="ml-3 text-xs text-primary hover:underline">
              View events →
            </Link>
          </div>
        </>
      )}

      <section className="mt-4 rounded-lg border border-border bg-surface p-4 sm:p-5">
        <h2 className="text-sm font-medium">Environments & ingestion keys</h2>
        <p className="mt-1 text-xs text-muted-foreground">
          Each environment has its own key. Keys are shown once when created or rotated; only a hash is stored.
        </p>
        <div className="mt-4">
          <EnvironmentKeys project={p} />
        </div>
      </section>

      {editing && (
        <Modal title="Edit project" onClose={() => setEditing(false)}>
          <ProjectForm
            initial={p}
            submitLabel="Save changes"
            onCancel={() => setEditing(false)}
            onSubmit={async (input) => {
              await projectsApi.update(w, p.id, input);
              setEditing(false);
              toast.success("Project updated.");
              invalidate();
            }}
          />
        </Modal>
      )}
      {pending && (
        <ConfirmDialog
          title={pending === "archive" ? `Archive ${p.name}?` : `Delete ${p.name}?`}
          message={
            pending === "archive"
              ? "Archived projects are hidden from lists and their keys can’t be managed until restored."
              : "The project is removed from the workspace and its ingestion keys stop working. Its events and issues are kept, and it can be restored from Projects → Show → Deleted."
          }
          confirmLabel={pending === "archive" ? "Archive" : "Delete project"}
          requireText={pending === "delete" ? p.name : undefined}
          onClose={() => setPending(null)}
          onConfirm={async () => {
            try {
              if (pending === "archive") {
                await projectsApi.archive(w, p.id);
                toast.success(`${p.name} archived.`);
                invalidate();
              } else {
                await projectsApi.remove(w, p.id);
                toast.success(`${p.name} deleted.`);
                queryClient.removeQueries({ queryKey: qk.projects(w).concat(["detail", p.id]) });
                invalidate();
                navigate("/projects");
              }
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

function BackLink() {
  const navigate = useNavigate();
  return (
    <button
      onClick={() => navigate("/projects")}
      className="mb-5 flex items-center gap-2 text-xs text-muted-foreground hover:text-foreground"
    >
      <ArrowLeft size={14} />
      Projects
    </button>
  );
}

export { ProjectDetailPage };
