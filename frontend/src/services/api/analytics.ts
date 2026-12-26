import { apiRequest } from "./client";
import { endpoints, withQuery } from "./endpoints";
import type {
  AnalyticsInterval,
  AnalyticsOverview,
  EventBreakdown,
  IssueBreakdown,
  ProjectComparison,
  TimeSeriesPoint,
} from "@/types";

const e = endpoints.analytics;

/** Mirrors AnalyticsQuerySerializer. start/end are ISO timestamps with a timezone, sent together. */
export type AnalyticsScope = {
  project_id?: string;
  environment_id?: string;
  start?: string;
  end?: string;
};

export const analyticsApi = {
  overview: (w: string, scope: AnalyticsScope = {}) =>
    apiRequest<AnalyticsOverview>(withQuery(e.overview(w), scope)),
  timeseries: (
    w: string,
    scope: AnalyticsScope & { start: string; end: string; interval: AnalyticsInterval },
  ) => apiRequest<TimeSeriesPoint[]>(withQuery(e.timeseries(w), scope)),
  events: (w: string, scope: AnalyticsScope = {}) =>
    apiRequest<EventBreakdown>(withQuery(e.events(w), scope)),
  /** Not date-filtered by the backend: start/end are ignored. */
  issues: (w: string, scope: Pick<AnalyticsScope, "project_id" | "environment_id"> = {}) =>
    apiRequest<IssueBreakdown>(withQuery(e.issues(w), scope)),
  projects: (w: string, scope: Omit<AnalyticsScope, "environment_id"> = {}) =>
    apiRequest<ProjectComparison[]>(withQuery(e.projects(w), scope)),
};
