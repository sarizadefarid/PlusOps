import { apiRequest } from "./client";
import { endpoints, withQuery } from "./endpoints";
import type {
  ApiKeyCreated,
  Environment,
  Paginated,
  Project,
  ProjectCreated,
} from "@/types";

const e = endpoints.projects;

export type ProjectInput = {
  name: string;
  platform: string;
  description?: string;
  website_url?: string;
};
export type ProjectListParams = {
  page?: number;
  page_size?: number;
  include_archived?: boolean;
  /** Case-insensitive partial match on name or platform (server-side). */
  search?: string;
};
export type DeletedProjectListParams = {
  page?: number;
  page_size?: number;
  search?: string;
};

export const projectsApi = {
  list: (w: string, params: ProjectListParams = {}) =>
    apiRequest<Paginated<Project>>(withQuery(e.list(w), params)),
  create: (w: string, input: ProjectInput) =>
    apiRequest<ProjectCreated>(e.list(w), { method: "POST", body: input }),
  get: (w: string, p: string) => apiRequest<Project>(e.detail(w, p)),
  update: (w: string, p: string, input: Partial<ProjectInput>) =>
    apiRequest<Project>(e.detail(w, p), { method: "PATCH", body: input }),
  /** Soft delete. */
  remove: (w: string, p: string) =>
    apiRequest<void>(e.detail(w, p), { method: "DELETE" }),
  archive: (w: string, p: string) =>
    apiRequest<Project>(e.archive(w, p), { method: "POST" }),
  restore: (w: string, p: string) =>
    apiRequest<Project>(e.restore(w, p), { method: "POST" }),
  /** Soft-deleted projects, newest deletion first (requires `workspace.update`). */
  listDeleted: (w: string, params: DeletedProjectListParams = {}) =>
    apiRequest<Paginated<Project>>(withQuery(e.deleted(w), params)),
  restoreDeleted: (w: string, p: string) =>
    apiRequest<Project>(e.restoreDeleted(w, p), { method: "POST" }),
  environments: (w: string, p: string) =>
    apiRequest<Environment[]>(e.environments(w, p)),
  // Ingestion keys are returned in plaintext exactly once; callers must not
  // cache or log them.
  createApiKey: (w: string, p: string, env: string) =>
    apiRequest<ApiKeyCreated>(e.apiKey(w, p, env), { method: "POST" }),
  rotateApiKey: (w: string, p: string, env: string) =>
    apiRequest<ApiKeyCreated>(e.apiKeyRotate(w, p, env), { method: "POST" }),
  revokeApiKey: (w: string, p: string, env: string) =>
    apiRequest<unknown>(e.apiKeyRevoke(w, p, env), { method: "POST" }),
};
