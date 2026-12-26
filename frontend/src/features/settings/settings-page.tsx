import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { useAuth } from "@/app/providers/auth-provider";
import {
  useWorkspaces,
  useWorkspaceAccess,
} from "@/app/providers/workspace-provider";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/modal";
import { FieldError, Skeleton } from "@/components/ui/data-states";
import { useToast } from "@/components/ui/toast";
import { applyServerErrors } from "@/lib/forms";
import { cn } from "@/lib/utils";
import { describeError, normalizeApiError } from "@/services/api/errors";
import { qk } from "@/services/api/query-keys";
import { workspacesApi } from "@/services/api/workspaces";
import type { Workspace } from "@/types";

const MembersSettings = lazy(() => import("./members-settings").then((m) => ({ default: m.MembersSettings })));
const RolesSettings = lazy(() => import("./roles-settings").then((m) => ({ default: m.RolesSettings })));
const AuditLogSettings = lazy(() => import("./roles-settings").then((m) => ({ default: m.AuditLogSettings })));
const NotificationSettings = lazy(() =>
  import("./notification-settings").then((m) => ({ default: m.NotificationSettings })),
);
const ApiKeySettings = lazy(() => import("./notification-settings").then((m) => ({ default: m.ApiKeySettings })));

const sections = [
  { key: "workspace", label: "General", description: "Workspace details and lifecycle." },
  { key: "members", label: "Members", description: "People in this workspace and pending invitations." },
  { key: "roles", label: "Roles", description: "Built-in and custom roles and their permissions." },
  { key: "audit-log", label: "Audit log", description: "Who changed what in this workspace." },
  { key: "account", label: "Account", description: "Your personal profile details." },
  { key: "notifications", label: "Notifications", description: "Channels that receive alert notifications." },
  { key: "api-keys", label: "API keys", description: "Ingestion keys for each project environment." },
] as const;

function SettingsPage() {
  const { section = "workspace" } = useParams();
  const { workspace } = useWorkspaces();
  const navRef = useRef<HTMLElement>(null);
  // Keep the active section visible in the sideways-scrolling mobile tab row
  // (scrolls the row only, never the page).
  useEffect(() => {
    const nav = navRef.current;
    const active = nav?.querySelector<HTMLElement>('[aria-current="page"]');
    if (nav && active && nav.scrollWidth > nav.clientWidth)
      nav.scrollLeft = active.offsetLeft - nav.offsetLeft - 16;
  }, [section]);
  const current = sections.find((s) => s.key === section);
  if (!current) return <Navigate to="/settings" replace />;
  // Without a workspace only the account section is usable.
  if (!workspace && section !== "account") return <Navigate to="/dashboard" replace />;
  return (
    <div>
      <h1 className="text-[25px] font-semibold tracking-tight">Settings</h1>
      <p className="mt-1 text-[13px] text-muted-foreground">
        Manage your workspace and personal preferences.
      </p>
      <div className="mt-6 grid gap-6 md:grid-cols-[190px_1fr]">
        {/* On small screens the sections scroll sideways; the fade hints at more. */}
        <nav
          ref={navRef}
          aria-label="Settings sections"
          className="flex gap-1 overflow-x-auto [mask-image:linear-gradient(to_right,black_85%,transparent)] md:flex-col md:[mask-image:none]"
        >
          {sections
            .filter((s) => workspace || s.key === "account")
            .map(({ key, label }) => (
              <Link
                key={key}
                to={key === "workspace" ? "/settings" : `/settings/${key}`}
                aria-current={section === key ? "page" : undefined}
                className={cn(
                  "whitespace-nowrap rounded-md px-3 py-2 text-xs",
                  section === key
                    ? "bg-sidebar-active text-foreground"
                    : "text-muted-foreground hover:bg-surface-hover",
                )}
              >
                {label}
              </Link>
            ))}
        </nav>
        <section className="min-w-0 rounded-lg border border-border bg-surface p-5">
          <h2 className="text-sm font-medium">{current.label}</h2>
          <p className="mt-1 text-xs text-muted-foreground">{current.description}</p>
          <Suspense fallback={<Skeleton className="mt-5 h-40 w-full" />}>
            {section === "account" ? (
              <>
                <AccountSettings />
                <ChangePasswordForm />
              </>
            ) : section === "members" ? (
              <MembersSettings />
            ) : section === "roles" ? (
              <RolesSettings />
            ) : section === "audit-log" ? (
              <AuditLogSettings />
            ) : section === "notifications" ? (
              <NotificationSettings />
            ) : section === "api-keys" ? (
              <ApiKeySettings />
            ) : (
              <GeneralSettings workspace={workspace!} />
            )}
          </Suspense>
        </section>
      </div>
    </div>
  );
}

const generalSchema = z.object({
  name: z.string().trim().min(1, "Enter a workspace name.").max(150),
  slug: z
    .string()
    .trim()
    .min(1, "Enter a URL slug.")
    .max(150)
    .regex(/^[-a-zA-Z0-9_]+$/, "Use letters, numbers, hyphens or underscores."),
  description: z.string(),
  website: z
    .string()
    .trim()
    .refine((v) => v === "" || /^https?:\/\/\S+$/i.test(v), "Enter a valid http(s) URL."),
  timezone: z.string().trim().min(1).max(64),
});
type GeneralForm = z.infer<typeof generalSchema>;
type Lifecycle = "archive" | "suspend" | "activate" | "leave" | "delete";

function GeneralSettings({ workspace }: { workspace: Workspace }) {
  const { can, membership, isLoading: accessLoading } = useWorkspaceAccess();
  const queryClient = useQueryClient();
  const toast = useToast();
  const navigate = useNavigate();
  const [banner, setBanner] = useState("");
  const [saved, setSaved] = useState(false);
  const [pending, setPending] = useState<Lifecycle | null>(null);
  const editable = can("workspace.update");
  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors, isSubmitting, isDirty },
  } = useForm<GeneralForm>({
    resolver: zodResolver(generalSchema),
    defaultValues: {
      name: workspace.name,
      slug: workspace.slug,
      description: workspace.description,
      website: workspace.website,
      timezone: workspace.timezone,
    },
  });
  const err = (key: keyof GeneralForm) => (errors[key]?.message ? [String(errors[key]?.message)] : undefined);
  const reloadWorkspaces = () => queryClient.invalidateQueries({ queryKey: qk.workspaces() });

  const lifecycle: Record<Lifecycle, { title: string; message: string; label: string; typed?: boolean; run: () => Promise<unknown>; done: string }> = {
    archive: {
      title: `Archive ${workspace.name}?`,
      message:
        "Archived workspaces are hidden and read-only for everyone. Owners and members who can update the workspace can restore it from the Archived section of the workspace menu.",
      label: "Archive workspace",
      typed: true,
      run: () => workspacesApi.archive(workspace.id),
      done: `${workspace.name} archived.`,
    },
    suspend: {
      title: `Suspend ${workspace.name}?`,
      message: "All write operations are blocked for every member until the workspace is reactivated.",
      label: "Suspend",
      run: () => workspacesApi.suspend(workspace.id),
      done: `${workspace.name} suspended.`,
    },
    activate: {
      title: `Reactivate ${workspace.name}?`,
      message: "Members can make changes again.",
      label: "Reactivate",
      run: () => workspacesApi.activate(workspace.id),
      done: `${workspace.name} reactivated.`,
    },
    leave: {
      title: `Leave ${workspace.name}?`,
      message: "You lose access immediately. You need a new invitation to rejoin.",
      label: "Leave workspace",
      run: () => workspacesApi.leave(workspace.id),
      done: `You left ${workspace.name}.`,
    },
    delete: {
      title: `Delete ${workspace.name}?`,
      message:
        "The workspace is soft-deleted and disappears for every member. It cannot be restored from the app.",
      label: "Delete workspace",
      typed: true,
      run: () => workspacesApi.remove(workspace.id),
      done: `${workspace.name} deleted.`,
    },
  };

  return (
    <>
      <form
        onSubmit={handleSubmit(async (values) => {
          setBanner("");
          try {
            const updated = await workspacesApi.update(workspace.id, values);
            reset({
              name: updated.name,
              slug: updated.slug,
              description: updated.description,
              website: updated.website,
              timezone: updated.timezone,
            });
            await reloadWorkspaces();
            setSaved(true);
            window.setTimeout(() => setSaved(false), 2500);
          } catch (error) {
            setBanner(applyServerErrors(error, setError, ["name", "slug", "description", "website", "timezone"]));
          }
        })}
        className="mt-5 max-w-lg space-y-4"
      >
        <fieldset disabled={!editable} className="space-y-4">
          <label className="block text-xs font-medium">
            Workspace name
            <input {...register("name")} className="form-input mt-1.5" />
            <FieldError messages={err("name")} />
          </label>
          <label className="block text-xs font-medium">
            Workspace slug
            <input {...register("slug")} className="form-input mt-1.5 font-mono" />
            <FieldError messages={err("slug")} />
          </label>
          <label className="block text-xs font-medium">
            Website
            <input {...register("website")} placeholder="https://example.com" className="form-input mt-1.5" />
            <FieldError messages={err("website")} />
          </label>
          <label className="block text-xs font-medium">
            Time zone
            <input {...register("timezone")} placeholder="UTC" className="form-input mt-1.5" />
            <FieldError messages={err("timezone")} />
          </label>
          <label className="block text-xs font-medium">
            Description
            <textarea {...register("description")} rows={3} className="form-input mt-1.5" />
          </label>
        </fieldset>
        {banner && (
          <p role="alert" className="text-xs text-red-300">
            {banner}
          </p>
        )}
        {!editable && !accessLoading && (
          <p className="text-xs text-muted-foreground">
            {workspace.status === "suspended"
              ? "The workspace is suspended, so its details are read-only."
              : "Your role can view these details but not change them."}
          </p>
        )}
        <div className="flex gap-2 pt-2">
          <Button type="submit" size="sm" disabled={!editable || !isDirty || isSubmitting}>
            {isSubmitting ? "Saving…" : "Save changes"}
          </Button>
          {saved && (
            <span className="flex items-center gap-1 text-xs text-emerald-300">
              <Check size={13} />
              Saved
            </span>
          )}
        </div>
      </form>

      <div className="mt-8 max-w-lg rounded-md border border-rose-500/20 p-4">
        <h3 className="text-xs font-medium text-rose-200">Danger zone</h3>
        <div className="mt-3 flex flex-wrap gap-2">
          {workspace.status === "active" ? (
            <Button variant="secondary" size="sm" disabled={!can("workspace.suspend")} onClick={() => setPending("suspend")}>
              Suspend
            </Button>
          ) : (
            <Button variant="secondary" size="sm" disabled={!can("workspace.suspend")} onClick={() => setPending("activate")}>
              Reactivate
            </Button>
          )}
          <Button
            variant="secondary"
            size="sm"
            disabled={!can("workspace.archive") || workspace.status !== "active"}
            onClick={() => setPending("archive")}
          >
            Archive
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={membership?.is_owner ?? false}
            title={membership?.is_owner ? "Transfer ownership before leaving" : undefined}
            onClick={() => setPending("leave")}
          >
            Leave workspace
          </Button>
          <Button variant="secondary" size="sm" disabled={!can("workspace.archive")} onClick={() => setPending("delete")}>
            Delete
          </Button>
        </div>
        {membership?.is_owner && (
          <p className="mt-2 text-xs text-muted-foreground">
            As the owner you can’t leave; transfer ownership in Members first.
          </p>
        )}
      </div>

      {pending && (
        <ConfirmDialog
          title={lifecycle[pending].title}
          message={lifecycle[pending].message}
          confirmLabel={lifecycle[pending].label}
          requireText={lifecycle[pending].typed ? workspace.slug : undefined}
          onClose={() => setPending(null)}
          onConfirm={async () => {
            const action = lifecycle[pending];
            try {
              await action.run();
              toast.success(action.done);
              await reloadWorkspaces();
              if (pending === "archive" || pending === "leave" || pending === "delete") navigate("/dashboard");
            } catch (error) {
              toast.error(describeError(error));
              throw error;
            }
          }}
        />
      )}
    </>
  );
}

/** Profile from /api/accounts/me/. Email is read-only on the backend. */
function AccountSettings() {
  const { user, updateProfile } = useAuth();
  const [firstName, setFirstName] = useState(user?.firstName ?? "");
  const [lastName, setLastName] = useState(user?.lastName ?? "");
  const [status, setStatus] = useState<"idle" | "saving" | "saved">("idle");
  const [error, setError] = useState<string | null>(null);
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        setStatus("saving");
        setError(null);
        try {
          const next = await updateProfile({
            firstName: firstName.trim(),
            lastName: lastName.trim(),
          });
          setFirstName(next.firstName);
          setLastName(next.lastName);
          setStatus("saved");
          window.setTimeout(() => setStatus("idle"), 2500);
        } catch (err) {
          const apiError = normalizeApiError(err);
          setError(Object.values(apiError.fieldErrors).flat().join(" ") || apiError.message);
          setStatus("idle");
        }
      }}
      className="mt-5 max-w-lg space-y-4"
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block text-xs font-medium">
          First name
          <input
            autoComplete="given-name"
            maxLength={150}
            value={firstName}
            onChange={(e) => setFirstName(e.target.value)}
            className="form-input mt-1.5"
          />
        </label>
        <label className="block text-xs font-medium">
          Last name
          <input
            autoComplete="family-name"
            maxLength={150}
            value={lastName}
            onChange={(e) => setLastName(e.target.value)}
            className="form-input mt-1.5"
          />
        </label>
      </div>
      <label className="block text-xs font-medium">
        Email address
        <input readOnly value={user?.email ?? ""} className="form-input mt-1.5" />
      </label>
      {error && (
        <p role="alert" className="text-xs text-red-300">
          {error}
        </p>
      )}
      <div className="flex gap-2 pt-2">
        <Button type="submit" size="sm" disabled={status === "saving"}>
          {status === "saving" ? "Saving…" : "Save changes"}
        </Button>
        {status === "saved" && (
          <span className="flex items-center gap-1 text-xs text-emerald-300">
            <Check size={13} />
            Saved
          </span>
        )}
      </div>
    </form>
  );
}

const passwordSchema = z
  .object({
    current: z.string().min(1, "Enter your current password."),
    next: z.string().min(8, "Use at least 8 characters."),
    confirm: z.string(),
  })
  .refine((v) => v.next === v.confirm, { path: ["confirm"], message: "The passwords don’t match." })
  .refine((v) => !v.current || v.next !== v.current, {
    path: ["next"],
    message: "Choose a password different from the current one.",
  });
type PasswordForm = z.infer<typeof passwordSchema>;

/**
 * POST /accounts/change-password/. The backend signs the user out everywhere
 * afterwards, so on success the app returns to sign-in with a notice.
 */
function ChangePasswordForm() {
  const { changePassword } = useAuth();
  const [serverError, setServerError] = useState("");
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<PasswordForm>({ resolver: zodResolver(passwordSchema) });
  const onSubmit = handleSubmit(async (values) => {
    setServerError("");
    try {
      await changePassword(values.current, values.next);
    } catch (error) {
      const apiError = normalizeApiError(error);
      const current = apiError.fieldErrors.current_password;
      const next = apiError.fieldErrors.new_password;
      if (current) setError("current", { message: current.join(" ") });
      if (next) setError("next", { message: next.join(" ") });
      if (!current && !next) setServerError(describeError(error));
    }
  });
  return (
    <form onSubmit={onSubmit} className="mt-8 max-w-md space-y-4 border-t border-border pt-6" noValidate>
      <div>
        <h3 className="text-sm font-medium">Change password</h3>
        <p className="mt-1 text-xs text-muted-foreground">
          You’ll be signed out on every device and sign in again with the new password.
        </p>
      </div>
      <div>
        <label className="block text-xs font-medium">
          Current password
          <input
            type="password"
            autoComplete="current-password"
            aria-invalid={errors.current ? true : undefined}
            {...register("current")}
            className="form-input mt-1.5"
          />
        </label>
        <FieldError messages={errors.current?.message ? [errors.current.message] : undefined} />
      </div>
      <div>
        <label className="block text-xs font-medium">
          New password
          <input
            type="password"
            autoComplete="new-password"
            aria-invalid={errors.next ? true : undefined}
            {...register("next")}
            className="form-input mt-1.5"
          />
        </label>
        <FieldError messages={errors.next?.message ? [errors.next.message] : undefined} />
      </div>
      <div>
        <label className="block text-xs font-medium">
          Confirm new password
          <input
            type="password"
            autoComplete="new-password"
            aria-invalid={errors.confirm ? true : undefined}
            {...register("confirm")}
            className="form-input mt-1.5"
          />
        </label>
        <FieldError messages={errors.confirm?.message ? [errors.confirm.message] : undefined} />
      </div>
      {serverError && (
        <p role="alert" className="text-xs text-red-300">
          {serverError}
        </p>
      )}
      <Button type="submit" size="sm" disabled={isSubmitting}>
        {isSubmitting ? "Changing…" : "Change password"}
      </Button>
    </form>
  );
}

export { SettingsPage };
