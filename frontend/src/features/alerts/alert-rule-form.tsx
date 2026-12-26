import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/data-states";
import { applyServerErrors } from "@/lib/forms";
import type { AlertRuleInput } from "@/services/api/alerts";
import type { AlertRule, AlertRuleType, NotificationChannel } from "@/types";
import { useProject } from "@/hooks/use-projects";
import { ProjectPicker } from "@/components/project-picker";

export const ruleTypeLabels: Record<AlertRuleType, string> = {
  error_rate: "Error rate threshold",
  error_count: "Error count threshold",
  issue_occurrences: "Issue occurrence threshold",
  critical_issue: "Critical issue",
  issue_reopened: "Issue reopened",
};
/** Event-driven types fire on issue changes; the others are evaluated over a window. */
export const THRESHOLD_TYPES: AlertRuleType[] = ["error_rate", "error_count", "issue_occurrences"];

const schema = z
  .object({
    name: z.string().trim().min(1, "Enter a rule name.").max(150),
    description: z.string().max(1000),
    rule_type: z.enum(["error_rate", "error_count", "critical_issue", "issue_reopened", "issue_occurrences"]),
    project_id: z.string(),
    environment_id: z.string(),
    operator: z.enum(["gt", "gte"]),
    threshold: z.string().trim(),
    evaluation_window: z.coerce.number().int().min(1, "At least 1 minute.").max(10080, "At most 7 days (10080)."),
    minimum_sample: z.coerce.number().int().min(1).max(1_000_000),
    severity: z.enum(["info", "warning", "error", "critical"]),
    cooldown_period: z.coerce.number().int().min(0).max(10080, "At most 7 days (10080)."),
    channel_ids: z.array(z.string()),
  })
  .superRefine((values, ctx) => {
    if (!THRESHOLD_TYPES.includes(values.rule_type)) return;
    const threshold = Number(values.threshold);
    if (!values.threshold || Number.isNaN(threshold) || threshold <= 0)
      ctx.addIssue({ code: "custom", path: ["threshold"], message: "Must be greater than zero." });
    else if (values.rule_type === "error_rate" && threshold > 100)
      ctx.addIssue({ code: "custom", path: ["threshold"], message: "Cannot exceed 100 percent." });
    else if (values.rule_type !== "error_rate" && !Number.isInteger(threshold))
      ctx.addIssue({ code: "custom", path: ["threshold"], message: "Count thresholds must be whole numbers." });
  });
type FormInput = z.input<typeof schema>;
type FormOutput = z.output<typeof schema>;

export function AlertRuleForm({
  initial,
  channels,
  channelsAvailable,
  onSubmit,
  onCancel,
}: {
  initial?: AlertRule;
  channels: NotificationChannel[];
  /** False when the user can't list channels (no notification_channel.manage). */
  channelsAvailable: boolean;
  onSubmit: (input: AlertRuleInput) => Promise<unknown>;
  onCancel: () => void;
}) {
  const [banner, setBanner] = useState("");
  const {
    register,
    handleSubmit,
    watch,
    setValue,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<FormInput, unknown, FormOutput>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: initial?.name ?? "",
      description: initial?.description ?? "",
      rule_type: initial?.rule_type ?? "error_rate",
      project_id: initial?.project_id ?? "",
      environment_id: initial?.environment_id ?? "",
      operator: initial?.operator ?? "gt",
      threshold: initial ? String(Number(initial.threshold)) : "5",
      evaluation_window: initial?.evaluation_window ?? 5,
      minimum_sample: initial?.minimum_sample ?? 20,
      severity: initial?.severity ?? "warning",
      cooldown_period: initial?.cooldown_period ?? 15,
      channel_ids: initial?.channel_ids ?? [],
    },
  });
  const ruleType = watch("rule_type");
  const projectId = watch("project_id");
  const selectedChannels = watch("channel_ids");
  const project = useProject(projectId || null).data;
  const thresholdType = THRESHOLD_TYPES.includes(ruleType);
  const err = (key: keyof FormInput) => {
    const message = errors[key]?.message;
    return message ? [String(message)] : undefined;
  };
  // The backend accepts only active channels, so inactive ones are dropped on save.
  const channelChoices = channels.filter((c) => c.active);
  const activeIds = new Set(channelChoices.map((c) => c.id));
  const droppedInactive = selectedChannels.some((id) => !activeIds.has(id));

  return (
    <form
      className="mt-5 space-y-4"
      onSubmit={handleSubmit(async (values) => {
        setBanner("");
        const input: AlertRuleInput = {
          name: values.name,
          description: values.description,
          rule_type: values.rule_type,
          project_id: values.project_id || null,
          environment_id: values.project_id && values.environment_id ? values.environment_id : null,
          severity: values.severity,
          cooldown_period: values.cooldown_period,
          ...(thresholdType && {
            operator: values.operator,
            threshold: values.threshold,
            evaluation_window: values.evaluation_window,
            ...(values.rule_type === "error_rate" && { minimum_sample: values.minimum_sample }),
          }),
          ...(channelsAvailable && {
            channel_ids: values.channel_ids.filter((id) => activeIds.has(id)),
          }),
        };
        try {
          await onSubmit(input);
        } catch (error) {
          setBanner(
            applyServerErrors(error, setError, [
              "name", "description", "rule_type", "project_id", "environment_id", "operator",
              "threshold", "evaluation_window", "minimum_sample", "severity", "cooldown_period", "channel_ids",
            ]),
          );
        }
      })}
    >
      <label className="block text-xs font-medium">
        Rule name
        <input {...register("name")} placeholder="High error rate" className="form-input mt-1.5" />
        <FieldError messages={err("name")} />
      </label>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block text-xs font-medium">
          Type
          <select {...register("rule_type")} disabled={!!initial} className="form-input mt-1.5">
            {Object.entries(ruleTypeLabels).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="block text-xs font-medium">
          Severity
          <select {...register("severity")} className="form-input mt-1.5">
            {["info", "warning", "error", "critical"].map((x) => (
              <option key={x} value={x}>
                {x}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        {/* A div, not a label: the picker holds its own buttons and search field. */}
        <div className="block text-xs font-medium">
          <span id="alert-rule-project-label">Project</span>
          <input type="hidden" {...register("project_id")} />
          <div className="mt-1.5" role="group" aria-labelledby="alert-rule-project-label">
            <ProjectPicker
              label=""
              value={projectId ?? ""}
              onChange={(id) => {
                setValue("project_id", id, { shouldDirty: true, shouldValidate: true });
                setValue("environment_id", "");
              }}
            />
          </div>
          <FieldError messages={err("project_id")} />
        </div>
        <label className="block text-xs font-medium">
          Environment
          <select {...register("environment_id")} disabled={!project} className="form-input mt-1.5 disabled:opacity-50">
            <option value="">All environments</option>
            {(project?.environments ?? []).map((env) => (
              <option key={env.id} value={env.id}>
                {env.name}
              </option>
            ))}
          </select>
          <FieldError messages={err("environment_id")} />
        </label>
      </div>
      {thresholdType && (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            <label className="block text-xs font-medium">
              Condition
              <select {...register("operator")} className="form-input mt-1.5">
                <option value="gt">Greater than</option>
                <option value="gte">At least</option>
              </select>
            </label>
            <label className="block text-xs font-medium">
              Threshold{ruleType === "error_rate" ? " (%)" : ""}
              <input {...register("threshold")} inputMode="decimal" className="form-input mt-1.5" />
              <FieldError messages={err("threshold")} />
            </label>
            <label className="block text-xs font-medium">
              Window (min)
              <input {...register("evaluation_window")} type="number" min={1} max={10080} className="form-input mt-1.5" />
              <FieldError messages={err("evaluation_window")} />
            </label>
          </div>
          {ruleType === "error_rate" && (
            <label className="block text-xs font-medium">
              Minimum events in window
              <input {...register("minimum_sample")} type="number" min={1} className="form-input mt-1.5" />
              <FieldError messages={err("minimum_sample")} />
            </label>
          )}
        </>
      )}
      <label className="block text-xs font-medium">
        Cooldown (minutes between notifications)
        <input {...register("cooldown_period")} type="number" min={0} max={10080} className="form-input mt-1.5" />
        <FieldError messages={err("cooldown_period")} />
      </label>
      <fieldset className="text-xs">
        <legend className="font-medium">Notify channels</legend>
        {!channelsAvailable ? (
          <p className="mt-1.5 text-xs text-muted-foreground">
            Your role can’t view notification channels{initial ? "; the rule keeps its current channels." : "."}
          </p>
        ) : !channelChoices.length ? (
          <p className="mt-1.5 text-xs text-muted-foreground">
            No active channels. Add one in Settings → Notifications.
          </p>
        ) : (
          <div className="mt-1.5 space-y-1.5">
            {channelChoices.map((channel) => (
              <label key={channel.id} className="flex items-center gap-2">
                <input type="checkbox" value={channel.id} {...register("channel_ids")} />
                {channel.name}
                <span className="text-[11px] text-muted-foreground">{channel.channel_type}</span>
              </label>
            ))}
          </div>
        )}
        {channelsAvailable && droppedInactive && (
          <p className="mt-1.5 text-xs text-amber-200">
            This rule uses a deactivated channel; it will be removed when you save.
          </p>
        )}
        <FieldError messages={err("channel_ids")} />
      </fieldset>
      <label className="block text-xs font-medium">
        Description <span className="text-muted-foreground">(optional)</span>
        <textarea {...register("description")} rows={2} className="form-input mt-1.5" />
      </label>
      {banner && (
        <p role="alert" className="text-xs text-red-300">
          {banner}
        </p>
      )}
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? "Saving…" : initial ? "Save rule" : "Create rule"}
        </Button>
      </div>
    </form>
  );
}
