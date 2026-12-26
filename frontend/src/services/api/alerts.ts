import { apiRequest } from "./client";
import { endpoints, withQuery } from "./endpoints";
import type {
  AlertDelivery,
  AlertInstance,
  AlertRule,
  AlertRuleStatus,
  AlertRuleType,
  AlertSeverity,
  NotificationChannel,
  Paginated,
} from "@/types";

const e = endpoints.alerts;

/** Mirrors AlertRuleInputSerializer. */
export type AlertRuleInput = {
  name: string;
  description?: string;
  rule_type: AlertRuleType;
  project_id?: string | null;
  environment_id?: string | null;
  operator?: "gt" | "gte";
  threshold?: string;
  evaluation_window?: number;
  minimum_sample?: number;
  severity?: AlertSeverity;
  cooldown_period?: number;
  channel_ids?: string[];
};
export type ChannelInput = {
  name: string;
  channel_type: "email" | "webhook";
  email?: string;
  /** Write-only: the backend never returns it, only `webhook_configured`. */
  webhook_url?: string;
};
export type ChannelUpdate = {
  name?: string;
  email?: string;
  webhook_url?: string;
  active?: boolean;
};

export const alertsApi = {
  rules: (w: string, params: { page?: number; status?: AlertRuleStatus } = {}) =>
    apiRequest<Paginated<AlertRule>>(withQuery(e.rules(w), params)),
  rule: (w: string, id: string) => apiRequest<AlertRule>(e.rule(w, id)),
  createRule: (w: string, input: AlertRuleInput) =>
    apiRequest<AlertRule>(e.rules(w), { method: "POST", body: input }),
  updateRule: (w: string, id: string, input: Partial<AlertRuleInput>) =>
    apiRequest<AlertRule>(e.rule(w, id), { method: "PATCH", body: input }),
  /** pause / activate need alert_rule.update; disable (terminal) needs alert_rule.disable. */
  ruleAction: (w: string, id: string, action: "pause" | "activate" | "disable") =>
    apiRequest<AlertRule>(e.ruleAction(w, id, action), { method: "POST" }),

  instances: (
    w: string,
    params: { page?: number; status?: "firing" | "resolved"; rule_id?: string } = {},
  ) => apiRequest<Paginated<AlertInstance>>(withQuery(e.instances(w), params)),
  instance: (w: string, id: string) => apiRequest<AlertInstance>(e.instance(w, id)),
  deliveries: (w: string, id: string, page = 1) =>
    apiRequest<Paginated<AlertDelivery>>(withQuery(e.deliveries(w, id), { page })),

  channels: (w: string, params: { page?: number; page_size?: number } = {}) =>
    apiRequest<Paginated<NotificationChannel>>(withQuery(e.channels(w), params)),
  createChannel: (w: string, input: ChannelInput) =>
    apiRequest<NotificationChannel>(e.channels(w), { method: "POST", body: input }),
  updateChannel: (w: string, id: string, input: ChannelUpdate) =>
    apiRequest<NotificationChannel>(e.channel(w, id), { method: "PATCH", body: input }),
  /** Deactivates the channel (the backend keeps it for delivery history). */
  disableChannel: (w: string, id: string) =>
    apiRequest<void>(e.channel(w, id), { method: "DELETE" }),
};
