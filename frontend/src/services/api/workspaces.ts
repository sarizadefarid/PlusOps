import { apiRequest } from "./client";
import { endpoints, withQuery } from "./endpoints";
import type {
  AuditLog,
  Invitation,
  Membership,
  Paginated,
  Role,
  Workspace,
} from "@/types";

const e = endpoints.workspaces;

export type WorkspaceInput = {
  name: string;
  slug: string;
  description?: string;
  website?: string;
  timezone?: string;
};
/** GET /workspaces/{id}/access/: owners hold every permission. */
export type WorkspaceAccessInfo = { membership: Membership; permissions: string[] };
export type PageParams = { page?: number; page_size?: number };
/** `search`: case-insensitive partial match on name or slug (server-side). */
export type WorkspaceListParams = PageParams & { search?: string };

export const workspacesApi = {
  /** Active and suspended workspaces the user is an active member of. */
  list: (params: WorkspaceListParams = {}) =>
    apiRequest<Paginated<Workspace>>(withQuery(e.list, params)),
  /** Archived workspaces the user may restore (owner or `workspace.update`). */
  archived: (params: WorkspaceListParams = {}) =>
    apiRequest<Paginated<Workspace>>(withQuery(e.archived, params)),
  create: (input: WorkspaceInput) =>
    apiRequest<Workspace>(e.list, { method: "POST", body: input }),
  get: (w: string) => apiRequest<Workspace>(e.detail(w)),
  /** The caller's own membership and effective permissions (any active member). */
  access: (w: string) => apiRequest<WorkspaceAccessInfo>(e.access(w)),
  update: (w: string, input: Partial<WorkspaceInput>) =>
    apiRequest<Workspace>(e.detail(w), { method: "PATCH", body: input }),
  /** Soft delete (owner/`workspace.archive`). */
  remove: (w: string) => apiRequest<void>(e.detail(w), { method: "DELETE" }),
  archive: (w: string) => apiRequest<Workspace>(e.archive(w), { method: "POST" }),
  restore: (w: string) => apiRequest<Workspace>(e.restore(w), { method: "POST" }),
  suspend: (w: string) => apiRequest<Workspace>(e.suspend(w), { method: "POST" }),
  activate: (w: string) => apiRequest<Workspace>(e.activate(w), { method: "POST" }),

  members: (w: string, params: PageParams = {}) =>
    apiRequest<Paginated<Membership>>(withQuery(e.members(w), params)),
  removeMember: (w: string, membershipId: string) =>
    apiRequest<Membership>(e.member(w, membershipId), { method: "DELETE" }),
  changeMemberRole: (w: string, membershipId: string, roleId: string) =>
    apiRequest<Membership>(e.memberRole(w, membershipId), {
      method: "PATCH",
      body: { role_id: roleId },
    }),
  leave: (w: string) => apiRequest<Membership>(e.leave(w), { method: "POST" }),
  transferOwnership: (w: string, membershipId: string) =>
    apiRequest<Membership>(e.transferOwnership(w), {
      method: "POST",
      body: { membership_id: membershipId },
    }),

  invitations: (w: string, params: PageParams = {}) =>
    apiRequest<Paginated<Invitation>>(withQuery(e.invitations(w), params)),
  invite: (w: string, input: { email: string; role_id: string }) =>
    apiRequest<Invitation>(e.invitations(w), { method: "POST", body: input }),
  revokeInvitation: (w: string, id: string) =>
    apiRequest<Invitation>(e.invitationRevoke(w, id), { method: "POST" }),
  resendInvitation: (w: string, id: string) =>
    apiRequest<Invitation>(e.invitationResend(w, id), { method: "POST" }),
  changeInvitationRole: (w: string, id: string, roleId: string) =>
    apiRequest<Invitation>(e.invitationRole(w, id), {
      method: "PATCH",
      body: { role_id: roleId },
    }),
  /** Joins the workspace the emailed token belongs to. */
  acceptInvitation: (token: string) =>
    apiRequest<Membership>(e.acceptInvitation, {
      method: "POST",
      body: { token },
    }),

  roles: (w: string, params: PageParams = {}) =>
    apiRequest<Paginated<Role>>(withQuery(e.roles(w), params)),
  createRole: (w: string, input: { name: string; description?: string }) =>
    apiRequest<Role>(e.roles(w), { method: "POST", body: input }),
  updateRole: (w: string, id: string, input: { name?: string; description?: string }) =>
    apiRequest<Role>(e.role(w, id), { method: "PATCH", body: input }),
  deleteRole: (w: string, id: string) =>
    apiRequest<void>(e.role(w, id), { method: "DELETE" }),
  setRolePermissions: (w: string, id: string, permissions: string[]) =>
    apiRequest<Role>(e.rolePermissions(w, id), {
      method: "PUT",
      body: { permissions },
    }),

  auditLogs: (w: string, params: PageParams = {}) =>
    apiRequest<Paginated<AuditLog>>(withQuery(e.auditLogs(w), params)),
};
