import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

// Open dialogs, innermost last. Escape and focus trapping apply to the top one
// only, so a confirmation over a form closes alone and the form stays open.
const stack: symbol[] = [];

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

/** The app's existing dialog look: dimmed overlay, centered surface card. */
function Modal({
  title,
  description,
  onClose,
  children,
  wide = false,
  dismissible = true,
}: {
  title: string;
  description?: ReactNode;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
  /**
   * False for dialogs whose content cannot be shown again (e.g. one-time
   * secrets): Escape and clicks on the backdrop do not close them, only an
   * explicit button inside the dialog does.
   */
  dismissible?: boolean;
}) {
  const panel = useRef<HTMLDivElement>(null);
  const titleId = useId();
  const descriptionId = useId();
  // Captured during the first render, before children (autoFocus) take focus.
  const [opener] = useState(() =>
    typeof document === "undefined" ? null : (document.activeElement as HTMLElement | null),
  );
  const latestClose = useRef(onClose);
  latestClose.current = onClose;
  const latestDismissible = useRef(dismissible);
  latestDismissible.current = dismissible;

  useEffect(() => {
    const id = Symbol("modal");
    stack.push(id);
    const isTop = () => stack[stack.length - 1] === id;
    // Focus moves into the dialog (first autofocus field, else the panel) and
    // back to whatever had it when the dialog closes.
    const node = panel.current;
    if (node && !node.contains(document.activeElement)) {
      node.focus();
    }
    const onKey = (event: KeyboardEvent) => {
      if (!isTop()) return;
      if (event.key === "Escape") {
        if (latestDismissible.current) latestClose.current();
        return;
      }
      if (event.key !== "Tab" || !panel.current) return;
      const items = Array.from(panel.current.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(
        (el) => el.offsetParent !== null || el === document.activeElement,
      );
      if (!items.length) {
        event.preventDefault();
        panel.current.focus();
        return;
      }
      const first = items[0];
      const last = items[items.length - 1];
      const active = document.activeElement;
      if (event.shiftKey && (active === first || active === panel.current)) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && active === last) {
        event.preventDefault();
        first.focus();
      } else if (!panel.current.contains(active)) {
        event.preventDefault();
        first.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      const index = stack.indexOf(id);
      if (index !== -1) stack.splice(index, 1);
      if (opener && document.contains(opener)) opener.focus();
    };
    // Mount/unmount only: the latest onClose and dismissible are read through refs.
  }, []);

  return (
    <div
      className="fixed inset-0 z-50 grid place-items-center overflow-y-auto overscroll-contain bg-black/65 p-3 sm:p-4"
      onMouseDown={(e) => {
        if (dismissible && e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={description ? descriptionId : undefined}
        tabIndex={-1}
        className={cn(
          "w-full min-w-0 rounded-lg border border-border bg-surface p-4 shadow-2xl outline-none sm:p-5",
          wide ? "max-w-2xl" : "max-w-md",
        )}
      >
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <h2 id={titleId} className="text-base font-semibold">
              {title}
            </h2>
            {description && (
              <p id={descriptionId} className="mt-1 text-xs text-muted-foreground">
                {description}
              </p>
            )}
          </div>
          {dismissible && (
            <button
              type="button"
              onClick={onClose}
              aria-label="Close"
              className="grid size-7 shrink-0 place-items-center rounded text-muted-foreground hover:bg-surface-hover hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              ×
            </button>
          )}
        </div>
        {children}
      </div>
    </div>
  );
}

/** Confirmation for destructive or irreversible actions. */
function ConfirmDialog({
  title,
  message,
  confirmLabel,
  onConfirm,
  onClose,
  requireText,
}: {
  title: string;
  message: ReactNode;
  confirmLabel: string;
  onConfirm: () => Promise<unknown>;
  onClose: () => void;
  /** When set, the user must type this text to enable the action. */
  requireText?: string;
}) {
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const blocked = requireText !== undefined && typed !== requireText;
  return (
    <Modal title={title} onClose={busy ? () => undefined : onClose}>
      <div className="mt-3 text-xs leading-5 text-muted-foreground">{message}</div>
      {requireText !== undefined && (
        <label className="mt-4 block text-xs font-medium">
          Type <span className="font-mono text-foreground">{requireText}</span> to confirm
          <input
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            className="form-input mt-1.5"
            autoFocus
          />
        </label>
      )}
      <div className="mt-6 flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose} disabled={busy}>
          Cancel
        </Button>
        <Button
          className="bg-rose-400 text-black hover:bg-rose-300"
          disabled={busy || blocked}
          onClick={async () => {
            setBusy(true);
            try {
              await onConfirm();
              onClose();
            } catch {
              // The caller reports the error; keep the dialog open to retry.
            } finally {
              setBusy(false);
            }
          }}
        >
          {busy ? "Working…" : confirmLabel}
        </Button>
      </div>
    </Modal>
  );
}

export { ConfirmDialog, Modal };
