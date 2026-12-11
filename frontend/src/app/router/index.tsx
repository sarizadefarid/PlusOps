import { Suspense, lazy } from "react";
import {
  BrowserRouter,
  Navigate,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";
import { useAuth } from "@/app/providers/auth-provider";
import { AppLayout } from "@/app/layouts/app-layout";

const AuthPage = lazy(() =>
  import("@/features/auth/auth-page").then((module) => ({
    default: module.AuthPage,
  })),
);
const DashboardPage = lazy(() =>
  import("@/features/dashboard/dashboard-page").then((module) => ({
    default: module.DashboardPage,
  })),
);
const WorkspacePages = lazy(() =>
  import("@/features/workspace/workspace-pages").then((module) => ({
    default: module.WorkspacePages,
  })),
);

function Protected({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isLoading } = useAuth();
  const location = useLocation();
  if (isLoading)
    return (
      <div className="grid min-h-screen place-items-center text-sm text-muted-foreground">
        Loading workspace…
      </div>
    );
  if (!isAuthenticated)
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return children;
}

function AppRouter() {
  return (
    <BrowserRouter>
      <Suspense
        fallback={
          <div className="grid min-h-screen place-items-center text-sm text-muted-foreground">
            Loading PlusOps…
          </div>
        }
      >
        <Routes>
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route path="/login" element={<AuthPage mode="login" />} />
          <Route path="/register" element={<AuthPage mode="register" />} />
          <Route path="/forgot-password" element={<AuthPage mode="forgot" />} />
          <Route
            element={
              <Protected>
                <AppLayout />
              </Protected>
            }
          >
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route
              path="/projects"
              element={<WorkspacePages kind="projects" />}
            />
            <Route
              path="/projects/:projectId"
              element={<WorkspacePages kind="project-detail" />}
            />
            <Route path="/issues" element={<WorkspacePages kind="issues" />} />
            <Route
              path="/issues/:issueId"
              element={<WorkspacePages kind="issue-detail" />}
            />
            <Route path="/events" element={<WorkspacePages kind="events" />} />
            <Route path="/alerts" element={<WorkspacePages kind="alerts" />} />
            <Route
              path="/settings"
              element={<WorkspacePages kind="settings-workspace" />}
            />
            <Route
              path="/settings/account"
              element={<WorkspacePages kind="settings-account" />}
            />
            <Route
              path="/settings/notifications"
              element={<WorkspacePages kind="settings-notifications" />}
            />
            <Route
              path="/settings/api-keys"
              element={<WorkspacePages kind="settings-api-keys" />}
            />
          </Route>
          <Route
            path="*"
            element={
              <div className="grid min-h-screen place-items-center text-center">
                <div>
                  <div className="text-4xl font-semibold">404</div>
                  <p className="mt-2 text-muted-foreground">
                    This route doesn’t exist.
                  </p>
                  <a
                    className="mt-4 inline-block text-primary"
                    href="/dashboard"
                  >
                    Return to dashboard
                  </a>
                </div>
              </div>
            }
          />
        </Routes>
      </Suspense>
    </BrowserRouter>
  );
}

export { AppRouter };
