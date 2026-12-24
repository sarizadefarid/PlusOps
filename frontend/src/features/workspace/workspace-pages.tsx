import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { useWorkspaces } from "@/app/providers/workspace-provider";
import { Button } from "@/components/ui/button";
import { FieldError, PageHeader } from "@/components/ui/data-states";
import { useToast } from "@/components/ui/toast";
import { applyServerErrors, slugify } from "@/lib/forms";
import { normalizeApiError } from "@/services/api/errors";
import { qk } from "@/services/api/query-keys";
import { workspacesApi } from "@/services/api/workspaces";
import type { Workspace } from "@/types";

const workspaceSchema = z.object({
  name: z.string().trim().min(1, "Enter a workspace name.").max(150),
  slug: z
    .string()
    .trim()
    .min(1, "Enter a URL slug.")
    .max(150)
    .regex(/^[-a-zA-Z0-9_]+$/, "Use letters, numbers, hyphens or underscores."),
  description: z.string().max(2000),
});
type WorkspaceForm = z.infer<typeof workspaceSchema>;

/** POST /v1/workspaces/ — the creator becomes the owner. */
function CreateWorkspaceForm({ onCreated }: { onCreated: (workspace: Workspace) => void }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [banner, setBanner] = useState("");
  const [slugTouched, setSlugTouched] = useState(false);
  const {
    register,
    handleSubmit,
    setValue,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<WorkspaceForm>({
    resolver: zodResolver(workspaceSchema),
    defaultValues: { name: "", slug: "", description: "" },
  });
  const create = useMutation({
    mutationFn: (values: WorkspaceForm) =>
      workspacesApi.create({
        name: values.name,
        slug: values.slug,
        description: values.description || undefined,
        timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
      }),
  });
  return (
    <form
      className="mt-5 space-y-4"
      onSubmit={handleSubmit(async (values) => {
        setBanner("");
        try {
          const workspace = await create.mutateAsync(values);
          await queryClient.invalidateQueries({ queryKey: qk.workspaces() });
          toast.success(`Created workspace ${workspace.name}.`);
          onCreated(workspace);
        } catch (error) {
          setBanner(applyServerErrors(error, setError, ["name", "slug", "description"]));
        }
      })}
    >
      <label className="block text-xs font-medium">
        Workspace name
        <input
          {...register("name", {
            onChange: (e) => {
              if (!slugTouched) setValue("slug", slugify(e.target.value));
            },
          })}
          placeholder="Acme Inc."
          className="form-input mt-1.5"
          autoFocus
        />
        <FieldError messages={errors.name?.message ? [errors.name.message] : undefined} />
      </label>
      <label className="block text-xs font-medium">
        URL slug
        <input
          {...register("slug", { onChange: () => setSlugTouched(true) })}
          placeholder="acme-inc"
          className="form-input mt-1.5 font-mono"
        />
        <FieldError messages={errors.slug?.message ? [errors.slug.message] : undefined} />
      </label>
      <label className="block text-xs font-medium">
        Description <span className="text-muted-foreground">(optional)</span>
        <textarea {...register("description")} rows={2} className="form-input mt-1.5" />
      </label>
      {banner && (
        <p role="alert" className="text-[11px] text-red-300">
          {banner}
        </p>
      )}
      <div className="flex justify-end">
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? "Creating…" : "Create workspace"}
        </Button>
      </div>
    </form>
  );
}

/**
 * POST /v1/workspaces/invitations/accept/. The invitation email contains a
 * token; the signed-in account's email must match the invited address.
 */
function AcceptInvitationPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { select } = useWorkspaces();
  const toast = useToast();
  const [token, setToken] = useState("");
  const [error, setError] = useState("");
  const accept = useMutation({ mutationFn: (value: string) => workspacesApi.acceptInvitation(value) });
  return (
    <div className="mx-auto max-w-lg">
      <PageHeader
        title="Accept an invitation"
        description="Paste the token from your invitation email to join the workspace."
      />
      <form
        className="mt-6 space-y-4 rounded-lg border border-border bg-surface p-5"
        onSubmit={async (e) => {
          e.preventDefault();
          setError("");
          const value = token.trim();
          if (!value) {
            setError("Enter the invitation token.");
            return;
          }
          try {
            await accept.mutateAsync(value);
            setToken("");
            // The membership response has no workspace id: reload the list and
            // select the workspace that was not there before.
            const before = new Set(
              (queryClient.getQueryData<{ results: Workspace[] }>(qk.workspaces())?.results ?? []).map(
                (w) => w.id,
              ),
            );
            await queryClient.invalidateQueries({ queryKey: qk.workspaces() });
            const after =
              queryClient.getQueryData<{ results: Workspace[] }>(qk.workspaces())?.results ?? [];
            const joined = after.find((w) => !before.has(w.id));
            if (joined) select(joined.id);
            toast.success(joined ? `You joined ${joined.name}.` : "Invitation accepted.");
            navigate("/dashboard");
          } catch (err) {
            const apiError = normalizeApiError(err);
            setError(
              Object.values(apiError.fieldErrors).flat().join(" ") || apiError.message,
            );
          }
        }}
      >
        <label className="block text-xs font-medium">
          Invitation token
          <input
            value={token}
            onChange={(e) => setToken(e.target.value)}
            autoComplete="off"
            spellCheck={false}
            className="form-input mt-1.5 font-mono"
          />
        </label>
        {error && (
          <p role="alert" className="text-[11px] text-red-300">
            {error}
          </p>
        )}
        <div className="flex items-center justify-between gap-2">
          <Link to="/dashboard" className="text-xs text-muted-foreground hover:text-foreground">
            Cancel
          </Link>
          <Button type="submit" disabled={accept.isPending}>
            <Check size={14} />
            {accept.isPending ? "Joining…" : "Join workspace"}
          </Button>
        </div>
      </form>
    </div>
  );
}

export { AcceptInvitationPage, CreateWorkspaceForm };
