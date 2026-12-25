import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, Copy, KeyRound, RotateCw, Trash2 } from "lucide-react";
import { useWorkspace, useWorkspaceAccess } from "@/app/providers/workspace-provider";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Modal } from "@/components/ui/modal";
import { FieldError, Status } from "@/components/ui/data-states";
import { useToast } from "@/components/ui/toast";
import { applyServerErrors } from "@/lib/forms";
import { describeError } from "@/services/api/errors";
import { projectsApi, type ProjectInput } from "@/services/api/projects";
import { qk } from "@/services/api/query-keys";
import type { Environment, Project } from "@/types";

export const PLATFORMS = ["React", "Django", "Python", "Node.js", "Go", "Java", "Ruby", "PHP", ".NET", "iOS", "Android", "Other"];

const projectSchema = z.object({
  name: z.string().trim().min(1, "Enter a project name.").max(150),
  platform: z.string().trim().min(1, "Choose a platform.").max(100),
  description: z.string(),
  website_url: z
    .string()
    .trim()
    .refine((v) => v === "" || /^https?:\/\/\S+$/i.test(v), "Enter a valid http(s) URL."),
});
type ProjectFormValues = z.infer<typeof projectSchema>;

/** Create and edit form; the caller performs the request. */
export function ProjectForm({
  initial,
  submitLabel,
  onSubmit,
  onCancel,
}: {
  initial?: Project;
  submitLabel: string;
  onSubmit: (input: ProjectInput) => Promise<unknown>;
  onCancel?: () => void;
}) {
  const [banner, setBanner] = useState("");
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<ProjectFormValues>({
    resolver: zodResolver(projectSchema),
    defaultValues: {
      name: initial?.name ?? "",
      platform: initial?.platform ?? "React",
      description: initial?.description ?? "",
      website_url: initial?.website_url ?? "",
    },
  });
  const platforms =
    initial && !PLATFORMS.includes(initial.platform) ? [initial.platform, ...PLATFORMS] : PLATFORMS;
  return (
    <form
      className="mt-5 space-y-4"
      onSubmit={handleSubmit(async (values) => {
        setBanner("");
        try {
          await onSubmit({
            name: values.name,
            platform: values.platform,
            description: values.description,
            website_url: values.website_url,
          });
        } catch (error) {
          setBanner(
            applyServerErrors(error, setError, ["name", "platform", "description", "website_url"]),
          );
        }
      })}
    >
      <label className="block text-xs font-medium">
        Project name
        <input {...register("name")} placeholder="e.g. customer-api" className="form-input mt-1.5" />
        <FieldError messages={errors.name?.message ? [errors.name.message] : undefined} />
      </label>
      <label className="block text-xs font-medium">
        Platform
        <select {...register("platform")} className="form-input mt-1.5">
          {platforms.map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
        <FieldError messages={errors.platform?.message ? [errors.platform.message] : undefined} />
      </label>
      <label className="block text-xs font-medium">
        Website <span className="text-muted-foreground">(optional)</span>
        <input {...register("website_url")} placeholder="https://example.com" className="form-input mt-1.5" />
        <FieldError messages={errors.website_url?.message ? [errors.website_url.message] : undefined} />
      </label>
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
        {onCancel && (
          <Button variant="secondary" onClick={onCancel}>
            Cancel
          </Button>
        )}
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? "Saving…" : submitLabel}
        </Button>
      </div>
    </form>
  );
}

/**
 * Shows ingestion keys returned by the backend. They are only ever in this
 * component's props (never cached, stored or logged) and are gone once the
 * dialog closes: the backend stores only a hash.
 */
export function SecretKeysDialog({
  title,
  keys,
  onClose,
}: {
  title: string;
  keys: { label: string; key: string }[];
  onClose: () => void;
}) {
  const [copied, setCopied] = useState<string | null>(null);
  const [copyFailed, setCopyFailed] = useState(false);
  return (
    // Not dismissible: a stray click or Escape would lose a key that can never
    // be shown again. Only the explicit button below closes it.
    <Modal
      title={title}
      description="Copy these keys now. For security they are shown only once and cannot be retrieved later."
      onClose={onClose}
      dismissible={false}
      wide
    >
      <div className="mt-4 space-y-3">
        {keys.map(({ label, key }) => (
          <div key={label}>
            <div className="text-xs font-medium capitalize text-muted-foreground">{label}</div>
            <div className="mt-1 flex gap-2">
              <code className="flex-1 select-all break-all rounded-md border border-border bg-background px-3 py-2.5 text-xs text-foreground">
                {key}
              </code>
              <Button
                variant="secondary"
                size="icon"
                aria-label={`Copy ${label} key`}
                onClick={async () => {
                  try {
                    // navigator.clipboard is missing outside secure contexts (plain HTTP).
                    if (!navigator.clipboard) throw new Error("Clipboard unavailable");
                    await navigator.clipboard.writeText(key);
                    setCopyFailed(false);
                    setCopied(label);
                    window.setTimeout(() => setCopied(null), 1800);
                  } catch {
                    setCopied(null);
                    setCopyFailed(true);
                  }
                }}
              >
                {copied === label ? <Check size={15} /> : <Copy size={15} />}
              </Button>
            </div>
          </div>
        ))}
      </div>
      {copyFailed && (
        <p role="alert" className="mt-3 text-xs text-rose-300">
          Couldn’t copy automatically. Select the key above and copy it manually.
        </p>
      )}
      <p className="mt-4 text-xs text-amber-200">
        Send events with the header <code className="font-mono">X-API-Key</code> to{" "}
        <code className="font-mono">POST /api/v1/ingest/events/</code>.
      </p>
      <div className="mt-6 flex justify-end">
        <Button onClick={onClose}>I’ve saved these keys</Button>
      </div>
    </Modal>
  );
}

type KeyAction = { kind: "rotate" | "revoke"; environment: Environment };

/** Create / rotate / revoke an environment's ingestion key (requires workspace.update). */
export function EnvironmentKeys({ project }: { project: Project }) {
  const w = useWorkspace().id;
  const { can } = useWorkspaceAccess();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [secret, setSecret] = useState<{ label: string; key: string } | null>(null);
  const [confirm, setConfirm] = useState<KeyAction | null>(null);
  const editable = can("workspace.update") && project.status === "active";
  const refresh = () => queryClient.invalidateQueries({ queryKey: qk.projects(w) });
  const create = useMutation({
    mutationFn: (env: Environment) => projectsApi.createApiKey(w, project.id, env.id),
    onSuccess: (result, env) => {
      setSecret({ label: env.name, key: result.key });
      void refresh();
    },
    onError: (error) => toast.error(describeError(error)),
  });
  if (!project.environments.length)
    return <p className="text-xs text-muted-foreground">This project has no environments.</p>;
  return (
    <>
      <div className="divide-y divide-border rounded-md border border-border">
        {project.environments.map((env) => (
          <div key={env.id} className="flex flex-wrap items-center gap-3 px-3 py-2.5">
            <KeyRound size={14} className="text-muted-foreground" />
            <span className="text-xs font-medium capitalize">{env.name}</span>
            <Status
              value={env.has_active_api_key ? "active" : "disabled"}
              label={env.has_active_api_key ? "key active" : "no key"}
            />
            <div className="ml-auto flex gap-1">
              {env.has_active_api_key ? (
                <>
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={!editable}
                    onClick={() => setConfirm({ kind: "rotate", environment: env })}
                  >
                    <RotateCw size={13} />
                    Rotate
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={!editable}
                    onClick={() => setConfirm({ kind: "revoke", environment: env })}
                  >
                    <Trash2 size={13} />
                    Revoke
                  </Button>
                </>
              ) : (
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={!editable || create.isPending}
                  onClick={() => create.mutate(env)}
                >
                  Create key
                </Button>
              )}
            </div>
          </div>
        ))}
      </div>
      {!editable && (
        <p className="mt-2 text-xs text-muted-foreground">
          {project.status !== "active"
            ? "Restore the project to manage its keys."
            : "Managing keys requires the “Update workspace” permission."}
        </p>
      )}
      {confirm && (
        <ConfirmDialog
          title={confirm.kind === "rotate" ? "Rotate API key?" : "Revoke API key?"}
          message={
            confirm.kind === "rotate"
              ? `The current ${confirm.environment.name} key stops working immediately and a new key is issued.`
              : `The ${confirm.environment.name} key stops working immediately. Applications using it can no longer send events.`
          }
          confirmLabel={confirm.kind === "rotate" ? "Rotate key" : "Revoke key"}
          onClose={() => setConfirm(null)}
          onConfirm={async () => {
            const env = confirm.environment;
            try {
              if (confirm.kind === "rotate") {
                const result = await projectsApi.rotateApiKey(w, project.id, env.id);
                setSecret({ label: env.name, key: result.key });
              } else {
                await projectsApi.revokeApiKey(w, project.id, env.id);
                toast.success(`Revoked the ${env.name} key.`);
              }
              await refresh();
            } catch (error) {
              toast.error(describeError(error));
              throw error;
            }
          }}
        />
      )}
      {secret && (
        <SecretKeysDialog title="New API key" keys={[secret]} onClose={() => setSecret(null)} />
      )}
    </>
  );
}
