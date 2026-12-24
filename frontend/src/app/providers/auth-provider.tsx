import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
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
};
const AuthContext = createContext<AuthContextValue | null>(null);

function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  // Only a stored refresh token can be restored; otherwise we know immediately.
  const [isLoading, setIsLoading] = useState(() => tokenStore.getRefresh() !== null);

  // Restore the session after a reload: /me/ triggers a refresh (the access
  // token lives in memory only). Any failure leaves the user signed out.
  useEffect(() => {
    if (!tokenStore.getRefresh()) return;
    let cancelled = false;
    authApi
      .getCurrentUser()
      .then((current) => {
        if (!cancelled) setUser(current);
      })
      .catch(() => {
        if (!cancelled) setUser(null);
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Session ended outside the provider (refresh failed, other tab signed out):
  // drop the user, which sends protected routes to /login, and cached data.
  useEffect(
    () =>
      tokenStore.onClear(() => {
        setUser(null);
        queryClient.clear();
      }),
    [queryClient],
  );

  const signIn = useCallback(async (input: Credentials) => {
    const next = await authApi.login(input);
    setUser(next);
    return next;
  }, []);

  const signOut = useCallback(async () => {
    await authApi.logout();
    setUser(null);
    queryClient.clear();
  }, [queryClient]);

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
    }),
    [user, isLoading, signIn, signOut, getCurrentUser, updateProfile],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used within AuthProvider");
  return value;
}

export { AuthProvider, useAuth };
