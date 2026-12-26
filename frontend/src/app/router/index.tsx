import { Suspense, lazy } from "react";
import {
  BrowserRouter,
  Navigate,
  Route,
  Link,
  Routes,
  useLocation,
} from "react-router-dom";
import { ErrorBoundary } from "@/components/ui/error-boundary";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/app/providers/auth-provider";
import { AppLayout } from "@/app/layouts/app-layout";
import { WorkspaceProvider } from "@/app/providers/workspace-provider";
import { postLoginPath } from "@/lib/utils";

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
const page = <K extends string>(
  load: () => Promise<Record<K, React.ComponentType>>,
  name: K,
) => lazy(() => load().then((module) => ({ default: module[name] })));
const ProjectsPage = page(() => import("@/features/projects/projects-page"), "ProjectsPage");
const ProjectDetailPage = page(() => import("@/features/projects/project-detail-page"), "ProjectDetailPage");
const IssuesPage = page(() => import("@/features/issues/issues-page"), "IssuesPage");
const IssueDetailPage = page(() => import("@/features/issues/issue-detail-page"), "IssueDetailPage");
const EventsPage = page(() => import("@/features/events/events-page"), "EventsPage");
const AlertsPage = page(() => import("@/features/alerts/alerts-page"), "AlertsPage");
const SettingsPage = page(() => import("@/features/settings/settings-page"), "SettingsPage");
const HelpPage = page(() => import("@/features/help/help-page"), "HelpPage");
const AcceptInvitationPage = page(() => import("@/features/workspace/workspace-pages"), "AcceptInvitationPage");

const sessionLoader = (
  <div className="grid min-h-screen place-items-center text-sm text-muted-foreground">
    Loading workspace…
  </div>
);

// UX only: the backend enforces authentication and permissions on every request.
function Protected({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isLoading, restoreError, retryRestore, sessionEndedNotice } = useAuth();
  const location = useLocation();
  if (isLoading) return sessionLoader;
  // The server could not be reached while restoring the session: the session
  // may still be valid, so offer a retry rather than the sign-in page.
  if (!isAuthenticated && restoreError)
    return (
      <div role="alert" className="grid min-h-screen place-items-center p-6 text-center">
        <div className="max-w-sm">
          <h1 className="text-base font-semibold">Can’t reach PlusOps</h1>
          <p className="mt-1 text-sm text-muted-foreground">{restoreError.message}</p>
          <div className="mt-5 flex justify-center gap-2">
            <Button size="sm" onClick={retryRestore}>
              Try again
            </Button>
            <Link to="/login" className="inline-flex h-8 items-center px-3 text-xs text-muted-foreground hover:text-foreground">
              Sign in again
            </Link>
          </div>
        </div>
      </div>
    );
  if (!isAuthenticated)
    return (
      <Navigate
        to="/login"
        replace
        state={{
          from: `${location.pathname}${location.search}${location.hash}`,
          notice: sessionEndedNotice ?? undefined,
        }}
      />
    );
  return children;
}

/** Sign-in and sign-up pages: signed-in users go where they were headed. */
function GuestOnly({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isLoading } = useAuth();
  const location = useLocation();
  if (isLoading) return sessionLoader;
  if (isAuthenticated) return <Navigate to={postLoginPath(location.state)} replace />;
  return children;
}

function AppRouter() {
  return (
    <BrowserRouter>
      <ErrorBoundary>
      <Suspense
        fallback={
          <div className="grid min-h-screen place-items-center text-sm text-muted-foreground">
            Loading PlusOps…
          </div>
        }
      >
        <Routes>
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route
            path="/login"
            element={
              <GuestOnly>
                <AuthPage mode="login" />
              </GuestOnly>
            }
          />
          <Route
            path="/register"
            element={
              <GuestOnly>
                <AuthPage mode="register" />
              </GuestOnly>
            }
          />
          <Route path="/forgot-password" element={<AuthPage mode="forgot" />} />
          <Route path="/reset-password" element={<AuthPage mode="reset" />} />
          <Route path="/verify-email" element={<AuthPage mode="verify" />} />
          <Route
            element={
              <Protected>
                <WorkspaceProvider>
                  <AppLayout />
                </WorkspaceProvider>
              </Protected>
            }
          >
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/projects" element={<ProjectsPage />} />
            <Route path="/projects/:projectId" element={<ProjectDetailPage />} />
            <Route
              path="/projects/:projectId/issues/:issueId"
              element={<IssueDetailPage />}
            />
            <Route path="/issues" element={<IssuesPage />} />
            <Route path="/events" element={<EventsPage />} />
            <Route path="/alerts" element={<AlertsPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="/settings/:section" element={<SettingsPage />} />
            <Route path="/help" element={<HelpPage />} />
            <Route path="/invitations/accept" element={<AcceptInvitationPage />} />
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
                  <Link className="mt-4 inline-block text-primary" to="/dashboard">
                    Return to dashboard
                  </Link>
                </div>
              </div>
            }
          />
        </Routes>
      </Suspense>
      </ErrorBoundary>
    </BrowserRouter>
  );
}

export { AppRouter };
