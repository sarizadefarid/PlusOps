import { useEffect, useRef, useState, type ReactNode } from "react";
import { Check, ChevronDown, Search } from "lucide-react";
import { useDebouncedValue } from "@/components/ui/data-states";
import { useProjectName, useProjectPages } from "@/hooks/use-projects";
import { cn } from "@/lib/utils";

/**
 * Project filter/picker backed by the server: the search box queries the
 * projects endpoint (debounced) and further pages load on demand, so every
 * project is reachable however many the workspace has. The selected project's
 * name is resolved by id even when it is not on a loaded page.
 */
function ProjectPicker({
  value,
  onChange,
  label = "Project",
  allLabel = "All projects",
  allowAll = true,
  includeArchived = false,
  disabled,
}: {
  /** Selected project id; "" means all projects. */
  value: string;
  onChange: (projectId: string) => void;
  label?: string;
  allLabel?: string;
  /** Offer the "all projects" entry (value ""). */
  allowAll?: boolean;
  includeArchived?: boolean;
  disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const search = useDebouncedValue(text, 300);
  const pages = useProjectPages({ search, includeArchived, enabled: open });
  const selectedName = useProjectName(value || null);
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function onPointer(event: MouseEvent) {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const choose = (projectId: string) => {
    setOpen(false);
    setText("");
    if (projectId !== value) onChange(projectId);
  };
  const projects = pages.data?.pages.flatMap((page) => page.results) ?? [];
  const total = pages.data?.pages[0]?.count ?? 0;

  return (
    <div ref={root} className="relative">
      <button
        type="button"
        disabled={disabled}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={label || "Project"}
        onClick={() => setOpen((o) => !o)}
        className="flex h-9 items-center gap-1 rounded-md border border-border bg-surface px-2.5 text-[11px] text-muted-foreground disabled:opacity-50"
      >
        {label}
        <span className="max-w-[180px] truncate text-foreground">
          {value ? selectedName : allLabel}
        </span>
        <ChevronDown size={12} />
      </button>
      {open && (
        <div className="absolute left-0 z-40 mt-1 w-72 rounded-md border border-border bg-surface p-1 shadow-2xl">
          <label className="flex items-center gap-2 border-b border-border px-2 pb-2 pt-1">
            <Search size={13} className="text-muted-foreground" />
            <input
              autoFocus
              value={text}
              maxLength={150}
              onChange={(e) => setText(e.target.value)}
              // Inside a form, Enter must not submit it.
              onKeyDown={(e) => {
                if (e.key === "Enter") e.preventDefault();
              }}
              placeholder="Search projects…"
              aria-label="Search projects"
              className="min-w-0 flex-1 bg-transparent text-xs outline-none placeholder:text-muted-foreground"
            />
          </label>
          <div role="listbox" aria-label={label || "Project"} className="mt-1 max-h-64 overflow-y-auto">
            {allowAll && !search.trim() && (
              <Item selected={!value} onClick={() => choose("")}>
                {allLabel}
              </Item>
            )}
            {pages.isPending ? (
              <div className="px-2 py-2 text-[11px] text-muted-foreground">Loading projects…</div>
            ) : pages.isError ? (
              <div className="px-2 py-2 text-[11px] text-rose-300">
                Couldn’t load projects.{" "}
                <button className="underline" onClick={() => void pages.refetch()}>
                  Retry
                </button>
              </div>
            ) : !projects.length ? (
              <div className="px-2 py-2 text-[11px] text-muted-foreground">
                {search.trim() ? "No projects match." : "No projects yet."}
              </div>
            ) : (
              projects.map((project) => (
                <Item key={project.id} selected={project.id === value} onClick={() => choose(project.id)}>
                  <span className="truncate">{project.name}</span>
                  <span className="ml-1 shrink-0 text-[10px] text-muted-foreground">
                    {project.status === "archived" ? "archived" : project.platform}
                  </span>
                </Item>
              ))
            )}
            {pages.hasNextPage && (
              <button
                type="button"
                disabled={pages.isFetchingNextPage}
                onClick={() => void pages.fetchNextPage()}
                className="w-full rounded px-2 py-2 text-left text-[11px] text-primary hover:bg-surface-hover disabled:opacity-60"
              >
                {pages.isFetchingNextPage
                  ? "Loading…"
                  : `Load more (${projects.length} of ${total})`}
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function Item({
  selected,
  onClick,
  children,
}: {
  selected: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      role="option"
      aria-selected={selected}
      onClick={onClick}
      className={cn(
        "flex w-full items-center gap-2 rounded px-2 py-2 text-left text-xs text-muted-foreground hover:bg-surface-hover hover:text-foreground",
        selected && "text-foreground",
      )}
    >
      {children}
      {selected && <Check size={13} className="ml-auto shrink-0 text-primary" />}
    </button>
  );
}

export { ProjectPicker };

/** A project's name resolved by id (see useProjectName), for table cells and captions. */
function ProjectName({ projectId }: { projectId: string }) {
  return <>{useProjectName(projectId)}</>;
}

export { ProjectName };
