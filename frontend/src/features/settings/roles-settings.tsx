import { useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, ShieldCheck, Trash2 } from "lucide-react";
import { useWorkspace, useWorkspaceAccess } from "@/app/providers/workspace-provider";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Modal } from "@/components/ui/modal";
import {
  EmptyState,
  ErrorState,
  Pagination,
  TableSkeleton,
  useOutOfRangePage,
} from "@/components/ui/data-states";
import { useToast } from "@/components/ui/toast";
import { formatDateTime, titleCase } from "@/lib/format";
import { describeError, normalizeApiError } from "@/services/api/errors";
import { keepWithinScope, qk } from "@/services/api/query-keys";
import { workspacesApi } from "@/services/api/workspaces";
import type { Role } from "@/types";

function RolesSettings() {
  const w = useWorkspace().id;
  const { can, membership } = useWorkspaceAccess();
  // role_service._owner(): only the owner can create, edit, delete or assign roles.
  const manage = (permission: string) => !!membership?.is_owner && can(permission);
  const queryClient = useQueryClient();
  const toast = useToast();
  const [editing, setEditing] = useState<Role | "new" | null>(null);
  const [permissionsFor, setPermissionsFor] = useState<Role | null>(null);
  const [deleting, setDeleting] = useState<Role | null>(null);
  const roles = useQuery({
    queryKey: [...qk.roles(w), { page_size: 100 }],
    queryFn: () => workspacesApi.roles(w, { page_size: 100 }),
  });
  // The full catalog is the owner role's permission list (owners hold every
  // permission); there is no separate catalog endpoint.
  const catalog = useMemo(() => {
    const all = new Set<string>();
    for (const role of roles.data?.results ?? []) role.permissions.forEach((p) => all.add(p));
    return [...all].sort();
  }, [roles.data]);
  // Roles and the caller's own access (their role's permissions may have changed).
  const invalidate = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: qk.roles(w) }),
      queryClient.invalidateQueries({ queryKey: qk.access(w) }),
    ]);

  return (
    <div className="mt-5">
      <div className="flex items-center justify-between gap-3">
        <p className="text-xs text-muted-foreground">Only the workspace owner can create and change custom roles.</p>
        <Button size="sm" disabled={!manage("role.create")} onClick={() => setEditing("new")}>
          <Plus size={14} />
          Create role
        </Button>
      </div>
      <div className="mt-3 overflow-hidden rounded-md border border-border">
        <div className="overflow-x-auto">
          {roles.isPending ? (
            <TableSkeleton rows={4} />
          ) : roles.isError ? (
            <ErrorState error={roles.error} onRetry={() => void roles.refetch()} compact />
          ) : !roles.data.results.length ? (
            <EmptyState title="No roles" description="No roles are available in this workspace." />
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Role</th>
                  <th>Type</th>
                  <th>Permissions</th>
                  <th><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {roles.data.results.map((role) => (
                  <tr key={role.id}>
                    <td className="text-foreground">
                      {role.name}
                      <div className="mt-1 max-w-[280px] truncate text-[11px] text-muted-foreground">
                        {role.description || "—"}
                      </div>
                    </td>
                    <td>{role.is_system ? "Built-in" : "Custom"}</td>
                    <td>
                      <button
                        onClick={() => setPermissionsFor(role)}
                        className="text-muted-foreground hover:text-primary"
                      >
                        {role.permissions.length} permissions
                      </button>
                    </td>
                    <td>
                      {!role.is_system && (
                        <div className="flex justify-end gap-2">
                          <button
                            aria-label={`Edit ${role.name}`}
                            title="Edit name and description"
                            disabled={!manage("role.update")}
                            onClick={() => setEditing(role)}
                            className="text-muted-foreground hover:text-foreground disabled:opacity-40"
                          >
                            <Pencil size={14} />
                          </button>
                          <button
                            aria-label={`Delete ${role.name}`}
                            title="Delete role"
                            disabled={!manage("role.delete")}
                            onClick={() => setDeleting(role)}
                            className="text-muted-foreground hover:text-rose-300 disabled:opacity-40"
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
      {editing && (
        <RoleForm
          role={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={(role, created) => {
            setEditing(null);
            void invalidate();
            toast.success(created ? `Role ${role.name} created. Choose its permissions next.` : "Role updated.");
            if (created) setPermissionsFor(role);
          }}
        />
      )}
      {permissionsFor && (
        <PermissionsDialog
          role={permissionsFor}
          catalog={catalog}
          editable={!permissionsFor.is_system && manage("role.update")}
          onClose={() => setPermissionsFor(null)}
          onSaved={() => {
            setPermissionsFor(null);
            void invalidate();
            void queryClient.invalidateQueries({ queryKey: qk.members(w) });
            toast.success("Permissions saved.");
          }}
        />
      )}
      {deleting && (
        <ConfirmDialog
          title={`Delete role ${deleting.name}?`}
          message="A role that has ever been used by a membership or invitation can’t be deleted."
          confirmLabel="Delete role"
          onClose={() => setDeleting(null)}
          onConfirm={async () => {
            try {
              await workspacesApi.deleteRole(w, deleting.id);
              toast.success(`Role ${deleting.name} deleted.`);
              await invalidate();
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

function RoleForm({
  role,
  onClose,
  onSaved,
}: {
  role: Role | null;
  onClose: () => void;
  onSaved: (role: Role, created: boolean) => void;
}) {
  const w = useWorkspace().id;
  const [name, setName] = useState(role?.name ?? "");
  const [description, setDescription] = useState(role?.description ?? "");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <Modal title={role ? `Edit ${role.name}` : "Create custom role"} onClose={onClose}>
      <form
        className="mt-5 space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          setError("");
          if (!name.trim()) {
            setError("Enter a role name.");
            return;
          }
          setBusy(true);
          try {
            const input = { name: name.trim(), description: description.trim() };
            const saved = role
              ? await workspacesApi.updateRole(w, role.id, input)
              : await workspacesApi.createRole(w, input);
            onSaved(saved, !role);
          } catch (err) {
            const apiError = normalizeApiError(err);
            setError(Object.values(apiError.fieldErrors).flat().join(" ") || apiError.message);
          } finally {
            setBusy(false);
          }
        }}
      >
        <label className="block text-xs font-medium">
          Name
          <input value={name} maxLength={80} onChange={(e) => setName(e.target.value)} className="form-input mt-1.5" autoFocus />
        </label>
        <label className="block text-xs font-medium">
          Description
          <input value={description} maxLength={255} onChange={(e) => setDescription(e.target.value)} className="form-input mt-1.5" />
        </label>
        {error && (
          <p role="alert" className="text-xs text-red-300">
            {error}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" disabled={busy}>
            {busy ? "Saving…" : role ? "Save" : "Create role"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

function PermissionsDialog({
  role,
  catalog,
  editable,
  onClose,
  onSaved,
}: {
  role: Role;
  catalog: string[];
  editable: boolean;
  onClose: () => void;
  onSaved: () => void;
}) {
  const w = useWorkspace().id;
  const toast = useToast();
  const [selected, setSelected] = useState(() => new Set(role.permissions));
  const [busy, setBusy] = useState(false);
  const groups = useMemo(() => {
    const map = new Map<string, string[]>();
    for (const codename of catalog) {
      const group = codename.split(".")[0];
      map.set(group, [...(map.get(group) ?? []), codename]);
    }
    return [...map.entries()];
  }, [catalog]);
  return (
    <Modal
      title={`${role.name} permissions`}
      description={
        role.is_system
          ? "Built-in roles have a fixed set of permissions."
          : "Members with this role get exactly these permissions."
      }
      onClose={onClose}
      wide
    >
      <div className="mt-4 grid max-h-[55vh] gap-4 overflow-y-auto sm:grid-cols-2">
        {groups.map(([group, codenames]) => (
          <fieldset key={group} className="text-xs">
            <legend className="mb-1.5 flex items-center gap-1.5 font-medium">
              <ShieldCheck size={12} className="text-muted-foreground" />
              {titleCase(group)}
            </legend>
            {codenames.map((codename) => (
              <label key={codename} className="flex items-center gap-2 py-0.5 text-muted-foreground">
                <input
                  type="checkbox"
                  disabled={!editable}
                  checked={selected.has(codename)}
                  onChange={(e) => {
                    const next = new Set(selected);
                    if (e.target.checked) next.add(codename);
                    else next.delete(codename);
                    setSelected(next);
                  }}
                />
                <span className="font-mono text-xs">{codename}</span>
              </label>
            ))}
          </fieldset>
        ))}
      </div>
      <div className="mt-6 flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose}>
          {editable ? "Cancel" : "Close"}
        </Button>
        {editable && (
          <Button
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              try {
                await workspacesApi.setRolePermissions(w, role.id, [...selected].sort());
                onSaved();
              } catch (error) {
                toast.error(describeError(error));
              } finally {
                setBusy(false);
              }
            }}
          >
            {busy ? "Saving…" : "Save permissions"}
          </Button>
        )}
      </div>
    </Modal>
  );
}

const PAGE_SIZE = 20;

function AuditLogSettings() {
  const w = useWorkspace().id;
  const [page, setPage] = useState(1);
  const key = [...qk.auditLogs(w), { page }];
  const logs = useQuery({
    queryKey: key,
    queryFn: () => workspacesApi.auditLogs(w, { page, page_size: PAGE_SIZE }),
    placeholderData: keepWithinScope(key, 3),
  });
  useOutOfRangePage(logs.error, page, setPage);
  return (
    <div className="mt-5 overflow-hidden rounded-md border border-border">
      <div className="overflow-x-auto">
        {logs.isPending ? (
          <TableSkeleton rows={4} />
        ) : logs.isError ? (
          <ErrorState error={logs.error} onRetry={() => void logs.refetch()} compact />
        ) : !logs.data.results.length ? (
          <p className="p-4 text-xs text-muted-foreground">No audit events yet.</p>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Time</th>
                <th>Actor</th>
                <th>Action</th>
                <th>Target</th>
              </tr>
            </thead>
            <tbody>
              {logs.data.results.map((log) => (
                <tr key={log.id}>
                  <td className="font-mono text-[11px]">{formatDateTime(log.created_at)}</td>
                  <td>{log.actor_email ?? "System"}</td>
                  <td className="font-mono text-xs text-foreground">{log.action}</td>
                  <td>{log.target_type ? `${log.target_type} ${log.target_id.slice(0, 8)}` : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      {logs.isSuccess && logs.data.count > PAGE_SIZE && (
        <Pagination page={page} pageSize={PAGE_SIZE} count={logs.data.count} onChange={setPage} busy={logs.isPlaceholderData} />
      )}
    </div>
  );
}

export { AuditLogSettings, RolesSettings };
