import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Power, PowerOff } from "lucide-react";
import { useWorkspace, useWorkspaceAccess } from "@/app/providers/workspace-provider";
import { useProjectPages } from "@/hooks/use-projects";
import { EnvironmentKeys } from "@/features/projects/project-components";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Modal } from "@/components/ui/modal";
import {
  EmptyState,
  ErrorState,
  Pagination,
  Status,
  TableSkeleton,
  useOutOfRangePage,
} from "@/components/ui/data-states";
import { useToast } from "@/components/ui/toast";
import { formatDate } from "@/lib/format";
import { alertsApi } from "@/services/api/alerts";
import { describeError, normalizeApiError } from "@/services/api/errors";
import { keepWithinScope, qk } from "@/services/api/query-keys";
import type { NotificationChannel } from "@/types";

const PAGE_SIZE = 20;

/** Alert notification channels (requires notification_channel.manage, even to list). */
function NotificationSettings() {
  const w = useWorkspace().id;
  const { can } = useWorkspaceAccess();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [page, setPage] = useState(1);
  const [reactivating, setReactivating] = useState<string | null>(null);
  const [editing, setEditing] = useState<NotificationChannel | "new" | null>(null);
  const [deactivating, setDeactivating] = useState<NotificationChannel | null>(null);
  const key = [...qk.channels(w), { page }];
  const channels = useQuery({
    queryKey: key,
    queryFn: () => alertsApi.channels(w, { page, page_size: PAGE_SIZE }),
    placeholderData: keepWithinScope(key, 3),
  });
  useOutOfRangePage(channels.error, page, setPage);
  const invalidate = () => queryClient.invalidateQueries({ queryKey: qk.channels(w) });
  const canManage = can("notification_channel.manage");

  return (
    <div className="mt-5">
      <div className="flex justify-end">
        <Button size="sm" disabled={!canManage || channels.isError} onClick={() => setEditing("new")}>
          <Plus size={14} />
          Add channel
        </Button>
      </div>
      <div className="mt-3 overflow-hidden rounded-md border border-border">
        <div className="overflow-x-auto">
          {channels.isPending ? (
            <TableSkeleton rows={3} />
          ) : channels.isError ? (
            <ErrorState error={channels.error} onRetry={() => void channels.refetch()} compact />
          ) : !channels.data.results.length ? (
            <EmptyState
              title="No channels yet"
              description="Add an email address or webhook, then attach it to alert rules."
            />
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Channel</th>
                  <th>Type</th>
                  <th>Destination</th>
                  <th>Status</th>
                  <th>Created</th>
                  <th><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {channels.data.results.map((channel) => (
                  <tr key={channel.id}>
                    <td className="text-foreground">{channel.name}</td>
                    <td className="capitalize">{channel.channel_type}</td>
                    <td>
                      {channel.channel_type === "email"
                        ? channel.email
                        : channel.webhook_configured
                          ? "Webhook URL configured"
                          : "No URL"}
                    </td>
                    <td>
                      <Status value={channel.active ? "active" : "disabled"} label={channel.active ? "active" : "inactive"} />
                    </td>
                    <td>{formatDate(channel.created_at)}</td>
                    <td>
                      <div className="flex justify-end gap-2">
                        <button
                          aria-label={`Edit ${channel.name}`}
                          title="Edit"
                          disabled={!canManage}
                          onClick={() => setEditing(channel)}
                          className="text-muted-foreground hover:text-foreground disabled:opacity-40"
                        >
                          <Pencil size={14} />
                        </button>
                        {channel.active ? (
                          <button
                            aria-label={`Deactivate ${channel.name}`}
                            title="Deactivate"
                            disabled={!canManage}
                            onClick={() => setDeactivating(channel)}
                            className="text-muted-foreground hover:text-rose-300 disabled:opacity-40"
                          >
                            <PowerOff size={14} />
                          </button>
                        ) : (
                          <button
                            aria-label={`Reactivate ${channel.name}`}
                            title="Reactivate"
                            disabled={!canManage || reactivating === channel.id}
                            onClick={async () => {
                              setReactivating(channel.id);
                              try {
                                await alertsApi.updateChannel(w, channel.id, { active: true });
                                toast.success(`${channel.name} reactivated.`);
                                await invalidate();
                              } catch (error) {
                                toast.error(describeError(error));
                              } finally {
                                setReactivating(null);
                              }
                            }}
                            className="text-muted-foreground hover:text-foreground disabled:opacity-40"
                          >
                            <Power size={14} />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        {channels.isSuccess && channels.data.count > PAGE_SIZE && (
          <Pagination page={page} pageSize={PAGE_SIZE} count={channels.data.count} onChange={setPage} busy={channels.isPlaceholderData} />
        )}
      </div>
      {editing && (
        <ChannelForm
          channel={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={(message) => {
            setEditing(null);
            toast.success(message);
            void invalidate();
          }}
        />
      )}
      {deactivating && (
        <ConfirmDialog
          title={`Deactivate ${deactivating.name}?`}
          message="It stops receiving alert notifications. Its delivery history is kept and you can reactivate it later."
          confirmLabel="Deactivate"
          onClose={() => setDeactivating(null)}
          onConfirm={async () => {
            try {
              await alertsApi.disableChannel(w, deactivating.id);
              toast.success(`${deactivating.name} deactivated.`);
              await invalidate();
            } catch (error) {
              toast.error(describeError(error));
              throw error;
            }
          }}
        />
      )}
    </div>
  );
}

function ChannelForm({
  channel,
  onClose,
  onSaved,
}: {
  channel: NotificationChannel | null;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const w = useWorkspace().id;
  const [name, setName] = useState(channel?.name ?? "");
  const [type, setType] = useState<"email" | "webhook">(channel?.channel_type ?? "email");
  const [email, setEmail] = useState(channel?.email ?? "");
  // Write-only: never prefilled, the backend does not return the URL.
  const [webhookUrl, setWebhookUrl] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  return (
    <Modal title={channel ? `Edit ${channel.name}` : "Add notification channel"} onClose={onClose}>
      <form
        className="mt-5 space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          const next: Record<string, string> = {};
          if (!name.trim()) next.name = "Enter a name.";
          if (type === "email" && !/^\S+@\S+\.\S+$/.test(email.trim())) next.email = "Enter a valid email address.";
          if (type === "webhook" && (!channel || webhookUrl) && !/^https:\/\/\S+$/i.test(webhookUrl.trim()))
            next.webhook_url = "Enter an https:// URL.";
          setErrors(next);
          if (Object.keys(next).length) return;
          setBusy(true);
          try {
            if (channel) {
              await alertsApi.updateChannel(w, channel.id, {
                name: name.trim(),
                ...(type === "email" ? { email: email.trim() } : webhookUrl ? { webhook_url: webhookUrl.trim() } : {}),
              });
              onSaved("Channel updated.");
            } else {
              await alertsApi.createChannel(w, {
                name: name.trim(),
                channel_type: type,
                ...(type === "email" ? { email: email.trim() } : { webhook_url: webhookUrl.trim() }),
              });
              onSaved(`Channel ${name.trim()} added.`);
            }
          } catch (error) {
            const apiError = normalizeApiError(error);
            const fieldMessages = Object.fromEntries(
              Object.entries(apiError.fieldErrors).map(([k, v]) => [k, v.join(" ")]),
            );
            setErrors(
              Object.keys(fieldMessages).length ? fieldMessages : { form: apiError.message },
            );
          } finally {
            setBusy(false);
          }
        }}
      >
        <label className="block text-xs font-medium">
          Name
          <input value={name} maxLength={120} onChange={(e) => setName(e.target.value)} className="form-input mt-1.5" autoFocus />
          {errors.name && <p className="mt-1 text-xs text-red-300">{errors.name}</p>}
        </label>
        <label className="block text-xs font-medium">
          Type
          <select
            value={type}
            disabled={!!channel}
            onChange={(e) => setType(e.target.value as "email" | "webhook")}
            className="form-input mt-1.5"
          >
            <option value="email">Email</option>
            <option value="webhook">Webhook</option>
          </select>
          {errors.channel_type && <p className="mt-1 text-xs text-red-300">{errors.channel_type}</p>}
        </label>
        {type === "email" ? (
          <label className="block text-xs font-medium">
            Email address
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} className="form-input mt-1.5" />
            {errors.email && <p className="mt-1 text-xs text-red-300">{errors.email}</p>}
          </label>
        ) : (
          <label className="block text-xs font-medium">
            Webhook URL
            <input
              type="url"
              value={webhookUrl}
              onChange={(e) => setWebhookUrl(e.target.value)}
              placeholder={channel?.webhook_configured ? "Leave empty to keep the current URL" : "https://hooks.example.com/…"}
              autoComplete="off"
              className="form-input mt-1.5"
            />
            {errors.webhook_url && <p className="mt-1 text-xs text-red-300">{errors.webhook_url}</p>}
          </label>
        )}
        {errors.form && (
          <p role="alert" className="text-xs text-red-300">
            {errors.form}
          </p>
        )}
        {Object.entries(errors)
          .filter(([k]) => !["name", "email", "webhook_url", "channel_type", "form"].includes(k))
          .map(([k, v]) => (
            <p key={k} role="alert" className="text-xs text-red-300">
              {k.replace(/_/g, " ")}: {v}
            </p>
          ))}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" disabled={busy}>
            {busy ? "Saving…" : channel ? "Save" : "Add channel"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

/**
 * Every project's environment keys in one place, loaded page by page; the same
 * controls live on each project page.
 */
function ApiKeySettings() {
  const pages = useProjectPages();
  if (pages.isPending) return <TableSkeleton rows={3} />;
  if (pages.isError)
    return <ErrorState error={pages.error} onRetry={() => void pages.refetch()} compact />;
  const projects = pages.data.pages.flatMap((page) => page.results);
  if (!projects.length)
    return (
      <EmptyState
        title="No projects yet"
        description="Each project environment gets its own ingestion key."
        action={<Link to="/projects" className="text-xs text-primary">Go to projects →</Link>}
      />
    );
  return (
    <div className="mt-5 space-y-6">
      {projects.map((project) => (
        <div key={project.id}>
          <Link to={`/projects/${project.id}`} className="text-xs font-semibold hover:text-primary">
            {project.name}
          </Link>
          <div className="mt-2">
            <EnvironmentKeys project={project} />
          </div>
        </div>
      ))}
      {pages.hasNextPage && (
        <button
          type="button"
          disabled={pages.isFetchingNextPage}
          onClick={() => void pages.fetchNextPage()}
          className="text-xs text-primary disabled:opacity-60"
        >
          {pages.isFetchingNextPage
            ? "Loading…"
            : `Load more projects (${projects.length} of ${pages.data.pages[0]?.count ?? 0})`}
        </button>
      )}
    </div>
  );
}

export { ApiKeySettings, NotificationSettings };
