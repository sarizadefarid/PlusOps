import { QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { ToastProvider } from "@/components/ui/toast";
import { ApiError } from "@/services/api/errors";
import { qk } from "@/services/api/query-keys";
import { AuthProvider } from "./auth-provider";

/** Retry once, and only for failures a retry can fix (network, 5xx). */
function shouldRetry(failureCount: number, error: unknown) {
  if (failureCount >= 1) return false;
  return !(error instanceof ApiError) || error.status === 0 || error.status >= 500;
}

function AppProviders({ children }: { children: ReactNode }) {
  const [client] = useState(() => {
    const queryClient: QueryClient = new QueryClient({
      queryCache: new QueryCache({
        // The backend answers 404 "Workspace not found." when the user lost
        // access (removed, workspace archived or deleted): reload the list so
        // the workspace switcher drops it and selects another one.
        onError: (error, query) => {
          if (
            error instanceof ApiError &&
            error.status === 404 &&
            error.message === "Workspace not found." &&
            query.queryKey[0] === "ws"
          )
            void queryClient.invalidateQueries({ queryKey: qk.workspaces() });
        },
      }),
      defaultOptions: {
        queries: { retry: shouldRetry, staleTime: 30_000, refetchOnWindowFocus: false },
        mutations: { retry: false },
      },
    });
    return queryClient;
  });
  return (
    <QueryClientProvider client={client}>
      <ToastProvider>
        <AuthProvider>{children}</AuthProvider>
      </ToastProvider>
    </QueryClientProvider>
  );
}

export { AppProviders };
