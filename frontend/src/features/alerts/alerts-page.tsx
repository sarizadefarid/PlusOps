import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, Pause, Pencil, Play, Plus } from "lucide-react";
import { useWorkspace, useWorkspaceAccess } from "@/app/providers/workspace-provider";
import { useProject } from "@/hooks/use-projects";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Modal } from "@/components/ui/modal";
import {
  EmptyState,
  ErrorState,
  Filter,
  JsonBlock,
  Level,
  PageHeader,
  Pagination,
  Skeleton,
  Status,
  TableSkeleton,
  useOutOfRangePage,
} from "@/components/ui/data-states";
import { useToast } from "@/components/ui/toast";
import { formatDateTime, formatNumber, timeAgo } from "@/lib/format";
import { cn } from "@/lib/utils";
import { oneOf, uuidParam } from "@/lib/url-state";
import { alertsApi } from "@/services/api/alerts";
import { describeError } from "@/services/api/errors";
import { keepWithinScope, qk } from "@/services/api/query-keys";
import type { AlertRule, AlertRuleStatus } from "@/types";
import { AlertRuleForm, THRESHOLD_TYPES, ruleTypeLabels } from "./alert-rule-form";

const PAGE_SIZE = 20;
const RULE_STATUSES = ["", "active", "paused", "disabled"] as const;
const INSTANCE_STATUSES = ["", "firing", "resolved"] as const;

function AlertsPage() {
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "instances" ? "instances" : "rules";
  const { can } = useWorkspaceAccess();
  const [creating, setCreating] = useState(false);
  const setTab = (next: string) => setParams(next === "rules" ? {} : { tab: next });
  return (
    <div>
      <PageHeader
        title="Alerts"
        description="Get notified when your applications need attention."
        actions={
          tab === "rules" ? (
            <Button
              size="sm"
              onClick={() => setCreating(true)}
              disabled={!can("alert_rule.create")}
              title={can("alert_rule.create") ? undefined : "Your role can’t create alert rules"}
            >
              <Plus size={14} />
              Create alert
            </Button>
          ) : undefined
        }
      />
      <div
        className="mt-5 flex gap-1 border-b border-border"
        role="tablist"
        aria-label="Alerts"
        onKeyDown={(e) => {
          // Arrow keys move between the two tabs (WAI-ARIA tabs pattern).
          if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
          e.preventDefault();
          const next = tab === "rules" ? "instances" : "rules";
          setTab(next);
          document.getElementById(`alerts-tab-${next}`)?.focus();
        }}
      >
        {[
          ["rules", "Rules"],
          ["instances", "Triggered alerts"],
        ].map(([value, label]) => (
          <button
            key={value}
            id={`alerts-tab-${value}`}
            role="tab"
            aria-selected={tab === value}
            aria-controls="alerts-panel"
            tabIndex={tab === value ? 0 : -1}
            onClick={() => setTab(value)}
            className={cn(
              "-mb-px border-b-2 px-3 py-2 text-xs",
              tab === value
                ? "border-primary text-foreground"
                : "border-transparent text-muted-foreground hover:text-foreground",
            )}
          >
            {label}
          </button>
        ))}
      </div>
      <div id="alerts-panel" role="tabpanel" aria-labelledby={`alerts-tab-${tab}`}>
        {tab === "rules" ? (
          <RulesTab creating={creating} onCloseCreate={() => setCreating(false)} />
        ) : (
          <InstancesTab />
        )}
      </div>
    </div>
  );
}

type RuleAction = { kind: "pause" | "activate" | "disable"; rule: AlertRule };

function RulesTab({ creating, onCloseCreate }: { creating: boolean; onCloseCreate: () => void }) {
  const w = useWorkspace().id;
  const { can } = useWorkspaceAccess();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [params, setParams] = useSearchParams();
  const status = oneOf<AlertRuleStatus | "">(params.get("status"), RULE_STATUSES, "");
  const page = Math.max(1, Number(params.get("page")) || 1);
  const [editing, setEditing] = useState<AlertRule | null>(null);
  const [disabling, setDisabling] = useState<AlertRule | null>(null);

  const listKey = [...qk.alertRules(w), { page, status }];
  const rules = useQuery({
    queryKey: listKey,
    queryFn: () => alertsApi.rules(w, { page, status: status || undefined }),
    placeholderData: keepWithinScope(listKey, 3),
  });
  useOutOfRangePage(rules.error, page, (p) => setParam("page", String(p)));
  const channelsAllowed = can("notification_channel.manage");
  const channels = useQuery({
    queryKey: [...qk.channels(w), { page_size: 100 }],
    queryFn: () => alertsApi.channels(w, { page_size: 100 }),
    enabled: channelsAllowed,
  });
  const channelNames = useMemo(
    () => new Map((channels.data?.results ?? []).map((c) => [c.id, c.name])),
    [channels.data],
  );
  // Pausing or disabling a rule can resolve its firing alerts: refresh both lists.
  const invalidate = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: qk.alertRules(w) }),
      queryClient.invalidateQueries({ queryKey: qk.alertInstances(w) }),
    ]);
  const action = useMutation({
    mutationFn: ({ kind, rule }: RuleAction) => alertsApi.ruleAction(w, rule.id, kind),
    onSuccess: (rule) => {
      toast.success(`${rule.name} is now ${rule.status}.`);
      void invalidate();
    },
    onError: (error) => toast.error(describeError(error)),
  });
  const setParam = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.delete("page");
    setParams(next);
  };
  const channelsReady = !channelsAllowed || channels.isSuccess || channels.isError;

  return (
    <>
      <div className="mt-4 flex flex-wrap items-center gap-2">
        <Filter
          label="Status"
          value={status}
          options={[
            { value: "", label: "All" },
            { value: "active", label: "Active" },
            { value: "paused", label: "Paused" },
            { value: "disabled", label: "Disabled" },
          ]}
          onChange={(v) => setParam("status", v)}
        />
        <span className="ml-auto text-xs text-muted-foreground">
          {rules.isSuccess ? `${formatNumber(rules.data.count)} rules` : ""}
        </span>
      </div>
      <div className="mt-4 overflow-hidden rounded-lg border border-border bg-surface">
        <div className="overflow-x-auto">
          {rules.isPending ? (
            <TableSkeleton />
          ) : rules.isError ? (
            <ErrorState error={rules.error} onRetry={() => void rules.refetch()} />
          ) : !rules.data.results.length ? (
            <EmptyState
              title={status ? `No ${status} rules` : "No alert rules yet"}
              description="Alert rules watch error rates and issue changes and notify your channels."
            />
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Rule</th>
                  <th>Condition</th>
                  <th>Scope</th>
                  <th>Severity</th>
                  <th>Notifications</th>
                  <th>Status</th>
                  <th>Last evaluated</th>
                  <th><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {rules.data.results.map((rule) => {
                  const disabled = rule.status === "disabled";
                  return (
                    <tr key={rule.id}>
                      <td className="font-medium text-foreground">
                        {rule.name}
                        <div className="mt-1 max-w-[260px] truncate text-[11px] font-normal text-muted-foreground">
                          {ruleTypeLabels[rule.rule_type]}
                        </div>
                      </td>
                      <td>{describeCondition(rule)}</td>
                      <td>
                        <RuleScope projectId={rule.project_id} environmentId={rule.environment_id} />
                      </td>
                      <td>
                        <Level value={rule.severity} />
                      </td>
                      <td className="max-w-[200px] truncate">
                        {!rule.channel_ids.length
                          ? "None"
                          : channelsAllowed
                            ? rule.channel_ids.map((id) => channelNames.get(id) ?? (channels.data?.next ? "Channel" : "Inactive channel")).join(", ")
                            : `${rule.channel_ids.length} channel${rule.channel_ids.length > 1 ? "s" : ""}`}
                      </td>
                      <td>
                        <Status value={rule.status === "paused" ? "paused" : rule.status} />
                      </td>
                      <td title={rule.last_evaluated_at ?? undefined}>{timeAgo(rule.last_evaluated_at)}</td>
                      <td>
                        <div className="flex justify-end gap-2">
                          <button
                            aria-label={`Edit ${rule.name}`}
                            title={disabled ? "Disabled rules can’t be edited" : "Edit"}
                            disabled={disabled || !can("alert_rule.update") || !channelsReady}
                            onClick={() => setEditing(rule)}
                            className="text-muted-foreground hover:text-foreground disabled:opacity-40"
                          >
                            <Pencil size={14} />
                          </button>
                          {rule.status === "active" ? (
                            <button
                              aria-label={`Pause ${rule.name}`}
                              title="Pause"
                              disabled={!can("alert_rule.update") || action.isPending}
                              onClick={() => action.mutate({ kind: "pause", rule })}
                              className="text-muted-foreground hover:text-foreground disabled:opacity-40"
                            >
                              <Pause size={14} />
                            </button>
                          ) : rule.status === "paused" ? (
                            <button
                              aria-label={`Activate ${rule.name}`}
                              title="Activate"
                              disabled={!can("alert_rule.update") || action.isPending}
                              onClick={() => action.mutate({ kind: "activate", rule })}
                              className="text-muted-foreground hover:text-foreground disabled:opacity-40"
                            >
                              <Play size={14} />
                            </button>
                          ) : null}
                          {!disabled && (
                            <button
                              aria-label={`Disable ${rule.name}`}
                              title="Disable permanently"
                              disabled={!can("alert_rule.disable")}
                              onClick={() => setDisabling(rule)}
                              className="text-muted-foreground hover:text-rose-300 disabled:opacity-40"
                            >
                              <Ban size={14} />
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
        {rules.isSuccess && rules.data.count > PAGE_SIZE && (
          <Pagination
            page={page}
            pageSize={PAGE_SIZE}
            count={rules.data.count}
            busy={rules.isPlaceholderData}
            onChange={(next) => setParam("page", String(next))}
          />
        )}
      </div>
      {(creating || editing) && (
        <Modal
          title={editing ? "Edit alert rule" : "Create alert rule"}
          onClose={() => {
            setEditing(null);
            onCloseCreate();
          }}
          wide
        >
          <AlertRuleForm
            initial={editing ?? undefined}
            channels={channels.data?.results ?? []}
            channelsAvailable={channelsAllowed && channels.isSuccess}
            onCancel={() => {
              setEditing(null);
              onCloseCreate();
            }}
            onSubmit={async (input) => {
              if (editing) {
                const { rule_type: _ruleType, ...changes } = input;
                await alertsApi.updateRule(w, editing.id, changes);
                toast.success("Alert rule updated.");
              } else {
                await alertsApi.createRule(w, input);
                toast.success("Alert rule created.");
              }
              setEditing(null);
              onCloseCreate();
              void invalidate();
            }}
          />
        </Modal>
      )}
      {disabling && (
        <ConfirmDialog
          title={`Disable ${disabling.name}?`}
          message="Disabling is permanent: the rule stops evaluating and can’t be edited or reactivated. Alerts it already triggered stay visible. Use Pause to stop it temporarily."
          confirmLabel="Disable rule"
          onClose={() => setDisabling(null)}
          onConfirm={() => action.mutateAsync({ kind: "disable", rule: disabling })}
        />
      )}
    </>
  );
}

function describeCondition(rule: AlertRule): string {
  if (!THRESHOLD_TYPES.includes(rule.rule_type))
    return rule.rule_type === "critical_issue" ? "Issue becomes critical" : "Resolved issue reopens";
  const op = rule.operator === "gte" ? "≥" : ">";
  const value = Number(rule.threshold);
  const unit = rule.rule_type === "error_rate" ? "%" : rule.rule_type === "error_count" ? " errors" : " occurrences";
  return `${op} ${value}${unit} in ${rule.evaluation_window} min`;
}

function InstancesTab() {
  const w = useWorkspace().id;
  const [params, setParams] = useSearchParams();
  const status = oneOf(params.get("status"), INSTANCE_STATUSES, "");
  const ruleId = uuidParam(params.get("rule"));
  const page = Math.max(1, Number(params.get("page")) || 1);
  const [openId, setOpenId] = useState<string | null>(null);
  const listKey = [...qk.alertInstances(w), { page, status, ruleId }];
  const instances = useQuery({
    queryKey: listKey,
    queryFn: () =>
      alertsApi.instances(w, {
        page,
        status: status || undefined,
        rule_id: ruleId || undefined,
      }),
    placeholderData: keepWithinScope(listKey, 3),
  });
  useOutOfRangePage(instances.error, page, (p) => setParam("page", String(p)));
  const rules = useQuery({
    queryKey: [...qk.alertRules(w), { page: 1, status: "" }],
    queryFn: () => alertsApi.rules(w, { page: 1 }),
  });
  const setParam = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    next.set("tab", "instances");
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.delete("page");
    setParams(next);
  };
  return (
    <>
      <div className="mt-4 flex flex-wrap items-center gap-2">
        <Filter
          label="Status"
          value={status}
          options={[
            { value: "", label: "All" },
            { value: "firing", label: "Firing" },
            { value: "resolved", label: "Resolved" },
          ]}
          onChange={(v) => setParam("status", v)}
        />
        <Filter
          label="Rule"
          value={ruleId}
          options={[
            { value: "", label: "All rules" },
            ...(rules.data?.results ?? []).map((r) => ({ value: r.id, label: r.name })),
          ]}
          onChange={(v) => setParam("rule", v)}
        />
        <span className="ml-auto text-xs text-muted-foreground">
          {instances.isSuccess ? `${formatNumber(instances.data.count)} alerts` : ""}
        </span>
      </div>
      <div className="mt-4 overflow-hidden rounded-lg border border-border bg-surface">
        <div className="overflow-x-auto">
          {instances.isPending ? (
            <TableSkeleton />
          ) : instances.isError ? (
            <ErrorState error={instances.error} onRetry={() => void instances.refetch()} />
          ) : !instances.data.results.length ? (
            <EmptyState
              title="No triggered alerts"
              description={status || ruleId ? "Try changing the filters." : "Alerts appear here when a rule’s condition is met."}
            />
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Rule</th>
                  <th>Severity</th>
                  <th>Status</th>
                  <th>Value</th>
                  <th>Triggered</th>
                  <th>Resolved</th>
                </tr>
              </thead>
              <tbody>
                {instances.data.results.map((instance) => (
                  <tr key={instance.id} className="cursor-pointer" onClick={() => setOpenId(instance.id)}>
                    <td className="font-medium text-foreground">
                      <button className="text-left hover:text-primary">{instance.rule_name}</button>
                      <div className="mt-1 text-[11px] font-normal text-muted-foreground">
                        {ruleTypeLabels[instance.rule_type] ?? instance.rule_type}
                      </div>
                    </td>
                    <td>
                      <Level value={instance.severity} />
                    </td>
                    <td>
                      <Status value={instance.status} />
                    </td>
                    <td>{instance.trigger_value === null ? "—" : Number(instance.trigger_value)}</td>
                    <td title={instance.triggered_at}>{formatDateTime(instance.triggered_at)}</td>
                    <td>{formatDateTime(instance.resolved_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        {instances.isSuccess && instances.data.count > PAGE_SIZE && (
          <Pagination
            page={page}
            pageSize={PAGE_SIZE}
            count={instances.data.count}
            busy={instances.isPlaceholderData}
            onChange={(next) => setParam("page", String(next))}
          />
        )}
      </div>
      {openId && <InstanceDetail instanceId={openId} onClose={() => setOpenId(null)} />}
    </>
  );
}

function InstanceDetail({ instanceId, onClose }: { instanceId: string; onClose: () => void }) {
  const w = useWorkspace().id;
  const [page, setPage] = useState(1);
  const instance = useQuery({
    queryKey: [...qk.alertInstances(w), "detail", instanceId],
    queryFn: () => alertsApi.instance(w, instanceId),
  });
  const deliveriesKey = [...qk.alertInstances(w), "deliveries", instanceId, page];
  const deliveries = useQuery({
    queryKey: deliveriesKey,
    queryFn: () => alertsApi.deliveries(w, instanceId, page),
    placeholderData: keepWithinScope(deliveriesKey, 5),
  });
  useOutOfRangePage(deliveries.error, page, setPage);
  return (
    <Modal title="Triggered alert" onClose={onClose} wide>
      {instance.isPending ? (
        <Skeleton className="mt-4 h-40 w-full" />
      ) : instance.isError ? (
        <ErrorState error={instance.error} onRetry={() => void instance.refetch()} compact />
      ) : (
        <div className="mt-4 space-y-3 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-medium">{instance.data.rule_name}</span>
            <Status value={instance.data.status} />
            <Level value={instance.data.severity} />
          </div>
          <dl className="grid grid-cols-[130px_1fr] gap-x-3 gap-y-1.5">
            <dt className="text-muted-foreground">Triggered</dt>
            <dd>{formatDateTime(instance.data.triggered_at)}</dd>
            <dt className="text-muted-foreground">Resolved</dt>
            <dd>{formatDateTime(instance.data.resolved_at)}</dd>
            <dt className="text-muted-foreground">Last evaluated</dt>
            <dd>{formatDateTime(instance.data.last_evaluated_at)}</dd>
            <dt className="text-muted-foreground">Trigger value</dt>
            <dd>{instance.data.trigger_value === null ? "—" : Number(instance.data.trigger_value)}</dd>
          </dl>
          <div className="text-xs font-medium text-muted-foreground">Context</div>
          <JsonBlock value={instance.data.context} />
        </div>
      )}
      <h3 className="mt-5 text-xs font-medium">Notification deliveries</h3>
      <div className="mt-2 overflow-hidden rounded-md border border-border">
        {deliveries.isPending ? (
          <TableSkeleton rows={2} />
        ) : deliveries.isError ? (
          <ErrorState error={deliveries.error} onRetry={() => void deliveries.refetch()} compact />
        ) : !deliveries.data.results.length ? (
          <p className="p-4 text-xs text-muted-foreground">No notifications were sent for this alert.</p>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Channel</th>
                    <th>Status</th>
                    <th>Attempts</th>
                    <th>Delivered</th>
                    <th>Error</th>
                  </tr>
                </thead>
                <tbody>
                  {deliveries.data.results.map((d) => (
                    <tr key={d.id}>
                      <td>
                        {d.channel_name}
                        <span className="ml-1 text-[11px]">({d.channel_type})</span>
                      </td>
                      <td>
                        <Status value={d.status} />
                      </td>
                      <td>{d.attempts}</td>
                      <td>{formatDateTime(d.delivered_at)}</td>
                      <td className="max-w-[220px] truncate" title={d.error_message}>
                        {d.error_message || (d.next_attempt_at ? `Retry ${formatDateTime(d.next_attempt_at)}` : "—")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {deliveries.data.count > PAGE_SIZE && (
              <Pagination page={page} pageSize={PAGE_SIZE} count={deliveries.data.count} onChange={setPage} busy={deliveries.isPlaceholderData} />
            )}
          </>
        )}
      </div>
    </Modal>
  );
}

export { AlertsPage };

/** "All projects" or the rule's project (and environment), resolved by id. */
function RuleScope({ projectId, environmentId }: { projectId: string | null; environmentId: string | null }) {
  const project = useProject(projectId);
  if (!projectId) return <>All projects</>;
  if (project.isPending) return <>…</>;
  if (project.isError) return <>Unavailable project</>;
  const env = project.data.environments.find((e) => e.id === environmentId);
  return (
    <>
      {project.data.name}
      {project.data.status === "archived" ? " (archived)" : ""}
      {env ? ` · ${env.name}` : ""}
    </>
  );
}
