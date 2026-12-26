import { Component, type ErrorInfo, type ReactNode } from "react";
import { TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";

type Props = {
  children: ReactNode;
  /** "page" keeps the app shell (sidebar, header) and fails only the page. */
  variant?: "app" | "page";
};
type State = { error: Error | null };

/**
 * Catches errors thrown while rendering, so one broken screen shows a recovery
 * message instead of blanking the whole app. Give it a `key` that changes on
 * navigation (e.g. the pathname) to reset it when the user moves on.
 */
class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    // Development aid only; nothing sensitive is in render errors.
    if (import.meta.env.DEV) console.error(error, info.componentStack);
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    const page = this.props.variant === "page";
    return (
      <div
        role="alert"
        className={
          page
            ? "grid min-h-[50vh] place-items-center p-6 text-center"
            : "grid min-h-screen place-items-center p-6 text-center"
        }
      >
        <div className="max-w-sm">
          <div className="mx-auto grid size-10 place-items-center rounded-lg bg-red-500/10">
            <TriangleAlert size={18} className="text-red-300" />
          </div>
          <h1 className="mt-4 text-base font-semibold">Something went wrong</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            This screen couldn’t be displayed. Reload the page, or go back to the dashboard.
          </p>
          <div className="mt-5 flex justify-center gap-2">
            <Button variant="secondary" size="sm" onClick={() => window.location.reload()}>
              Reload
            </Button>
            <Button size="sm" onClick={() => window.location.assign("/dashboard")}>
              Go to dashboard
            </Button>
          </div>
        </div>
      </div>
    );
  }
}

export { ErrorBoundary };
