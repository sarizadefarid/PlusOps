// Paths are relative to VITE_API_BASE_URL (default "/api").
// Accounts live at /api/accounts/; the other modules are versioned under /api/v1/
// and scoped to a workspace in the URL (see backend/config/urls.py).
const ws = (workspaceId: string) => `/v1/workspaces/${workspaceId}`;
const project = (workspaceId: string, projectId: string) =>
  `${ws(workspaceId)}/projects/${projectId}`;
const environment = (workspaceId: string, projectId: string, environmentId: string) =>
  `${project(workspaceId, projectId)}/environments/${environmentId}`;
const issue = (workspaceId: string, projectId: string, issueId: string) =>
  `${project(workspaceId, projectId)}/issues/${issueId}`;

export const endpoints = {
  auth: {
    register: "/accounts/register/",
    verifyEmail: "/accounts/verify-email/",
    resendVerification: "/accounts/resend-verification/",
    login: "/accounts/login/",
    refresh: "/accounts/token/refresh/",
    logout: "/accounts/logout/",
    me: "/accounts/me/",
    passwordResetRequest: "/accounts/password-reset/request/",
    passwordResetConfirm: "/accounts/password-reset/confirm/",
    changePassword: "/accounts/change-password/",
  },
  workspaces: {
    list: "/v1/workspaces/",
    archived: "/v1/workspaces/archived/",
    acceptInvitation: "/v1/workspaces/invitations/accept/",
    detail: (w: string) => `${ws(w)}/`,
    access: (w: string) => `${ws(w)}/access/`,
    archive: (w: string) => `${ws(w)}/archive/`,
    restore: (w: string) => `${ws(w)}/restore/`,
    suspend: (w: string) => `${ws(w)}/suspend/`,
    activate: (w: string) => `${ws(w)}/activate/`,
    members: (w: string) => `${ws(w)}/members/`,
    member: (w: string, m: string) => `${ws(w)}/members/${m}/`,
    memberRole: (w: string, m: string) => `${ws(w)}/members/${m}/role/`,
    leave: (w: string) => `${ws(w)}/members/leave/`,
    transferOwnership: (w: string) => `${ws(w)}/transfer-ownership/`,
    invitations: (w: string) => `${ws(w)}/invitations/`,
    invitationRevoke: (w: string, i: string) => `${ws(w)}/invitations/${i}/revoke/`,
    invitationResend: (w: string, i: string) => `${ws(w)}/invitations/${i}/resend/`,
    invitationRole: (w: string, i: string) => `${ws(w)}/invitations/${i}/role/`,
    roles: (w: string) => `${ws(w)}/roles/`,
    role: (w: string, r: string) => `${ws(w)}/roles/${r}/`,
    rolePermissions: (w: string, r: string) => `${ws(w)}/roles/${r}/permissions/`,
    auditLogs: (w: string) => `${ws(w)}/audit-logs/`,
  },
  projects: {
    list: (w: string) => `${ws(w)}/projects/`,
    deleted: (w: string) => `${ws(w)}/projects/deleted/`,
    restoreDeleted: (w: string, p: string) => `${project(w, p)}/restore-deleted/`,
    detail: (w: string, p: string) => `${project(w, p)}/`,
    archive: (w: string, p: string) => `${project(w, p)}/archive/`,
    restore: (w: string, p: string) => `${project(w, p)}/restore/`,
    environments: (w: string, p: string) => `${project(w, p)}/environments/`,
    apiKey: (w: string, p: string, e: string) => `${environment(w, p, e)}/api-keys/`,
    apiKeyRotate: (w: string, p: string, e: string) => `${environment(w, p, e)}/api-keys/rotate/`,
    apiKeyRevoke: (w: string, p: string, e: string) => `${environment(w, p, e)}/api-keys/revoke/`,
  },
  events: {
    list: (w: string, p: string) => `${project(w, p)}/events/`,
    workspaceList: (w: string) => `${ws(w)}/events/`,
    stats: (w: string, p: string) => `${project(w, p)}/events/stats/`,
    detail: (w: string, p: string, e: string) => `${project(w, p)}/events/${e}/`,
  },
  issues: {
    list: (w: string, p: string) => `${project(w, p)}/issues/`,
    workspaceList: (w: string) => `${ws(w)}/issues/`,
    detail: (w: string, p: string, i: string) => `${issue(w, p, i)}/`,
    events: (w: string, p: string, i: string) => `${issue(w, p, i)}/events/`,
    activity: (w: string, p: string, i: string) => `${issue(w, p, i)}/activity/`,
    action: (w: string, p: string, i: string, action: "resolve" | "reopen" | "ignore" | "unignore") =>
      `${issue(w, p, i)}/${action}/`,
    assignment: (w: string, p: string, i: string) => `${issue(w, p, i)}/assignment/`,
    priority: (w: string, p: string, i: string) => `${issue(w, p, i)}/priority/`,
  },
  analytics: {
    overview: (w: string) => `${ws(w)}/analytics/overview/`,
    timeseries: (w: string) => `${ws(w)}/analytics/timeseries/`,
    events: (w: string) => `${ws(w)}/analytics/events/`,
    issues: (w: string) => `${ws(w)}/analytics/issues/`,
    projects: (w: string) => `${ws(w)}/analytics/projects/`,
    environments: (w: string) => `${ws(w)}/analytics/environments/`,
  },
  alerts: {
    rules: (w: string) => `${ws(w)}/alerts/rules/`,
    rule: (w: string, r: string) => `${ws(w)}/alerts/rules/${r}/`,
    ruleAction: (w: string, r: string, action: "pause" | "activate" | "disable") =>
      `${ws(w)}/alerts/rules/${r}/${action}/`,
    instances: (w: string) => `${ws(w)}/alerts/instances/`,
    instance: (w: string, i: string) => `${ws(w)}/alerts/instances/${i}/`,
    deliveries: (w: string, i: string) => `${ws(w)}/alerts/instances/${i}/deliveries/`,
    channels: (w: string) => `${ws(w)}/alerts/channels/`,
    channel: (w: string, c: string) => `${ws(w)}/alerts/channels/${c}/`,
  },
} as const;

/** Appends a query string, skipping undefined/null/empty values. */
export function withQuery(
  path: string,
  params: Record<string, string | number | boolean | null | undefined>,
): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    search.set(key, String(value));
  }
  const query = search.toString();
  return query ? `${path}?${query}` : path;
}
