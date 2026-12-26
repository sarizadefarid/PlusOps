import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Bell,
  Check,
  ChevronDown,
  Command,
  FolderKanban,
  Layers3,
  LifeBuoy,
  LogOut,
  Menu,
  Plus,
  Search,
  Settings2,
  X,
  Zap,
} from "lucide-react";
import { useAuth } from "@/app/providers/auth-provider";
import {
  useWorkspace,
  useWorkspaceAccess,
  useWorkspaces,
} from "@/app/providers/workspace-provider";
import { useProjectOptions } from "@/hooks/use-projects";
import { projectsApi } from "@/services/api/projects";
import { useDebouncedValue } from "@/components/ui/data-states";
import { WorkspaceSwitcherList } from "./workspace-switcher";
import { analyticsApi } from "@/services/api/analytics";
import { alertsApi } from "@/services/api/alerts";
import { qk } from "@/services/api/query-keys";
import { Modal } from "@/components/ui/modal";
import { ErrorState } from "@/components/ui/data-states";
import { useToast } from "@/components/ui/toast";
import { describeError } from "@/services/api/errors";
import { workspacesApi } from "@/services/api/workspaces";
import { cn, displayName } from "@/lib/utils";
import { ErrorBoundary } from "@/components/ui/error-boundary";
import { useDismiss } from "@/hooks/use-dismiss";
import { useMediaQuery } from "@/hooks/use-media-query";

/** "⌘ K" on Apple platforms, "Ctrl K" elsewhere. */
const SEARCH_SHORTCUT =
  typeof navigator !== "undefined" && /Mac|iPhone|iPad/i.test(navigator.platform || navigator.userAgent)
    ? "⌘ K"
    : "Ctrl K";
/** Counts in the sidebar and header refresh on this interval while the tab is visible. */
const LIVE_REFRESH_MS = 60_000;

// Loaded on demand: the form pulls in react-hook-form and zod.
const CreateWorkspaceForm = lazy(() =>
  import("@/features/workspace/workspace-pages").then((m) => ({
    default: m.CreateWorkspaceForm,
  })),
);

const nav = [
  { label: "Overview", to: "/dashboard", icon: Layers3 },
  { label: "Projects", to: "/projects", icon: FolderKanban },
  { label: "Issues", to: "/issues", icon: Zap },
  { label: "Events", to: "/events", icon: Activity },
  { label: "Alerts", to: "/alerts", icon: Bell },
];

// Pages that work without an active workspace (e.g. a new user joining one).
const WORKSPACE_FREE_PATHS = ["/invitations/accept", "/settings/account", "/help"];

function AppLayout() {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [switcherOpen, setSwitcherOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const switcherRef = useRef<HTMLDivElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const closeSwitcher = useCallback(() => setSwitcherOpen(false), []);
  const closeMenu = useCallback(() => setMenuOpen(false), []);
  useDismiss(switcherRef, switcherOpen, closeSwitcher);
  useDismiss(menuRef, menuOpen, closeMenu);
  // The mobile drawer always shows labels: the collapsed (icons-only) mode is
  // a desktop preference and has no expand button on small screens.
  const narrow = collapsed && !mobileOpen;
  // Below lg the sidebar is an off-canvas drawer: hidden from keyboard and
  // screen readers (inert) until opened.
  const isDesktop = useMediaQuery("(min-width: 1024px)");
  const drawerHidden = !isDesktop && !mobileOpen;
  const openNavButton = useRef<HTMLButtonElement>(null);
  const closeNavButton = useRef<HTMLButtonElement>(null);
  const { user, signOut } = useAuth();
  const {
    workspace,
    isLoading: workspacesLoading,
    error: workspacesError,
    select,
    refetch,
  } = useWorkspaces();
  const [restoring, setRestoring] = useState<string | null>(null);
  const queryClient = useQueryClient();
  const toast = useToast();
  const userName = user ? displayName(user) : "";
  const location = useLocation();
  const navigate = useNavigate();
  const title = location.pathname.startsWith("/projects")
    ? "Projects"
    : location.pathname.startsWith("/issues")
      ? "Issues"
      : location.pathname.startsWith("/events")
        ? "Events"
        : location.pathname.startsWith("/alerts")
          ? "Alerts"
          : location.pathname.startsWith("/settings")
            ? "Settings"
            : location.pathname.startsWith("/invitations")
              ? "Invitation"
              : location.pathname.startsWith("/help")
                ? "Help & Support"
                : "Overview";

  // Drawer: close on navigation, Escape and when the viewport grows to
  // desktop; move focus into it when opened and back to the toggle on close.
  useEffect(() => setMobileOpen(false), [location.pathname]);
  useEffect(() => {
    if (isDesktop) setMobileOpen(false);
  }, [isDesktop]);
  const wasOpen = useRef(false);
  useEffect(() => {
    if (mobileOpen) {
      closeNavButton.current?.focus();
      const previous = document.body.style.overflow;
      document.body.style.overflow = "hidden";
      const onKey = (event: KeyboardEvent) => {
        if (event.key === "Escape") setMobileOpen(false);
      };
      window.addEventListener("keydown", onKey);
      wasOpen.current = true;
      return () => {
        document.body.style.overflow = previous;
        window.removeEventListener("keydown", onKey);
      };
    }
    if (wasOpen.current) {
      wasOpen.current = false;
      openNavButton.current?.focus();
    }
  }, [mobileOpen]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setSearchOpen((open) => !open);
      }
      if (event.key === "Escape") setSearchOpen(false);
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  function switchWorkspace(workspaceId: string) {
    setSwitcherOpen(false);
    setMobileOpen(false);
    if (workspaceId === workspace?.id) return;
    select(workspaceId);
    // Leave detail pages and filters: their ids belong to the previous workspace.
    const section = location.pathname.split("/")[1] || "dashboard";
    navigate(section === "invitations" ? "/dashboard" : `/${section}`);
  }

  async function restoreArchived(ref: { id: string; name: string }) {
    setRestoring(ref.id);
    try {
      const restored = await workspacesApi.restore(ref.id);
      setSwitcherOpen(false);
      setMobileOpen(false);
      select(restored.id);
      toast.success(`${restored.name} restored.`);
      navigate("/dashboard");
    } catch (error) {
      // 404/400: already restored, deleted or no longer accessible.
      toast.error(describeError(error));
    } finally {
      setRestoring(null);
      // Restored or not, the active and archived lists may have changed.
      void queryClient.invalidateQueries({ queryKey: qk.workspaces() });
    }
  }

  const workspaceInitial = (workspace?.name ?? "?").slice(0, 1).toUpperCase();
  const content = workspacesLoading ? (
    <div className="grid min-h-[50vh] place-items-center text-sm text-muted-foreground">
      Loading workspaces…
    </div>
  ) : workspacesError ? (
    <div className="rounded-lg border border-border bg-surface">
      <ErrorState error={workspacesError} onRetry={refetch} />
    </div>
  ) : workspace ? (
    // Keyed by workspace: page state (filters, open dialogs) never carries over.
    // A render error fails only the page (the shell stays usable); the boundary
    // resets on navigation.
    <ErrorBoundary variant="page" key={`${workspace.id}:${location.pathname}`}>
      <Outlet />
    </ErrorBoundary>
  ) : WORKSPACE_FREE_PATHS.includes(location.pathname) ? (
    <Outlet />
  ) : (
    <div className="mx-auto max-w-lg rounded-lg border border-border bg-surface p-6">
      <h1 className="text-lg font-semibold">Create your first workspace</h1>
      <p className="mt-1 text-xs text-muted-foreground">
        Workspaces hold your projects, issues and alerts. You can also{" "}
        <NavLink to="/invitations/accept" className="text-primary">
          accept an invitation
        </NavLink>{" "}
        to join an existing one.
      </p>
      <Suspense fallback={null}>
        <CreateWorkspaceForm onCreated={(created) => select(created.id)} />
      </Suspense>
    </div>
  );

  return (
    <div className="min-h-screen bg-background text-foreground">
      {mobileOpen && (
        <div
          aria-hidden="true"
          onClick={() => setMobileOpen(false)}
          className="fixed inset-0 z-30 bg-black/60 lg:hidden"
        />
      )}
      <aside
        id="app-navigation"
        aria-label="Sidebar"
        inert={drawerHidden}
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex flex-col overflow-y-auto border-r border-border bg-sidebar px-3 py-4 transition-[width,transform] duration-200",
          narrow ? "w-[72px]" : "w-[248px]",
          mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0",
        )}
      >
        <div className="flex h-9 items-center gap-2.5 px-2">
          <span className="grid size-7 shrink-0 place-items-center rounded-lg bg-primary text-primary-foreground">
            <Activity size={16} strokeWidth={2.5} />
          </span>
          {!narrow && (
            <>
              <span className="text-[15px] font-semibold tracking-tight">
                PlusOps
              </span>
              <button
                ref={closeNavButton}
                onClick={() => setMobileOpen(false)}
                className="ml-auto grid size-8 place-items-center rounded-md text-muted-foreground hover:bg-surface-hover hover:text-foreground lg:hidden"
                aria-label="Close navigation"
              >
                <X size={16} />
              </button>
              <button
                onClick={() => setCollapsed(true)}
                className="ml-auto hidden text-muted-foreground hover:text-foreground lg:block"
                aria-label="Collapse sidebar"
              >
                <ChevronDown className="rotate-90" size={14} />
              </button>
            </>
          )}
        </div>
        {narrow && (
          <button
            onClick={() => setCollapsed(false)}
            className="mt-2 hidden h-8 items-center justify-center text-muted-foreground hover:text-foreground lg:flex"
            aria-label="Expand sidebar"
          >
            <ChevronDown className="-rotate-90" size={14} />
          </button>
        )}
        <div ref={switcherRef} className="relative">
          <button
            onClick={() => setSwitcherOpen((open) => !open)}
            aria-haspopup="menu"
            aria-expanded={switcherOpen}
            className={cn(
              "mt-5 flex w-full items-center gap-2 rounded-md border border-border bg-surface px-2 py-2 text-xs text-muted-foreground hover:bg-surface-hover",
              narrow && "justify-center",
            )}
            title={workspace ? `${workspace.name} workspace` : "Workspaces"}
          >
            <span className="grid size-5 shrink-0 place-items-center rounded bg-violet-500/15 text-[11px] font-semibold text-violet-300">
              {workspaceInitial}
            </span>
            {!narrow && (
              <>
                <span className="truncate">
                  {workspace?.name ?? "No workspace"}
                </span>
                {workspace?.status === "suspended" && (
                  <span className="rounded bg-amber-400/10 px-1 text-[10px] text-amber-200">
                    suspended
                  </span>
                )}
                <ChevronDown className="ml-auto shrink-0" size={14} />
              </>
            )}
          </button>
          {switcherOpen && (
            <div
              role="menu"
              className={cn(
                "absolute z-50 mt-1 rounded-md border border-border bg-surface p-1 shadow-2xl",
                narrow ? "left-0 w-56" : "inset-x-0",
              )}
            >
              <WorkspaceSwitcherList
                currentId={workspace?.id}
                onSelect={switchWorkspace}
                onRestore={(item) => void restoreArchived(item)}
                restoring={restoring}
              />
              <button
                role="menuitem"
                onClick={() => {
                  setSwitcherOpen(false);
                  setMobileOpen(false);
                  setCreating(true);
                }}
                className="mt-1 flex w-full items-center gap-2 rounded border-t border-border px-2 py-2 text-xs text-muted-foreground hover:bg-surface-hover hover:text-foreground"
              >
                <Plus size={13} />
                Create workspace
              </button>
              <NavLink
                role="menuitem"
                to="/invitations/accept"
                onClick={() => {
                  setSwitcherOpen(false);
                  setMobileOpen(false);
                }}
                className="flex w-full items-center gap-2 rounded px-2 py-2 text-xs text-muted-foreground hover:bg-surface-hover hover:text-foreground"
              >
                <Check size={13} />
                Accept an invitation
              </NavLink>
            </div>
          )}
        </div>
        {!narrow && (
          <div className="mt-7 px-2 text-[11px] font-semibold uppercase tracking-[.12em] text-muted-foreground">
            Monitor
          </div>
        )}
        <nav className="mt-2 space-y-0.5" aria-label="Main navigation">
          {nav.map(({ label, to, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              onClick={() => setMobileOpen(false)}
              title={narrow ? label : undefined}
              aria-label={narrow ? label : undefined}
              className={({ isActive }) =>
                cn(
                  "nav-item flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[13px] transition-[background-color,color,transform] duration-300 ease-out",
                  isActive
                    ? "nav-link-active font-medium text-foreground"
                    : "text-muted-foreground hover:bg-surface-hover hover:text-foreground",
                  narrow && "justify-center px-2",
                )
              }
            >
              <Icon
                size={16}
                className={location.pathname === to ? "text-primary" : ""}
              />
              {!narrow && (
                <>
                  {label}
                  {to === "/issues" && workspace && <UnresolvedCount />}
                </>
              )}
            </NavLink>
          ))}
        </nav>
        {workspace && (
          <SidebarProjects
            collapsed={narrow}
            onNavigate={() => setMobileOpen(false)}
          />
        )}
        <div className="mt-auto space-y-1 border-t border-border pt-3">
          <NavLink
            to="/help"
            onClick={() => setMobileOpen(false)}
            title={narrow ? "Help & Support" : undefined}
            aria-label={narrow ? "Help & Support" : undefined}
            className={({ isActive }) =>
              cn(
                "nav-item flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[13px] text-muted-foreground hover:bg-surface-hover",
                isActive && "nav-link-active text-foreground",
                narrow && "justify-center",
              )
            }
          >
            <LifeBuoy size={16} />
            {!narrow && "Help & Support"}
          </NavLink>
          <NavLink
            to="/settings"
            onClick={() => setMobileOpen(false)}
            title={narrow ? "Settings" : undefined}
            aria-label={narrow ? "Settings" : undefined}
            className={({ isActive }) =>
              cn(
                "nav-item flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[13px] text-muted-foreground hover:bg-surface-hover",
                isActive && "nav-link-active text-foreground",
                narrow && "justify-center",
              )
            }
          >
            <Settings2 size={16} />
            {!narrow && "Settings"}
          </NavLink>
          <div ref={menuRef}>
          <button
            onClick={() => setMenuOpen(!menuOpen)}
            aria-haspopup="menu"
            aria-expanded={menuOpen}
            aria-label={`Account menu for ${userName}`}
            className={cn(
              "flex w-full items-center gap-2.5 rounded-md px-2 py-2 text-left text-[12px] hover:bg-surface-hover",
              narrow && "justify-center",
            )}
          >
            <span className="grid size-6 shrink-0 place-items-center rounded-full bg-amber-400 text-[10px] font-bold text-black">
              {userName
                .split(/\s+/)
                .map((x) => x[0])
                .slice(0, 2)
                .join("")
                .toUpperCase()}
            </span>
            {!narrow && (
              <>
                <span className="truncate">{userName}</span>
                <ChevronDown className="ml-auto" size={14} />
              </>
            )}
          </button>
          {menuOpen && (
            <div role="menu" className="rounded-md border border-border bg-surface p-1">
              <button
                role="menuitem"
                onClick={() => void signOut().then(() => navigate("/login"))}
                className="flex w-full items-center gap-2 rounded px-2 py-2 text-xs text-muted-foreground hover:bg-surface-hover hover:text-foreground"
              >
                <LogOut size={14} />
                Sign out
              </button>
            </div>
          )}
          </div>
        </div>
      </aside>
      <div
        className={cn(
          "transition-[padding] duration-200",
          collapsed ? "lg:pl-[72px]" : "lg:pl-[248px]",
        )}
      >
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between border-b border-border bg-background/90 px-4 backdrop-blur-md md:px-8">
          <div className="flex items-center gap-2">
            <button
              ref={openNavButton}
              onClick={() => setMobileOpen(true)}
              className="mr-1 grid size-8 place-items-center rounded-md text-muted-foreground hover:bg-surface-hover lg:hidden"
              aria-label="Open navigation"
              aria-controls="app-navigation"
              aria-expanded={mobileOpen}
            >
              <Menu size={18} />
            </button>
            <div className="flex items-center gap-2 text-xs text-muted-foreground">
              {workspace && (
                <>
                  <span className="hidden sm:inline">{workspace.name}</span>
                  <span className="hidden text-border sm:inline">/</span>
                </>
              )}
              <span className="truncate text-foreground">{title}</span>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setSearchOpen(!searchOpen)}
              disabled={!workspace}
              aria-label={`Search (${SEARCH_SHORTCUT})`}
              className="hidden h-8 w-56 items-center gap-2 rounded-md border border-border bg-surface px-2.5 text-xs text-muted-foreground hover:border-muted-foreground/50 disabled:opacity-50 sm:flex"
            >
              <Search size={14} />
              Search anything...
              <kbd className="ml-auto rounded border border-border px-1 text-[11px]">
                {SEARCH_SHORTCUT}
              </kbd>
            </button>
            {workspace ? (
              <FiringAlertsBell />
            ) : (
              <span className="grid size-8 place-items-center text-muted-foreground/40">
                <Bell size={16} />
              </span>
            )}
            <div className="mx-1 h-5 w-px bg-border" />
            <button
              onClick={() => setSearchOpen(!searchOpen)}
              disabled={!workspace}
              className="grid size-8 place-items-center rounded-md text-muted-foreground hover:bg-surface-hover"
              aria-label="Open command search"
            >
              <Command size={15} />
            </button>
          </div>
        </header>
        {searchOpen && workspace && (
          <GlobalSearch
            onClose={() => setSearchOpen(false)}
            onOpen={(path) => {
              navigate(path);
              setSearchOpen(false);
            }}
          />
        )}
        {workspace?.status === "suspended" && (
          <div className="border-b border-amber-400/20 bg-amber-400/5 px-4 py-2 text-center text-xs text-amber-200 md:px-8">
            This workspace is suspended. Data is read-only until an owner
            reactivates it.
          </div>
        )}
        <main className="mx-auto min-h-[calc(100vh-56px)] max-w-[1440px] px-4 py-7 md:px-8">
          {content}
        </main>
      </div>
      {creating && (
        <Modal
          title="Create workspace"
          description="You become the owner of the new workspace."
          onClose={() => setCreating(false)}
        >
          <Suspense fallback={null}>
            <CreateWorkspaceForm
              onCreated={(created) => {
                setCreating(false);
                select(created.id);
                navigate("/dashboard");
              }}
            />
          </Suspense>
        </Modal>
      )}
    </div>
  );
}

/** Unresolved issue count from the analytics overview (hidden without analytics.read). */
function UnresolvedCount() {
  const w = useWorkspace().id;
  const { can } = useWorkspaceAccess();
  const overview = useQuery({
    queryKey: [...qk.analytics(w), "overview", {}],
    queryFn: () => analyticsApi.overview(w),
    enabled: can("analytics.read"),
    staleTime: 60_000,
    refetchInterval: LIVE_REFRESH_MS,
  });
  const count = overview.data?.issues.unresolved;
  if (!count) return null;
  return (
    <span className="ml-auto rounded bg-red-400/10 px-1.5 py-0.5 text-[11px] text-red-300">
      {count > 999 ? "999+" : count}
    </span>
  );
}

function FiringAlertsBell() {
  const w = useWorkspace().id;
  const navigate = useNavigate();
  const { can } = useWorkspaceAccess();
  const firing = useQuery({
    queryKey: [...qk.alertInstances(w), { status: "firing", page: 1 }],
    queryFn: () => alertsApi.instances(w, { status: "firing" }),
    enabled: can("alert_instance.read"),
    staleTime: 60_000,
    refetchInterval: LIVE_REFRESH_MS,
  });
  const count = firing.data?.count ?? 0;
  return (
    <button
      onClick={() => navigate("/alerts?tab=instances&status=firing")}
      className="relative grid size-8 place-items-center rounded-md text-muted-foreground hover:bg-surface-hover"
      aria-label={count ? `${count} firing alerts` : "Alerts"}
      title={count ? `${count} firing alerts` : "No firing alerts"}
    >
      <Bell size={16} />
      {count > 0 && (
        <span className="absolute right-1.5 top-1.5 size-1.5 rounded-full bg-rose-400" />
      )}
    </button>
  );
}

function SidebarProjects({
  collapsed,
  onNavigate,
}: {
  collapsed: boolean;
  onNavigate: () => void;
}) {
  const projects = useProjectOptions();
  const shown = (projects.data ?? []).slice(0, 5);
  if (!shown.length) return null;
  return (
    <>
      {!collapsed && (
        <div className="mt-7 flex items-center px-2 text-[11px] font-semibold uppercase tracking-[.12em] text-muted-foreground">
          Projects
        </div>
      )}
      <nav className="mt-2 space-y-0.5" aria-label="Projects">
        {shown.map((project) => (
          <NavLink
            key={project.id}
            to={`/projects/${project.id}`}
            onClick={onNavigate}
            title={collapsed ? project.name : undefined}
            className="flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[13px] text-muted-foreground hover:bg-surface-hover hover:text-foreground"
          >
            <span
              className={cn(
                "size-2 shrink-0 rounded-full",
                project.status === "archived" ? "bg-muted-foreground/40" : "bg-primary/70",
              )}
              aria-hidden="true"
            />
            {!collapsed && <span className="truncate">{project.name}</span>}
          </NavLink>
        ))}
      </nav>
    </>
  );
}

/**
 * ⌘K search. Projects are searched by the backend (name or platform,
 * debounced); issues and events link to their workspace-wide pages, which
 * search on the backend too.
 */
function GlobalSearch({
  onClose,
  onOpen,
}: {
  onClose: () => void;
  onOpen: (path: string) => void;
}) {
  const w = useWorkspace().id;
  const [searchQuery, setSearchQuery] = useState("");
  const term = useDebouncedValue(searchQuery.trim().slice(0, 150), 250);
  const projects = useQuery({
    queryKey: [...qk.projects(w), "search", { search: term, page_size: 6 }],
    queryFn: () => projectsApi.list(w, { search: term, page_size: 6 }),
    enabled: term !== "",
    staleTime: 30_000,
  });
  const results = useMemo(() => {
    const query = searchQuery.trim();
    if (!query) return [];
    return [
      ...(term && term === query.slice(0, 150)
        ? (projects.data?.results ?? [])
        : []
      ).map((item) => ({
        type: "Project",
        label: item.name,
        detail: item.platform,
        path: `/projects/${item.id}`,
        icon: FolderKanban,
      })),
      {
        type: "Issues",
        label: `Search issues for “${query}”`,
        detail: "Title, exception type or culprit",
        path: `/issues?q=${encodeURIComponent(query)}`,
        icon: Zap,
      },
      {
        type: "Events",
        label: `Search events for “${query}”`,
        detail: "Message or event type",
        path: `/events?q=${encodeURIComponent(query)}`,
        icon: Activity,
      },
    ];
  }, [searchQuery, term, projects.data]);
  const [active, setActive] = useState(0);
  const activeIndex = Math.min(active, Math.max(results.length - 1, 0));

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/55 px-4 pt-[15vh]"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Search"
        className="w-full max-w-xl rounded-lg border border-border bg-surface p-3 shadow-2xl"
      >
        <div className="flex items-center gap-2 border-b border-border pb-3">
          <Search size={16} className="text-muted-foreground" />
          <input
            autoFocus
            value={searchQuery}
            maxLength={200}
            onChange={(event) => {
              setSearchQuery(event.target.value);
              setActive(0);
            }}
            placeholder="Search issues, projects, events…"
            aria-label="Search issues, projects and events"
            role="combobox"
            aria-expanded={results.length > 0}
            aria-controls="global-search-results"
            aria-activedescendant={results.length ? `global-search-${activeIndex}` : undefined}
            className="min-w-0 flex-1 bg-transparent text-base outline-none sm:text-sm"
            onKeyDown={(event) => {
              if (event.key === "ArrowDown" || event.key === "ArrowUp") {
                event.preventDefault();
                if (!results.length) return;
                const step = event.key === "ArrowDown" ? 1 : -1;
                setActive((activeIndex + step + results.length) % results.length);
              }
              if (event.key === "Enter" && results[activeIndex]) onOpen(results[activeIndex].path);
            }}
          />
          <kbd className="rounded border border-border px-1.5 text-[11px] text-muted-foreground">
            ESC
          </kbd>
        </div>
        {searchQuery.trim() ? (
          <div
            id="global-search-results"
            role="listbox"
            aria-label="Search results"
            className="mt-2 max-h-[min(55vh,420px)] overflow-y-auto"
          >
            {results.map((result, index) => {
              const Icon = result.icon;
              return (
                <button
                  key={`${result.type}-${result.path}`}
                  id={`global-search-${index}`}
                  type="button"
                  role="option"
                  aria-selected={index === activeIndex}
                  tabIndex={-1}
                  onClick={() => onOpen(result.path)}
                  onMouseEnter={() => setActive(index)}
                  className={cn(
                    "flex w-full items-center gap-3 rounded-md px-2.5 py-2 text-left hover:bg-surface-hover",
                    index === activeIndex && "bg-surface-hover",
                  )}
                >
                  <span className="grid size-8 shrink-0 place-items-center rounded-md bg-background text-muted-foreground">
                    <Icon size={15} />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-xs font-medium">
                      {result.label}
                    </span>
                    <span className="mt-0.5 block truncate text-[11px] text-muted-foreground">
                      {result.detail}
                    </span>
                  </span>
                  <span className="text-[11px] text-muted-foreground">
                    {result.type}
                  </span>
                </button>
              );
            })}
          </div>
        ) : (
          <div className="px-1 pt-3 text-xs text-muted-foreground">
            Search by project name, error or event. Use the arrow keys to choose
            a result and Enter to open it.
          </div>
        )}
      </div>
    </div>
  );
}

export { AppLayout };
