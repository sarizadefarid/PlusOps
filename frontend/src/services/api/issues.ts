import { apiRequest } from "./client";
import { endpoints, withQuery } from "./endpoints";
import type {
  AppEvent,
  Issue,
  IssueActivity,
  IssuePriority,
  IssueStatus,
  Paginated,
} from "@/types";

const e = endpoints.issues;

/** Mirrors IssueFilterSerializer. */
export type IssueFilters = {
  page?: number;
  page_size?: number;
  environment_id?: string;
  status?: IssueStatus;
  priority?: IssuePriority;
  /** first_seen >= this timestamp. */
  first_seen?: string;
  /** last_seen <= this timestamp. */
  last_seen?: string;
  search?: string;
  ordering?: string;
  /** Integer user id (accounts.User primary key). */
  assigned_to_id?: number;
  /** Only issues without an assignee; cannot be combined with assigned_to_id. */
  unassigned?: boolean;
};
/** Workspace-wide list: every IssueFilters field plus an optional project. */
export type WorkspaceIssueFilters = IssueFilters & { project_id?: string };
export type IssueAction = "resolve" | "reopen" | "ignore" | "unignore";

export const issuesApi = {
  /** Issues of every active project in the workspace. */
  listWorkspace: (w: string, filters: WorkspaceIssueFilters = {}) =>
    apiRequest<Paginated<Issue>>(withQuery(e.workspaceList(w), filters)),
  list: (w: string, p: string, filters: IssueFilters = {}) =>
    apiRequest<Paginated<Issue>>(withQuery(e.list(w, p), filters)),
  get: (w: string, p: string, id: string) =>
    apiRequest<Issue>(e.detail(w, p, id)),
  events: (w: string, p: string, id: string, page = 1) =>
    apiRequest<Paginated<AppEvent>>(withQuery(e.events(w, p, id), { page })),
  activity: (w: string, p: string, id: string, page = 1) =>
    apiRequest<Paginated<IssueActivity>>(withQuery(e.activity(w, p, id), { page })),
  act: (w: string, p: string, id: string, action: IssueAction) =>
    apiRequest<Issue>(e.action(w, p, id, action), { method: "POST" }),
  setPriority: (w: string, p: string, id: string, priority: IssuePriority) =>
    apiRequest<Issue>(e.priority(w, p, id), { method: "PATCH", body: { priority } }),
  /** Assign to an active workspace member by integer user id (null unassigns). */
  assign: (w: string, p: string, id: string, userId: number | null) =>
    apiRequest<Issue>(e.assignment(w, p, id), {
      method: "PATCH",
      body: { assigned_to: userId },
    }),
};
