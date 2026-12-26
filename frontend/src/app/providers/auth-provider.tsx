import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useQueryClient } from "@tanstack/react-query";
import type { User } from "@/types";
import {
  authApi,
  type Credentials,
  type ProfileUpdate,
  type Registration,
  type RegistrationResult,
} from "@/services/api/auth";
import { tokenStore } from "@/services/api/token-store";
import { SESSION_ENDED } from "@/services/api/client";
import { normalizeApiError, type ApiError } from "@/services/api/errors";

type AuthContextValue = {
  user: User | null;
  /** True while a stored session is being restored on page load. */
  isLoading: boolean;
  isAuthenticated: boolean;
  signIn: (input: Credentials) => Promise<User>;
  /** Creates an unverified account. Does not sign in. */
  register: (input: Registration) => Promise<RegistrationResult>;
  signOut: () => Promise<void>;
  /** Reloads the profile from /me/. */
  getCurrentUser: () => Promise<User>;
  refreshSession: () => Promise<void>;
  updateProfile: (input: ProfileUpdate) => Promise<User>;
  /**
   * The stored session could not be restored because the server was
   * unreachable or failing (not because it was rejected). The refresh token is
   * kept; `retryRestore` tries again.
   */
  restoreError: ApiError | null;
  retryRestore: () => void;
  /**
   * Changes the password, then ends the local session: the backend revokes
   * every session of the user, so they sign in again with the new password.
   */
  changePassword: (currentPassword: string, newPassword: string) => Promise<void>;
  /** Set when the session ended on its own (expired/revoked), not by signing out. */
  sessionEndedNotice: string | null;
};
const AuthContext = createContext<AuthContextValue | null>(null);

function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  // Only a stored refresh token can be restored; otherwise we know immediately.
  const [isLoading, setIsLoading] = useState(() => tokenStore.getRefresh() !== null);
  const [restoreError, setRestoreError] = useState<ApiError | null>(null);
  const [restoreAttempt, setRestoreAttempt] = useState(0);
  const [sessionEndedNotice, setSessionEndedNotice] = useState<string | null>(null);
  // True while signOut() runs, so its own clear() is not reported as an expiry.
  const signingOut = useRef(false);

  // Restore the session after a reload: /me/ triggers a refresh (the access
  // token lives in memory only). A rejected session (401) leaves the user
  // signed out; an unreachable or failing server keeps the refresh token and
  // offers a retry instead of pretending the user signed out.
  useEffect(() => {
    if (!tokenStore.getRefresh()) {
      setIsLoading(false);
      return;
    }
    let cancelled = false;
    setIsLoading(true);
    setRestoreError(null);
    authApi
      .getCurrentUser()
      .then((current) => {
        if (!cancelled) setUser(current);
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        const apiError = normalizeApiError(error);
        setUser(null);
        if (apiError.status !== 401 && tokenStore.getRefresh()) setRestoreError(apiError);
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [restoreAttempt]);

  const retryRestore = useCallback(() => setRestoreAttempt((n) => n + 1), []);

  // Session ended outside the provider (refresh failed, other tab signed out):
  // drop the user, which sends protected routes to /login, and cached data.
  useEffect(
    () =>
      tokenStore.onClear(() => {
        if (!signingOut.current) setSessionEndedNotice(SESSION_ENDED);
        setUser(null);
        queryClient.clear();
      }),
    [queryClient],
  );

  const signIn = useCallback(async (input: Credentials) => {
    const next = await authApi.login(input);
    setSessionEndedNotice(null);
    setRestoreError(null);
    setUser(next);
    return next;
  }, []);

  const signOut = useCallback(async () => {
    signingOut.current = true;
    try {
      await authApi.logout();
    } finally {
      signingOut.current = false;
    }
    setSessionEndedNotice(null);
    setUser(null);
    queryClient.clear();
  }, [queryClient]);

  const changePassword = useCallback(
    async (currentPassword: string, newPassword: string) => {
      await authApi.changePassword(currentPassword, newPassword);
      signingOut.current = true;
      try {
        tokenStore.clear();
      } finally {
        signingOut.current = false;
      }
      setSessionEndedNotice("Your password was changed. Sign in with your new password.");
      setUser(null);
      queryClient.clear();
    },
    [queryClient],
  );

  const getCurrentUser = useCallback(async () => {
    const next = await authApi.getCurrentUser();
    setUser(next);
    return next;
  }, []);

  const updateProfile = useCallback(async (input: ProfileUpdate) => {
    const next = await authApi.updateProfile(input);
    setUser(next);
    return next;
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isLoading,
      isAuthenticated: user !== null,
      signIn,
      register: authApi.register,
      signOut,
      getCurrentUser,
      refreshSession: authApi.refreshSession,
      updateProfile,
      restoreError,
      retryRestore,
      changePassword,
      sessionEndedNotice,
    }),
    [
      user,
      isLoading,
      signIn,
      signOut,
      getCurrentUser,
      updateProfile,
      restoreError,
      retryRestore,
      changePassword,
      sessionEndedNotice,
    ],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used within AuthProvider");
  return value;
}

export { AuthProvider, useAuth };
