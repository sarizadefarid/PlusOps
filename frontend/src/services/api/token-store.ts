/**
 * JWT storage.
 *
 * The backend returns tokens in the response body and sets no cookies, so
 * HttpOnly cookies are not an option without backend changes. Strategy:
 * - access token: memory only (lost on reload, re-obtained via refresh);
 * - refresh token: localStorage, so a session survives reloads and is shared
 *   by tabs. Any XSS on this origin can read it — keep the CSP strict and move
 *   the refresh token to an HttpOnly cookie once the backend supports it. Only
 *   this module would need to change.
 */
export type TokenPair = { access: string; refresh: string };

const REFRESH_KEY = "plusops.auth.refresh";
/** Refresh this long before the access token expires, to absorb latency. */
const EXPIRY_MARGIN_MS = 30_000;

let accessToken: string | null = null;
/** The user this tab's tokens belong to (JWT `user_id`), to detect an account switch. */
let subject: string | null = null;
let accessExpiresAt = 0;
const clearListeners = new Set<() => void>();

function readRefresh(): string | null {
  try {
    return localStorage.getItem(REFRESH_KEY);
  } catch {
    return null;
  }
}

/**
 * Local expiry time of an access token. Uses the token's own lifetime
 * (exp − iat) measured from now, so a skewed client clock does not matter.
 * The payload is only read for scheduling; the server still verifies it.
 */
function localExpiry(token: string): number {
  try {
    const segment = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const { exp, iat } = JSON.parse(atob(segment)) as { exp?: unknown; iat?: unknown };
    if (typeof exp === "number" && typeof iat === "number")
      return Date.now() + (exp - iat) * 1000;
  } catch {
    // Unreadable payload: treat as expired; the server decides on the next call.
  }
  return 0;
}

/** The `user_id` claim of a JWT, read for comparison only (the server verifies tokens). */
function subjectOf(token: string | null): string | null {
  if (!token) return null;
  try {
    const segment = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const { user_id: id } = JSON.parse(atob(segment)) as { user_id?: unknown };
    return id === undefined || id === null ? null : String(id);
  } catch {
    return null;
  }
}

subject = subjectOf(readRefresh());

/**
 * Another tab signed in as a different user and replaced the shared refresh
 * token. This tab's state (user, workspace, cached data) belongs to the old
 * account, so reload: the session is restored as the account now signed in,
 * and no request is ever sent as one user while showing another's data.
 */
function accountSwitched() {
  accessToken = null;
  accessExpiresAt = 0;
  if (typeof window !== "undefined") window.location.reload();
}

function notifyCleared() {
  for (const listener of clearListeners) listener();
}

export const tokenStore = {
  /** Current access token if it is not about to expire. */
  getAccess(): string | null {
    return accessToken && Date.now() < accessExpiresAt - EXPIRY_MARGIN_MS
      ? accessToken
      : null;
  },
  getRefresh: readRefresh,
  /**
   * True when the stored refresh token belongs to another user than this tab's
   * session (another tab switched account); the tab is then reloaded.
   */
  checkAccountSwitch(): boolean {
    const stored = subjectOf(readRefresh());
    if (subject && stored && stored !== subject) {
      accountSwitched();
      return true;
    }
    return false;
  },
  setTokens({ access, refresh }: TokenPair) {
    accessToken = access;
    accessExpiresAt = localExpiry(access);
    subject = subjectOf(refresh) ?? subjectOf(access);
    try {
      localStorage.setItem(REFRESH_KEY, refresh);
    } catch {
      // Storage unavailable (private mode quota): session lasts for this page only.
    }
  },
  clear() {
    const hadSession = accessToken !== null || readRefresh() !== null;
    accessToken = null;
    accessExpiresAt = 0;
    subject = null;
    try {
      localStorage.removeItem(REFRESH_KEY);
    } catch {
      // ignore
    }
    if (hadSession) notifyCleared();
  },
  /** Called when the session ends: logout, refresh failure, or sign-out in another tab. */
  onClear(listener: () => void): () => void {
    clearListeners.add(listener);
    return () => clearListeners.delete(listener);
  },
};

// Another tab signed out (or storage was wiped): end the session here too.
// Another tab signed in as a different user: reload as that user.
// A rotation by another tab for the same user needs no action: our access token
// stays valid until it expires, and the next refresh reads the newest token.
if (typeof window !== "undefined")
  window.addEventListener("storage", (event) => {
    if (event.key !== REFRESH_KEY && event.key !== null) return;
    if (!readRefresh()) {
      accessToken = null;
      accessExpiresAt = 0;
      subject = null;
      notifyCleared();
      return;
    }
    tokenStore.checkAccountSwitch();
  });
