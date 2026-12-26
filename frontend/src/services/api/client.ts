import { ApiError } from "./errors";
import { endpoints } from "./endpoints";
import { tokenStore, type TokenPair } from "./token-store";

// Default "/api" keeps requests same-origin: the Vite dev server proxies /api
// to Django, and in deployment the reverse proxy should route /api the same way.
// The backend has no CORS configuration, so a cross-origin base URL will fail.
const baseUrl = (import.meta.env.VITE_API_BASE_URL || "/api").replace(/\/$/, "");

type RequestOptions = Omit<RequestInit, "body"> & {
  body?: unknown;
  /**
   * Default true: attach the access token, refreshing it first if needed, and
   * retry once after a 401. Set false for public endpoints (login, register…),
   * which are never retried.
   */
  auth?: boolean;
};

export const SESSION_ENDED = "Your session has ended. Please sign in again.";
/** A request that has not answered after this long fails instead of hanging forever. */
const REQUEST_TIMEOUT_MS = 30_000;

/** The caller's abort signal (if any) combined with the request timeout. */
function withTimeout(signal: AbortSignal | null | undefined): AbortSignal | undefined {
  if (typeof AbortSignal === "undefined" || typeof AbortSignal.timeout !== "function")
    return signal ?? undefined;
  const timeout = AbortSignal.timeout(REQUEST_TIMEOUT_MS);
  if (!signal) return timeout;
  return typeof AbortSignal.any === "function" ? AbortSignal.any([signal, timeout]) : signal;
}

async function send(
  path: string,
  { body, auth: _auth, headers: initHeaders, signal, ...init }: RequestOptions,
  accessToken?: string,
): Promise<Response> {
  const headers = new Headers(initHeaders);
  headers.set("Accept", "application/json");
  if (body !== undefined) headers.set("Content-Type", "application/json");
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  try {
    return await fetch(`${baseUrl}${path.startsWith("/") ? path : `/${path}`}`, {
      ...init,
      signal: withTimeout(signal),
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "TimeoutError")
      throw new ApiError("The PlusOps server took too long to respond. Please try again.", 0);
    // Cancelled by the caller (e.g. React Query dropping a superseded request).
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(
      "Unable to reach the PlusOps server. Check your connection and try again.",
      0,
    );
  }
}

async function parse<T>(response: Response): Promise<T> {
  if (response.status === 204 || response.status === 205) return undefined as T;
  const isJson = /\bjson\b/i.test(response.headers.get("content-type") ?? "");
  const payload: unknown = isJson ? await response.json().catch(() => undefined) : undefined;
  if (!response.ok) throw ApiError.fromResponse(response.status, payload ?? null);
  // A successful answer that is not JSON (e.g. an HTML page from a misrouted
  // proxy or SPA fallback) is not the API: never report it as success.
  if (payload === undefined)
    throw new ApiError("The server returned an unexpected response. Please try again.", 0);
  return payload as T;
}

// ---------------------------------------------------------------------------
// Token refresh
//
// Refresh tokens rotate and the previous one is blacklisted, so two refreshes
// with the same token would end the session. Refreshes are therefore:
// - single-flight within a tab (one shared promise), and
// - serialized across tabs with the Web Locks API; the refresh token is read
//   from storage only after the lock is held, so it is always the newest one.
// ---------------------------------------------------------------------------

let inflightRefresh: Promise<string> | null = null;

async function withRefreshLock(task: () => Promise<string>): Promise<string> {
  if (typeof navigator !== "undefined" && navigator.locks)
    // The lock is held until task() settles; the request resolves with its result.
    return await navigator.locks.request("plusops-token-refresh", task);
  return task();
}

async function performRefresh(allowRetry = true): Promise<string> {
  // Another tab signed in as someone else: never refresh this tab's session
  // with that user's token (the tab reloads as the new account instead).
  if (tokenStore.checkAccountSwitch()) throw new ApiError(SESSION_ENDED, 401);
  const refresh = tokenStore.getRefresh();
  if (!refresh) {
    tokenStore.clear();
    throw new ApiError(SESSION_ENDED, 401);
  }
  const response = await send(endpoints.auth.refresh, {
    method: "POST",
    body: { refresh },
  });
  if (response.status === 400 || response.status === 401) {
    // Without Web Locks another tab may have rotated the token meanwhile.
    const latest = tokenStore.getRefresh();
    if (allowRetry && latest && latest !== refresh) return performRefresh(false);
    // Expired, revoked or blacklisted refresh token: the session is over.
    tokenStore.clear();
    throw new ApiError(SESSION_ENDED, 401);
  }
  // Network errors, 429 and 5xx keep the tokens: the session may still be valid.
  const tokens = await parse<TokenPair>(response);
  tokenStore.setTokens(tokens);
  return tokens.access;
}

/** Obtains a new access token (rotating the refresh token). Concurrent calls share one request. */
export function refreshAccessToken(): Promise<string> {
  inflightRefresh ??= withRefreshLock(() => performRefresh()).finally(() => {
    inflightRefresh = null;
  });
  return inflightRefresh;
}

/** A usable access token: the current one, or a refreshed one. Throws 401 if there is no session. */
export async function ensureAccessToken(): Promise<string> {
  const access = tokenStore.getAccess();
  if (access) return access;
  if (!tokenStore.getRefresh()) throw new ApiError(SESSION_ENDED, 401);
  return refreshAccessToken();
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  if (options.auth === false) return parse<T>(await send(path, options));

  const access = await ensureAccessToken();
  const response = await send(path, options, access);
  if (response.status !== 401) return parse<T>(response);

  // The access token was rejected (e.g. revoked by a password change).
  // Refresh once — or reuse a token another request just obtained — and retry.
  const current = tokenStore.getAccess();
  const renewed =
    current && current !== access ? current : await refreshAccessToken();
  const retry = await send(path, options, renewed);
  if (retry.status === 401) {
    // A freshly issued token is still rejected: the session is unusable.
    tokenStore.clear();
    throw ApiError.fromResponse(401, await retry.json().catch(() => null));
  }
  return parse<T>(retry);
}

export type ApiList<T> = {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
};
