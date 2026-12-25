import type { User } from "@/types";
import { apiRequest, ensureAccessToken, refreshAccessToken } from "./client";
import { endpoints } from "./endpoints";
import { tokenStore, type TokenPair } from "./token-store";

export type Credentials = { email: string; password: string };
export type Registration = Credentials & { passwordConfirm: string };
export type ProfileUpdate = { firstName?: string; lastName?: string };
export type RegistrationResult = { message: string; user: { id: number; email: string } };
type MessageResponse = { message: string };
type UserResponse = {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  date_joined: string;
};

const toUser = (data: UserResponse): User => ({
  id: data.id,
  email: data.email,
  firstName: data.first_name,
  lastName: data.last_name,
  dateJoined: data.date_joined,
});

export const authApi = {
  /** Exchanges credentials for tokens, stores them and loads the profile. */
  async login({ email, password }: Credentials): Promise<User> {
    const tokens = await apiRequest<TokenPair>(endpoints.auth.login, {
      method: "POST",
      auth: false,
      body: { email, password },
    });
    tokenStore.setTokens(tokens);
    try {
      return await authApi.getCurrentUser();
    } catch (error) {
      // Tokens without a loadable profile are not a usable session.
      tokenStore.clear();
      throw error;
    }
  },

  /** Creates an inactive account; it must be verified by email before login. */
  register({ email, password, passwordConfirm }: Registration) {
    return apiRequest<RegistrationResult>(endpoints.auth.register, {
      method: "POST",
      auth: false,
      body: { email, password, password_confirm: passwordConfirm },
    });
  },

  verifyEmail(email: string, token: string) {
    return apiRequest<MessageResponse>(endpoints.auth.verifyEmail, {
      method: "POST",
      auth: false,
      body: { email, token },
    });
  },

  resendVerification(email: string) {
    return apiRequest<MessageResponse>(endpoints.auth.resendVerification, {
      method: "POST",
      auth: false,
      body: { email },
    });
  },

  requestPasswordReset(email: string) {
    return apiRequest<MessageResponse>(endpoints.auth.passwordResetRequest, {
      method: "POST",
      auth: false,
      body: { email },
    });
  },

  confirmPasswordReset(email: string, token: string, newPassword: string) {
    return apiRequest<MessageResponse>(endpoints.auth.passwordResetConfirm, {
      method: "POST",
      auth: false,
      body: { email, token, new_password: newPassword },
    });
  },

  async getCurrentUser(): Promise<User> {
    return toUser(await apiRequest<UserResponse>(endpoints.auth.me));
  },

  async updateProfile({ firstName, lastName }: ProfileUpdate): Promise<User> {
    const body: Record<string, string> = {};
    if (firstName !== undefined) body.first_name = firstName;
    if (lastName !== undefined) body.last_name = lastName;
    return toUser(
      await apiRequest<UserResponse>(endpoints.auth.me, { method: "PATCH", body }),
    );
  },

  /**
   * Changes the password. The backend then revokes every session of the user
   * (refresh tokens blacklisted, access tokens invalid), so the caller must
   * sign in again (AuthProvider.changePassword clears the local session).
   */
  async changePassword(currentPassword: string, newPassword: string): Promise<void> {
    await apiRequest<{ message: string }>(endpoints.auth.changePassword, {
      method: "POST",
      body: { current_password: currentPassword, new_password: newPassword },
    });
  },

  /** Rotates the token pair. Throws (and clears the session) if the refresh token is invalid. */
  async refreshSession(): Promise<void> {
    await refreshAccessToken();
  },

  /**
   * Revokes the refresh token server-side, then always clears local state —
   * even if the request fails (offline, token already expired).
   */
  async logout(): Promise<void> {
    try {
      if (!tokenStore.getRefresh()) return;
      // Obtain the access token first: a refresh here rotates the refresh token,
      // so the refresh token must be read afterwards.
      const access = await ensureAccessToken();
      const refresh = tokenStore.getRefresh();
      if (!refresh) return;
      await apiRequest<void>(endpoints.auth.logout, {
        method: "POST",
        auth: false, // token attached explicitly; never refresh/retry a logout
        headers: { Authorization: `Bearer ${access}` },
        body: { refresh },
      });
    } catch {
      // Best effort: the access token expires on its own within 10 minutes.
    } finally {
      tokenStore.clear();
    }
  },
};
