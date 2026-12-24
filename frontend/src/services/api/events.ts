import { apiRequest } from "./client";
import { endpoints, withQuery } from "./endpoints";
import type {
  AppEvent,
  EventCategory,
  EventCategoryStat,
  EventLevel,
  Paginated,
} from "@/types";

const e = endpoints.events;

/** Mirrors EventFilterSerializer. from_date/to_date must be sent together. */
export type EventFilters = {
  page?: number;
  page_size?: number;
  environment_id?: string;
  category?: EventCategory;
  level?: EventLevel;
  event_type?: string;
  release?: string;
  sdk_name?: string;
  search?: string;
  from_date?: string;
  to_date?: string;
  ordering?: "received_at" | "-received_at" | "occurred_at" | "-occurred_at";
};

/** Workspace-wide list: every EventFilters field plus an optional project. */
export type WorkspaceEventFilters = EventFilters & { project_id?: string };

export const eventsApi = {
  /** Events of every active project in the workspace. */
  listWorkspace: (w: string, filters: WorkspaceEventFilters = {}) =>
    apiRequest<Paginated<AppEvent>>(withQuery(e.workspaceList(w), filters)),
  list: (w: string, p: string, filters: EventFilters = {}) =>
    apiRequest<Paginated<AppEvent>>(withQuery(e.list(w, p), filters)),
  get: (w: string, p: string, id: string) =>
    apiRequest<AppEvent>(e.detail(w, p, id)),
  /** All-time event counts by category for one project. */
  stats: (w: string, p: string) =>
    apiRequest<EventCategoryStat[]>(e.stats(w, p)),
};
