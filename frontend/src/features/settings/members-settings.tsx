import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Crown, RotateCw, Send, Trash2, X } from "lucide-react";
import { useAuth } from "@/app/providers/auth-provider";
import { useWorkspace, useWorkspaceAccess } from "@/app/providers/workspace-provider";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/modal";
import {
  EmptyState,
  ErrorState,
  Pagination,
  Status,
  TableSkeleton,
  useOutOfRangePage,
} from "@/components/ui/data-states";
import { useToast } from "@/components/ui/toast";
import { formatDate, formatDateTime } from "@/lib/format";
import { describeError, normalizeApiError } from "@/services/api/errors";
import { keepWithinScope, qk } from "@/services/api/query-keys";
import { workspacesApi } from "@/services/api/workspaces";
import type { Invitation, Membership, Role } from "@/types";

const PAGE_SIZE = 20;

/** Roles a member can be given: everything except the owner role (ownership is transferred instead). */
function useAssignableRoles() {
  const w = useWorkspace().id;
  const { can } = useWorkspaceAccess();
  return useQuery({
    queryKey: [...qk.roles(w), { page_size: 100 }],
    queryFn: () => workspacesApi.roles(w, { page_size: 100 }),
    enabled: can("role.read"),
    select: (data) => data.results.filter((role) => !(role.is_system && role.codename === "owner")),
  });
}

function MembersSettings() {
  return (
    <div className="mt-5 space-y-8">
      <MembersTable />
      <InvitationsPanel />
    </div>
  );
}

type MemberAction = { kind: "remove" | "transfer"; member: Membership };

function MembersTable() {
  const w = useWorkspace().id;
  const { user } = useAuth();
  const { can, membership: me } = useWorkspaceAccess();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [page, setPage] = useState(1);
  const [pending, setPending] = useState<MemberAction | null>(null);
  const key = [...qk.members(w), { page }];
  const members = useQuery({
    queryKey: key,
    queryFn: () => workspacesApi.members(w, { page, page_size: PAGE_SIZE }),
    placeholderData: keepWithinScope(key, 3),
  });
  useOutOfRangePage(members.error, page, setPage);
  const roles = useAssignableRoles();
  // Members and the caller's own access (a role change or transfer can change it).
  const invalidate = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: qk.members(w) }),
      queryClient.invalidateQueries({ queryKey: qk.access(w) }),
    ]);
  const changeRole = useMutation({
    mutationFn: ({ member, roleId }: { member: Membership; roleId: string }) =>
      workspacesApi.changeMemberRole(w, member.id, roleId),
    onSuccess: (member) => {
      toast.success(`${member.email} is now ${member.role_name}.`);
      void invalidate();
    },
    onError: (error) => toast.error(describeError(error)),
  });
  const canChangeRole = can("member.change_role") && roles.isSuccess;
  // The backend only transfers ownership to a member with the built-in Admin role.
  const adminRoleId = roles.data?.find((r) => r.is_system && r.codename === "admin")?.id;

  return (
    <div>
      <h3 className="text-xs font-semibold">Members</h3>
      <div className="mt-3 overflow-hidden rounded-md border border-border">
        <div className="overflow-x-auto">
          {members.isPending ? (
            <TableSkeleton rows={3} />
          ) : members.isError ? (
            <ErrorState error={members.error} onRetry={() => void members.refetch()} compact />
          ) : !members.data.results.length ? (
            <EmptyState title="No members" description="This workspace has no active members." />
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Member</th>
                  <th>Role</th>
                  <th>Joined</th>
                  <th><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {members.data.results.map((member) => {
                  const isSelf = member.user_id === user?.id;
                  return (
                    <tr key={member.id}>
                      <td className="text-foreground">
                        {member.email}
                        {isSelf && <span className="ml-1.5 text-[11px] text-muted-foreground">(you)</span>}
                      </td>
                      <td>
                        {member.is_owner ? (
                          <span className="inline-flex items-center gap-1 text-amber-200">
                            <Crown size={12} />
                            Owner
                          </span>
                        ) : canChangeRole && !isSelf ? (
                          <select
                            aria-label={`Role for ${member.email}`}
                            value={member.role_id}
                            disabled={changeRole.isPending}
                            onChange={(e) => changeRole.mutate({ member, roleId: e.target.value })}
                            className="control-select"
                          >
                            {!roles.data?.some((r) => r.id === member.role_id) && (
                              <option value={member.role_id}>{member.role_name}</option>
                            )}
                            {roles.data?.map((role) => (
                              <option key={role.id} value={role.id}>
                                {role.name}
                              </option>
                            ))}
                          </select>
                        ) : (
                          member.role_name
                        )}
                      </td>
                      <td>{formatDate(member.joined_at)}</td>
                      <td>
                        <div className="flex justify-end gap-2">
                          {me?.is_owner && !isSelf && member.role_id === adminRoleId && (
                            <button
                              title="Transfer ownership"
                              aria-label={`Transfer ownership to ${member.email}`}
                              onClick={() => setPending({ kind: "transfer", member })}
                              className="text-muted-foreground hover:text-amber-200"
                            >
                              <Crown size={14} />
                            </button>
                          )}
                          {!member.is_owner && !isSelf && (
                            <button
                              title={can("member.remove") ? "Remove from workspace" : "Your role can’t remove members"}
                              aria-label={`Remove ${member.email}`}
                              disabled={!can("member.remove")}
                              onClick={() => setPending({ kind: "remove", member })}
                              className="text-muted-foreground hover:text-rose-300 disabled:opacity-40"
                            >
                              <Trash2 size={14} />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
        {members.isSuccess && members.data.count > PAGE_SIZE && (
          <Pagination page={page} pageSize={PAGE_SIZE} count={members.data.count} onChange={setPage} busy={members.isPlaceholderData} />
        )}
      </div>
      {can("member.change_role") && roles.isError && (
        <p className="mt-2 text-xs text-muted-foreground">
          Changing roles needs the “Read roles” permission to list the available roles.
        </p>
      )}
      {pending && (
        <ConfirmDialog
          title={pending.kind === "remove" ? `Remove ${pending.member.email}?` : `Transfer ownership to ${pending.member.email}?`}
          message={
            pending.kind === "remove"
              ? "They lose access to this workspace immediately."
              : "They become the owner with full control, and your role changes to Admin."
          }
          confirmLabel={pending.kind === "remove" ? "Remove member" : "Transfer ownership"}
          requireText={pending.kind === "transfer" ? pending.member.email : undefined}
          onClose={() => setPending(null)}
          onConfirm={async () => {
            try {
              if (pending.kind === "remove") await workspacesApi.removeMember(w, pending.member.id);
              else await workspacesApi.transferOwnership(w, pending.member.id);
              toast.success(
                pending.kind === "remove"
                  ? `${pending.member.email} removed.`
                  : `${pending.member.email} is now the owner.`,
              );
              await invalidate();
              void queryClient.invalidateQueries({ queryKey: qk.roles(w) });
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

function InvitationsPanel() {
  const w = useWorkspace().id;
  const { can } = useWorkspaceAccess();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [page, setPage] = useState(1);
  const [revoking, setRevoking] = useState<Invitation | null>(null);
  const key = [...qk.invitations(w), { page }];
  const invitations = useQuery({
    queryKey: key,
    queryFn: () => workspacesApi.invitations(w, { page, page_size: PAGE_SIZE }),
    placeholderData: keepWithinScope(key, 3),
  });
  useOutOfRangePage(invitations.error, page, setPage);
  const roles = useAssignableRoles();
  const invalidate = () => queryClient.invalidateQueries({ queryKey: qk.invitations(w) });
  const resend = useMutation({
    mutationFn: (invitation: Invitation) => workspacesApi.resendInvitation(w, invitation.id),
    onSuccess: (inv) => {
      toast.success(`Invitation to ${inv.email} queued again.`);
      void invalidate();
    },
    onError: (error) => toast.error(describeError(error)),
  });
  const changeRole = useMutation({
    mutationFn: ({ invitation, roleId }: { invitation: Invitation; roleId: string }) =>
      workspacesApi.changeInvitationRole(w, invitation.id, roleId),
    onSuccess: (inv) => {
      toast.success(`${inv.email} will join as ${inv.role_name}.`);
      void invalidate();
    },
    onError: (error) => toast.error(describeError(error)),
  });
  const canInvite = can("member.invite");

  return (
    <div>
      <h3 className="text-xs font-semibold">Invitations</h3>
      {canInvite && <InviteForm roles={roles.data} rolesError={roles.isError} onInvited={() => void invalidate()} />}
      <div className="mt-3 overflow-hidden rounded-md border border-border">
        <div className="overflow-x-auto">
          {invitations.isPending ? (
            <TableSkeleton rows={2} />
          ) : invitations.isError ? (
            <ErrorState error={invitations.error} onRetry={() => void invitations.refetch()} compact />
          ) : !invitations.data.results.length ? (
            <p className="p-4 text-xs text-muted-foreground">No invitations sent yet.</p>
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Email</th>
                  <th>Role</th>
                  <th>Status</th>
                  <th>Email delivery</th>
                  <th>Expires</th>
                  <th><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {invitations.data.results.map((invitation) => {
                  const isPending = invitation.status === "pending";
                  return (
                    <tr key={invitation.id}>
                      <td className="text-foreground">{invitation.email}</td>
                      <td>
                        {isPending && canInvite && roles.isSuccess ? (
                          <select
                            aria-label={`Role for ${invitation.email}`}
                            value={invitation.role_id}
                            disabled={changeRole.isPending}
                            onChange={(e) => changeRole.mutate({ invitation, roleId: e.target.value })}
                            className="control-select"
                          >
                            {!roles.data.some((r) => r.id === invitation.role_id) && (
                              <option value={invitation.role_id}>{invitation.role_name}</option>
                            )}
                            {roles.data.map((role) => (
                              <option key={role.id} value={role.id}>
                                {role.name}
                              </option>
                            ))}
                          </select>
                        ) : (
                          invitation.role_name
                        )}
                      </td>
                      <td>
                        <Status value={invitation.status} />
                      </td>
                      <td title={invitation.delivery_error || undefined}>
                        <Status value={invitation.delivery_status} />
                        {invitation.delivery_status === "failed" && invitation.delivery_error && (
                          <div className="mt-1 max-w-[180px] truncate text-[11px] text-rose-300">{invitation.delivery_error}</div>
                        )}
                      </td>
                      <td>{formatDateTime(invitation.expires_at)}</td>
                      <td>
                        {isPending && canInvite && (
                          <div className="flex justify-end gap-2">
                            <button
                              title="Resend email"
                              aria-label={`Resend invitation to ${invitation.email}`}
                              disabled={resend.isPending}
                              onClick={() => resend.mutate(invitation)}
                              className="text-muted-foreground hover:text-foreground disabled:opacity-40"
                            >
                              <RotateCw size={14} />
                            </button>
                            <button
                              title="Revoke"
                              aria-label={`Revoke invitation to ${invitation.email}`}
                              onClick={() => setRevoking(invitation)}
                              className="text-muted-foreground hover:text-rose-300"
                            >
                              <X size={14} />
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
        {invitations.isSuccess && invitations.data.count > PAGE_SIZE && (
          <Pagination page={page} pageSize={PAGE_SIZE} count={invitations.data.count} onChange={setPage} busy={invitations.isPlaceholderData} />
        )}
      </div>
      {revoking && (
        <ConfirmDialog
          title={`Revoke invitation to ${revoking.email}?`}
          message="The emailed token stops working. You can invite them again later."
          confirmLabel="Revoke invitation"
          onClose={() => setRevoking(null)}
          onConfirm={async () => {
            try {
              await workspacesApi.revokeInvitation(w, revoking.id);
              toast.success(`Invitation to ${revoking.email} revoked.`);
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

function InviteForm({
  roles,
  rolesError,
  onInvited,
}: {
  roles: Role[] | undefined;
  rolesError: boolean;
  onInvited: () => void;
}) {
  const w = useWorkspace().id;
  const toast = useToast();
  const [email, setEmail] = useState("");
  const [roleId, setRoleId] = useState("");
  const [error, setError] = useState("");
  const invite = useMutation({
    mutationFn: (input: { email: string; role_id: string }) => workspacesApi.invite(w, input),
  });
  const defaultRole = roles?.find((r) => r.is_system && r.codename === "member") ?? roles?.[0];
  const selectedRole = roleId || defaultRole?.id || "";
  if (rolesError)
    return (
      <p className="mt-2 text-xs text-muted-foreground">
        Inviting needs the “Read roles” permission to choose a role.
      </p>
    );
  return (
    <form
      className="mt-3 flex flex-wrap items-start gap-2"
      onSubmit={async (e) => {
        e.preventDefault();
        setError("");
        if (!/^\S+@\S+\.\S+$/.test(email.trim())) {
          setError("Enter a valid email address.");
          return;
        }
        if (!selectedRole) {
          setError("Choose a role.");
          return;
        }
        if (!roleId) setRoleId(selectedRole);
        try {
          const invitation = await invite.mutateAsync({ email: email.trim(), role_id: selectedRole });
          toast.success(`Invitation sent to ${invitation.email}.`);
          setEmail("");
          onInvited();
        } catch (err) {
          const apiError = normalizeApiError(err);
          setError(Object.values(apiError.fieldErrors).flat().join(" ") || apiError.message);
        }
      }}
    >
      <input
        type="email"
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        placeholder="teammate@company.com"
        aria-label="Email to invite"
        className="form-input min-w-[220px] flex-1"
      />
      <select
        aria-label="Role"
        value={selectedRole}
        onChange={(e) => setRoleId(e.target.value)}
        className="form-input w-auto"
        disabled={!roles}
      >
        {(roles ?? []).map((role) => (
          <option key={role.id} value={role.id}>
            {role.name}
          </option>
        ))}
      </select>
      <Button type="submit" disabled={invite.isPending || !roles} className="h-[38px]">
        <Send size={14} />
        Invite
      </Button>
      {error && (
        <p role="alert" className="w-full text-xs text-red-300">
          {error}
        </p>
      )}
    </form>
  );
}

export { MembersSettings };
