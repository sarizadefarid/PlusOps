import {
  createContext,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import type { User } from "@/types";
import {
  mockAuthService,
  type AuthService,
} from "@/services/adapters/mock-auth";

type AuthContextValue = {
  user: User | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  signIn: AuthService["signIn"];
  signOut: AuthService["signOut"];
  register: AuthService["register"];
};
const AuthContext = createContext<AuthContextValue | null>(null);

function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(() =>
    mockAuthService.getCurrentUser(),
  );
  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isLoading: false,
      isAuthenticated: Boolean(user),
      signIn: async (input) => {
        const next = await mockAuthService.signIn(input);
        setUser(next);
        return next;
      },
      register: async (input) => {
        const next = await mockAuthService.register(input);
        setUser(next);
        return next;
      },
      signOut: async () => {
        await mockAuthService.signOut();
        setUser(null);
      },
    }),
    [user],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used within AuthProvider");
  return value;
}

export { AuthProvider, useAuth };
