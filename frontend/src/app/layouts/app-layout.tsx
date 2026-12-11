import { useEffect, useMemo, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  Activity,
  Bell,
  ChevronDown,
  CircleHelp,
  Command,
  FolderKanban,
  Layers3,
  LogOut,
  Menu,
  Search,
  Settings2,
  X,
  Zap,
} from "lucide-react";
import { useAuth } from "@/app/providers/auth-provider";
import { cn } from "@/lib/utils";
import { events, issues, projects } from "@/services/adapters/mock-data";

const nav = [
  { label: "Overview", to: "/dashboard", icon: Layers3 },
  { label: "Projects", to: "/projects", icon: FolderKanban },
  { label: "Issues", to: "/issues", icon: Zap, count: "12" },
  { label: "Events", to: "/events", icon: Activity },
  { label: "Alerts", to: "/alerts", icon: Bell },
];

function AppLayout() {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [menuOpen, setMenuOpen] = useState(false);
  const { user, signOut } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const searchResults = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    if (!query) return [];
    return [
      ...projects
        .filter((item) => `${item.name} ${item.platform}`.toLowerCase().includes(query))
        .map((item) => ({ type: "Project", label: item.name, detail: item.platform, path: `/projects/${item.id}`, icon: FolderKanban })),
      ...issues
        .filter((item) => `${item.title} ${item.project} ${item.type}`.toLowerCase().includes(query))
        .map((item) => ({ type: "Issue", label: item.title, detail: `${item.project} · ${item.level}`, path: `/issues/${item.id}`, icon: Zap })),
      ...events
        .filter((item) => `${item.message} ${item.project} ${item.environment}`.toLowerCase().includes(query))
        .map((item) => ({ type: "Event", label: item.message, detail: `${item.project} · ${item.timestamp}`, path: `/events?q=${encodeURIComponent(item.message)}`, icon: Activity })),
    ].slice(0, 8);
  }, [searchQuery]);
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
            : "Overview";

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

  function openSearchResult(path: string) {
    navigate(path);
    setSearchOpen(false);
    setSearchQuery("");
  }

  return (
    <div className="min-h-screen bg-background text-foreground">
      {mobileOpen && (
        <button
          aria-label="Close navigation"
          onClick={() => setMobileOpen(false)}
          className="fixed inset-0 z-30 bg-black/60 lg:hidden"
        />
      )}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex flex-col border-r border-border bg-sidebar px-3 py-4 transition-[width,transform] duration-200",
          collapsed ? "w-[72px]" : "w-[248px]",
          mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0",
        )}
      >
        <div className="flex h-9 items-center gap-2.5 px-2">
          <span className="grid size-7 shrink-0 place-items-center rounded-lg bg-primary text-primary-foreground">
            <Activity size={16} strokeWidth={2.5} />
          </span>
          {!collapsed && (
            <>
              <span className="text-[15px] font-semibold tracking-tight">
                PlusOps
              </span>
              <button
                onClick={() => setMobileOpen(false)}
                className="ml-auto lg:hidden"
                aria-label="Close sidebar"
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
        {collapsed && (
          <button
            onClick={() => setCollapsed(false)}
            className="mt-2 hidden h-8 items-center justify-center text-muted-foreground hover:text-foreground lg:flex"
            aria-label="Expand sidebar"
          >
            <ChevronDown className="-rotate-90" size={14} />
          </button>
        )}
        <button
          className={cn(
            "mt-5 flex items-center gap-2 rounded-md border border-border bg-surface px-2 py-2 text-xs text-muted-foreground hover:bg-surface-hover",
            collapsed && "justify-center",
          )}
          title="Acme Inc. workspace"
        >
          <span className="grid size-5 shrink-0 place-items-center rounded bg-violet-500/15 text-[10px] font-semibold text-violet-300">
            A
          </span>
          {!collapsed && (
            <>
              Acme Inc.
              <ChevronDown className="ml-auto" size={14} />
            </>
          )}
        </button>
        {!collapsed && (
          <div className="mt-7 px-2 text-[10px] font-semibold uppercase tracking-[.12em] text-muted-foreground">
            Monitor
          </div>
        )}
        <nav className="mt-2 space-y-0.5" aria-label="Main navigation">
          {nav.map(({ label, to, icon: Icon, count }) => (
            <NavLink
              key={to}
              to={to}
              onClick={() => setMobileOpen(false)}
              title={collapsed ? label : undefined}
              className={({ isActive }) =>
                cn(
                  "nav-item flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[13px] transition-[background-color,color,transform] duration-300 ease-out",
                  isActive
                    ? "nav-link-active font-medium text-foreground"
                    : "text-muted-foreground hover:bg-surface-hover hover:text-foreground",
                  collapsed && "justify-center px-2",
                )
              }
            >
              <Icon
                size={16}
                className={location.pathname === to ? "text-primary" : ""}
              />
              {!collapsed && (
                <>
                  {label}
                  {count && (
                    <span className="ml-auto rounded bg-red-400/10 px-1.5 py-0.5 text-[10px] text-red-300">
                      {count}
                    </span>
                  )}
                </>
              )}
            </NavLink>
          ))}
        </nav>
        {!collapsed && (
          <div className="mt-7 flex items-center px-2 text-[10px] font-semibold uppercase tracking-[.12em] text-muted-foreground">
            Pinned projects
          </div>
        )}
        <nav className="mt-2 space-y-0.5">
          {[
            ["web-app", "bg-emerald-400"],
            ["billing-api", "bg-emerald-400"],
            ["search-worker", "bg-amber-400"],
          ].map(([name, color]) => (
            <NavLink
              key={name}
              to="/projects"
              title={collapsed ? name : undefined}
              className="flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[13px] text-muted-foreground hover:bg-surface-hover hover:text-foreground"
            >
              <span className={cn("size-2 shrink-0 rounded-full", color)} />
              {!collapsed && name}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto space-y-1 border-t border-border pt-3">
          <NavLink
            to="/settings"
            title={collapsed ? "Settings" : undefined}
            className={({ isActive }) =>
              cn(
                "nav-item flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[13px] text-muted-foreground hover:bg-surface-hover",
                isActive && "nav-link-active text-foreground",
                collapsed && "justify-center",
              )
            }
          >
            <Settings2 size={16} />
            {!collapsed && "Settings"}
          </NavLink>
          <button
            className={cn(
              "flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-[13px] text-muted-foreground hover:bg-surface-hover",
              collapsed && "justify-center",
            )}
          >
            <CircleHelp size={16} />
            {!collapsed && "Help & support"}
          </button>
          <button
            onClick={() => setMenuOpen(!menuOpen)}
            className={cn(
              "flex w-full items-center gap-2.5 rounded-md px-2 py-2 text-left text-[12px] hover:bg-surface-hover",
              collapsed && "justify-center",
            )}
          >
            <span className="grid size-6 shrink-0 place-items-center rounded-full bg-amber-400 text-[9px] font-bold text-black">
              {user?.name
                .split(" ")
                .map((x) => x[0])
                .slice(0, 2)
                .join("") ?? "FS"}
            </span>
            {!collapsed && (
              <>
                <span className="truncate">
                  {user?.name ?? "Farid Sarizade"}
                </span>
                <ChevronDown className="ml-auto" size={14} />
              </>
            )}
          </button>
          {menuOpen && (
            <div className="rounded-md border border-border bg-surface p-1">
              <button
                onClick={() => void signOut().then(() => navigate("/login"))}
                className="flex w-full items-center gap-2 rounded px-2 py-2 text-xs text-muted-foreground hover:bg-surface-hover hover:text-foreground"
              >
                <LogOut size={14} />
                Sign out
              </button>
            </div>
          )}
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
              onClick={() => setMobileOpen(true)}
              className="mr-1 text-muted-foreground lg:hidden"
              aria-label="Open navigation"
            >
              <Menu size={18} />
            </button>
            <div className="flex items-center gap-2 text-xs text-muted-foreground">
              <span className="hidden sm:inline">Acme Inc.</span>
              <span className="hidden text-border sm:inline">/</span>
              <span className="text-foreground">{title}</span>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setSearchOpen(!searchOpen)}
              className="hidden h-8 w-56 items-center gap-2 rounded-md border border-border bg-surface px-2.5 text-xs text-muted-foreground hover:border-muted-foreground/50 sm:flex"
            >
              <Search size={14} />
              Search anything...
              <kbd className="ml-auto rounded border border-border px-1 text-[10px]">
                ⌘ K
              </kbd>
            </button>
            <button
              onClick={() => setSearchOpen(!searchOpen)}
              className="grid size-8 place-items-center rounded-md text-muted-foreground hover:bg-surface-hover sm:hidden"
              aria-label="Search"
            >
              <Search size={16} />
            </button>
            <button
              onClick={() => window.alert("You’re all caught up.")}
              className="grid size-8 place-items-center rounded-md text-muted-foreground hover:bg-surface-hover"
              aria-label="Notifications"
            >
              <Bell size={16} />
            </button>
            <div className="mx-1 h-5 w-px bg-border" />
            <button
              onClick={() => setSearchOpen(!searchOpen)}
              className="grid size-8 place-items-center rounded-md text-muted-foreground hover:bg-surface-hover"
              aria-label="Open command search"
            >
              <Command size={15} />
            </button>
          </div>
        </header>
        {searchOpen && (
          <div
            className="fixed inset-0 z-50 flex items-start justify-center bg-black/55 px-4 pt-[15vh]"
            onMouseDown={(e) => {
              if (e.target === e.currentTarget) setSearchOpen(false);
            }}
          >
            <div className="w-full max-w-xl rounded-lg border border-border bg-surface p-3 shadow-2xl">
              <div className="flex items-center gap-2 border-b border-border pb-3">
                <Search size={16} className="text-muted-foreground" />
                <input
                  autoFocus
                  value={searchQuery}
                  onChange={(event) => setSearchQuery(event.target.value)}
                  placeholder="Search issues, projects, events…"
                  className="min-w-0 flex-1 bg-transparent text-sm outline-none"
                  onKeyDown={(event) => {
                    if (event.key === "Enter" && searchResults[0]) {
                      openSearchResult(searchResults[0].path);
                    }
                  }}
                />
                <kbd className="rounded border border-border px-1.5 text-[10px] text-muted-foreground">
                  ESC
                </kbd>
              </div>
              {searchQuery.trim() ? (
                <div className="mt-2 max-h-[min(55vh,420px)] overflow-y-auto">
                  {searchResults.length ? searchResults.map((result) => {
                    const Icon = result.icon;
                    return (
                      <button key={`${result.type}-${result.path}`} onClick={() => openSearchResult(result.path)} className="flex w-full items-center gap-3 rounded-md px-2.5 py-2 text-left hover:bg-surface-hover">
                        <span className="grid size-8 shrink-0 place-items-center rounded-md bg-background text-muted-foreground"><Icon size={15} /></span>
                        <span className="min-w-0 flex-1"><span className="block truncate text-xs font-medium">{result.label}</span><span className="mt-0.5 block truncate text-[10px] text-muted-foreground">{result.detail}</span></span>
                        <span className="text-[10px] text-muted-foreground">{result.type}</span>
                      </button>
                    );
                  }) : <p className="px-2.5 py-5 text-center text-xs text-muted-foreground">No matching projects, issues, or events.</p>}
                </div>
              ) : (
                <div className="px-1 pt-3 text-[11px] text-muted-foreground">Search by project, error, event, or service name. Press Enter to open the first result.</div>
              )}
            </div>
          </div>
        )}
        <main className="mx-auto min-h-[calc(100vh-56px)] max-w-[1440px] px-4 py-7 md:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}

export { AppLayout };
